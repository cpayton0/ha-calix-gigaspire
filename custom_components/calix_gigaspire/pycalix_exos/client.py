"""Async client for the local web API of Calix EXOS gateways (GigaSpire family).

Read-only by design: this module exposes no state-changing calls.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any

import aiohttp

from .exceptions import (
    CalixApiError,
    CalixAuthError,
    CalixConnectionError,
    CalixLockedOutError,
    CalixNotSupportedError,
    CalixResponseError,
    CalixSessionExpiredError,
    CalixTLSError,
)
from .models import (
    Capabilities,
    Client,
    EthernetPort,
    MeshTopology,
    SystemInfo,
    WanStatus,
    WifiNetwork,
)

_LOGGER = logging.getLogger(__name__)
_ERROR_RE = re.compile(r"#ERROR_\d+")
_FORM = "application/x-www-form-urlencoded;charset=utf-8;"
NOT_SUPPORTED = "#ERROR_019"

# The only gateway operations this client performs: (endpoint, action). Everything here is a
# read. ``None`` means the request has no action field.
READ_OPERATIONS: frozenset[tuple[str, str | None]] = frozenset(
    {
        ("status_system.cmd", None),
        ("status_connection.cmd", "getStatus"),
        ("internet_status.cmd", "getStatus"),
        ("device_table.cmd", "get"),
        ("wlinfo.cmd", "get_status"),
        ("wlinfo.cmd", "get_radio_setup"),
        ("status_lanstatus_ipv6.cmd", None),
        ("board_capabilities.cmd", None),
        ("test_emesh.cmd", "read_light"),
        ("test_emesh.cmd", "read_full"),
        ("emesh_status.cmd", "read_light"),
        ("emesh_status.cmd", "read_full"),
        ("cgi_parameter_value.cmd", "get"),
        ("quickstart.cmd", "get_wan_status"),
    }
)


def normalize_fingerprint(fp: str) -> bytes:
    """Turn ``AA:BB:...`` or plain hex SHA-256 fingerprints into bytes."""
    hexd = re.sub(r"[^0-9a-fA-F]", "", fp)
    if len(hexd) != 64:
        raise ValueError("expected a SHA-256 certificate fingerprint")
    return bytes.fromhex(hexd)


async def fetch_certificate_fingerprint(host: str, port: int = 443, connect_timeout: float = 10) -> str:
    """Return the SHA-256 fingerprint of the gateway certificate (trust-on-first-use)."""
    import ssl

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # we only read the certificate here; trust is decided by the caller
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(host, port, ssl=ctx), connect_timeout)
    except (TimeoutError, OSError) as err:
        raise CalixConnectionError(f"cannot reach {host}:{port}") from err
    try:
        der = writer.get_extra_info("ssl_object").getpeercert(binary_form=True)
    finally:
        writer.close()
    return hashlib.sha256(der).hexdigest().upper()


@dataclass(slots=True)
class GatewayData:
    system: SystemInfo
    wan: WanStatus
    clients: list[Client]
    mesh: MeshTopology | None
    wifi: list[WifiNetwork] = field(default_factory=list)
    ethernet: list[EthernetPort] = field(default_factory=list)


class CalixClient:
    """Session-based client. Reuse one instance per gateway.

    ``fingerprint`` pins the gateway's self-signed certificate. Without it the client
    refuses HTTPS unless ``verify_ssl=True`` (for gateways with a CA-signed cert).
    """

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        username: str,
        password: str,
        *,
        fingerprint: str | None = None,
        verify_ssl: bool = False,
        timeout: float = 20,
        cpu_sample_seconds: float = 2.0,
        scheme: str = "https",
        port: int | None = None,
    ) -> None:
        if scheme == "https" and fingerprint is None and not verify_ssl:
            raise ValueError("pass a certificate fingerprint or verify_ssl=True")
        if scheme not in ("https", "http"):
            raise ValueError("scheme must be https or http")
        self._session = session
        self._host = host
        self._base = f"{scheme}://{host}" + (f":{port}" if port else "")
        self._username = username
        self._password = password
        self._ssl: Any = (
            aiohttp.Fingerprint(normalize_fingerprint(fingerprint))
            if fingerprint and scheme == "https"
            else True
        )
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._cpu_sample_seconds = cpu_sample_seconds
        # Consumer hardware: one request at a time.
        self._lock = asyncio.Lock()
        self._cookies: dict[str, str] = {}
        self._logged_in = False
        # Set when the gateway rejects the credentials. Reads then fail fast without contacting
        # the gateway, so queued or repeated polls cannot add failures toward a lockout.
        self._auth_error: CalixAuthError | None = None

    # ------------------------------------------------------------------ transport
    async def _post(
        self, path: str, *, data: Any = None, json_body: Any = None, headers: dict[str, str] | None = None
    ) -> tuple[int, str, aiohttp.ClientResponse]:
        try:
            async with self._session.post(
                f"{self._base}/{path.lstrip('/')}",
                data=data,
                json=json_body,
                headers=headers,
                cookies=self._cookies,
                ssl=self._ssl,
                timeout=self._timeout,
                # Never follow redirects: a redirect could move a credential-bearing request
                # off the pinned HTTPS origin.
                allow_redirects=False,
            ) as resp:
                if 300 <= resp.status < 400:
                    raise CalixResponseError(f"{path}: unexpected redirect (HTTP {resp.status})")
                text = await resp.text(errors="replace")
                for name, morsel in resp.cookies.items():
                    self._cookies[name] = morsel.value
                return resp.status, text, resp
        except aiohttp.ServerFingerprintMismatch as err:
            raise CalixTLSError("gateway certificate does not match the pinned fingerprint") from err
        except (TimeoutError, aiohttp.ClientError) as err:
            raise CalixConnectionError(f"request to {path} failed: {type(err).__name__}") from err

    def _csrf_header(self) -> dict[str, str]:
        token = self._cookies.get("csrf_token", "")
        parts = token.split(".")
        return {"X-CSRF-Token": parts[1]} if len(parts) > 1 and parts[1] else {}

    # ------------------------------------------------------------------ auth
    async def login(self) -> None:
        """Log in explicitly, also after an earlier rejection.

        Never retries on failure (the gateway locks accounts after a few failures).
        """
        async with self._lock:
            self._auth_error = None
            await self._login_locked()

    async def _login_locked(self) -> None:
        self._cookies.clear()
        self._logged_in = False
        status, nonce, _ = await self._post(
            "login_nonce.cmd", data=b"", headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
        nonce = nonce.strip()
        if status != 200 or not re.fullmatch(r"[0-9A-Za-z]{8,128}", nonce):
            raise CalixResponseError("unexpected login nonce response; is this an EXOS gateway?")
        auth = hashlib.sha256(f"{self._username}:{nonce}:{self._password}".encode()).hexdigest()
        status, text, _ = await self._post(
            "login.cgi", data={"Username": self._username, "auth": auth, "nonce": nonce}
        )
        if status == 200 and "Authorization" in self._cookies:
            self._logged_in = True
            return
        try:
            self._raise_login_error(text)
        except CalixAuthError as err:
            self._auth_error = err
            raise

    @staticmethod
    def _raise_login_error(text: str) -> None:
        """Map any rejected login to an auth error (never to a retryable error)."""
        try:
            res = json.loads(text)
        except ValueError:
            raise CalixAuthError("login rejected") from None
        if not isinstance(res, dict):
            raise CalixAuthError("login rejected")
        code = str(res.get("status"))
        if code == "1":
            raise CalixAuthError(
                "invalid username or password",
                status=code,
                failures=res.get("count"),
                max_failures=res.get("total_count"),
            )
        if code in ("101", "102"):
            raise CalixAuthError("account disabled for web login", status=code)
        raise CalixLockedOutError(
            "login temporarily blocked by the gateway", lock_minutes=res.get("locktime")
        )

    async def logout(self) -> None:
        async with self._lock:
            if self._logged_in:
                try:
                    await self._post(
                        "logout.cgi", data=b"", headers={"Content-Type": _FORM, **self._csrf_header()}
                    )
                finally:
                    self._logged_in = False
                    self._cookies.clear()

    # ------------------------------------------------------------------ API calls
    async def call(self, cmd: str, params: dict[str, Any] | None = None, *, as_json: bool = False) -> Any:
        """POST an allowlisted read call. Re-logs in once if the session has expired."""
        action = (params or {}).get("action")
        if (cmd, action) not in READ_OPERATIONS:
            raise ValueError(f"{cmd} action={action!r} is not an allowed read operation")
        async with self._lock:
            for attempt in (1, 2):
                if self._auth_error is not None:
                    raise self._auth_error
                if not self._logged_in:
                    await self._login_locked()
                headers = {"Content-Type": "application/json" if as_json else _FORM, **self._csrf_header()}
                if as_json:
                    status, text, _ = await self._post(cmd, data=json.dumps(params or {}), headers=headers)
                else:
                    status, text, _ = await self._post(cmd, data=params or {}, headers=headers)
                body = text.lstrip()
                expired = status in (401, 403) or body.startswith("<!DOCTYPE") or body.startswith("<html")
                if expired:
                    self._logged_in = False
                    if attempt == 1:
                        _LOGGER.debug("session expired calling %s; logging in again", cmd)
                        continue
                    raise CalixSessionExpiredError(f"{cmd}: session could not be restored")
                if status != 200:
                    raise CalixResponseError(f"{cmd}: HTTP {status}")
                m = _ERROR_RE.match(body)
                if m:
                    code = m.group()
                    raise (CalixNotSupportedError if code == NOT_SUPPORTED else CalixApiError)(code, cmd)
                if not body:
                    raise CalixNotSupportedError("#EMPTY", cmd)
                if body.replace(" ", "") == "{}":
                    return {}
                try:
                    return json.loads(body)
                except ValueError as err:
                    raise CalixResponseError(f"{cmd}: response is not JSON") from err
        raise AssertionError("unreachable")

    async def get_system_sampled(self) -> SystemInfo:
        """System info with a live CPU reading.

        EXOS computes CPU usage over the interval since the previous status call, but
        sometimes answers with a fixed snapshot instead (observed on EXOS 26.1, see
        docs/research/local-api.md). Reading twice a short interval apart gives a live
        value; the second reading is returned. Set ``cpu_sample_seconds=0`` to read once.
        """
        if self._cpu_sample_seconds <= 0:
            return await self.get_system()
        await self.call("status_system.cmd", {}, as_json=True)
        # Sleep outside the request lock so other reads are not blocked.
        await asyncio.sleep(self._cpu_sample_seconds)
        return await self.get_system()

    async def get_system(self) -> SystemInfo:
        return SystemInfo.from_api(await self.call("status_system.cmd", {}, as_json=True))

    async def get_wan(self) -> WanStatus:
        conn = await self.call("status_connection.cmd", {"action": "getStatus"})
        try:
            internet = await self.call("internet_status.cmd", {"action": "getStatus"})
        except CalixApiError:
            internet = None
        return WanStatus.from_api(conn, internet)

    async def get_clients(self) -> list[Client]:
        return Client.list_from_api(await self.call("device_table.cmd", {"action": "get"}))

    async def get_wifi(self) -> list[WifiNetwork]:
        return WifiNetwork.list_from_api(await self.call("wlinfo.cmd", {"action": "get_status"}))

    async def get_ethernet_ports(self) -> list[EthernetPort]:
        return EthernetPort.list_from_api(await self.call("status_lanstatus_ipv6.cmd", {}))

    async def get_capabilities(self) -> Capabilities:
        return Capabilities.from_api(await self.call("board_capabilities.cmd", {}))

    async def get_mesh(self, *, full: bool = False) -> MeshTopology:
        """Mesh topology. ``full`` adds every client and its link quality (larger response)."""
        data = await self.call("test_emesh.cmd", {"action": "read_full" if full else "read_light"})
        return MeshTopology.from_api(data)

    @property
    def host(self) -> str:
        return self._host

    async def get_parameters(self, names: list[str]) -> dict[str, Any]:
        """Read named parameters (e.g. ``sysInfo.modelNumber``). Unknown names are omitted."""
        data = await self.call("cgi_parameter_value.cmd", {"action": "get", "ejGetOtherVal": ",".join(names)})
        return data if isinstance(data, dict) else {}

    async def get_all(self, *, mesh_full: bool = True) -> GatewayData:
        system = await self.get_system_sampled()
        wan = await self.get_wan()
        clients = await self.get_clients()
        try:
            mesh: MeshTopology | None = await self.get_mesh(full=mesh_full)
        except CalixApiError:
            mesh = None
        if mesh:
            for c in clients:
                link = mesh.client_links.get(c.mac)
                if link:
                    c.access_point = link["access_point"]
                    c.rssi_dbm = link["rssi_dbm"]
                    c.rate_up_mbps = link["rate_up_mbps"]
                    c.rate_down_mbps = link["rate_down_mbps"]
                    c.efficiency = link["efficiency"]
        wifi: list[WifiNetwork] = []
        ethernet: list[EthernetPort] = []
        try:
            wifi = await self.get_wifi()
        except CalixApiError:
            _LOGGER.debug("Wi-Fi status not available")
        try:
            ethernet = await self.get_ethernet_ports()
        except CalixApiError:
            _LOGGER.debug("Ethernet status not available")
        return GatewayData(system=system, wan=wan, clients=clients, mesh=mesh, wifi=wifi, ethernet=ethernet)
