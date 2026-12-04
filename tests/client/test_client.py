"""Client tests against an in-process fake EXOS gateway."""

from __future__ import annotations

import asyncio

import aiohttp
import pytest
from aiohttp import web

from pycalix_exos import (
    CalixAuthError,
    CalixClient,
    CalixConnectionError,
    CalixLockedOutError,
    CalixNotSupportedError,
    CalixResponseError,
    CalixSessionExpiredError,
)
from pycalix_exos.client import normalize_fingerprint
from tests.client.fake_gateway import FakeGateway


@pytest.fixture
async def gateway(aiohttp_server):
    fake = FakeGateway()
    server = await aiohttp_server(fake.app())
    fake.server = server
    return fake


@pytest.fixture
async def session():
    async with aiohttp.ClientSession() as s:
        yield s


def make_client(session, gateway, password=None, cpu_sample_seconds=0):
    return CalixClient(
        session,
        gateway.server.host,
        gateway.username,
        password or gateway.password,
        scheme="http",
        port=gateway.server.port,
        cpu_sample_seconds=cpu_sample_seconds,
    )


async def test_login_and_read_system(gateway, session):
    client = make_client(gateway=gateway, session=session)
    system = await client.get_system()
    assert system.model == "GS5229XG"
    assert system.firmware == "26.1.0"
    assert system.uptime_seconds == ((22 * 24 + 6) * 60 + 3) * 60 + 27
    assert gateway.logins == 1


async def test_session_is_reused(gateway, session):
    client = make_client(session, gateway)
    await client.get_system()
    await client.get_wan()
    await client.get_clients()
    assert gateway.logins == 1


async def test_expired_session_relogs_in_once(gateway, session):
    client = make_client(session, gateway)
    await client.get_system()
    gateway.expire_sessions()
    system = await client.get_system()
    assert system.model == "GS5229XG"
    assert gateway.logins == 2


async def test_session_that_cannot_be_restored(gateway, session):
    client = make_client(session, gateway)
    await client.get_system()

    # Every API call answers with the login page even right after a fresh login.
    gateway.overrides["status_system.cmd"] = "<!DOCTYPE html><html></html>"
    with pytest.raises(CalixSessionExpiredError):
        await client.get_system()
    assert gateway.logins == 2


async def test_invalid_credentials_are_not_retried(gateway, session):
    client = make_client(session, gateway, password="wrong")
    with pytest.raises(CalixAuthError) as err:
        await client.get_system()
    assert err.value.failures == 1
    assert err.value.max_failures == 5
    assert gateway.failures == 1


async def test_locked_out(gateway, session):
    gateway.failures = gateway.max_failures
    client = make_client(session, gateway)
    with pytest.raises(CalixLockedOutError) as err:
        await client.login()
    assert err.value.lock_minutes == 3


async def test_not_supported_error_code(gateway, session):
    client = make_client(session, gateway)
    with pytest.raises(CalixNotSupportedError) as err:
        await client.call("emesh_status.cmd", {"action": "read_full"}, as_json=True)
    assert err.value.code == "#ERROR_019"


async def test_empty_object_reply(gateway, session):
    gateway.overrides["cgi_parameter_value.cmd"] = "{ }"
    client = make_client(session, gateway)
    assert await client.get_parameters(["unknown.name"]) == {}


async def test_non_json_reply(gateway, session):
    gateway.overrides["status_system.cmd"] = "not json"
    client = make_client(session, gateway)
    with pytest.raises(CalixResponseError):
        await client.get_system()


async def test_get_all_maps_clients_to_access_points(gateway, session):
    client = make_client(session, gateway)
    data = await client.get_all()
    assert len(data.clients) == 43
    assert sum(c.active for c in data.clients) == 41
    assert data.mesh is not None
    roles = sorted(n.role for n in data.mesh.nodes)
    assert roles == ["controller", "satellite"]
    satellite = next(n for n in data.mesh.nodes if n.role == "satellite")
    mapped = [c for c in data.clients if c.access_point == satellite.mac]
    # Satellites serve both Wi-Fi clients and devices wired to their own Ethernet ports.
    assert mapped
    assert any(c.connection == "wireless" and c.rssi_dbm is not None for c in mapped)
    assert len(data.wifi) == 2
    assert len(data.ethernet) == 5


async def test_logout_sends_csrf(gateway, session):
    client = make_client(session, gateway)
    await client.login()
    assert len(gateway.sessions) == 1
    await client.logout()
    assert gateway.sessions == {}


async def test_requests_are_serialized(gateway, session):
    client = make_client(session, gateway)
    await asyncio.gather(*(client.get_system() for _ in range(5)))
    assert gateway.logins == 1


async def test_unreachable_gateway(session, unused_tcp_port):
    client = CalixClient(session, "127.0.0.1", "u", "p", scheme="http", port=unused_tcp_port, timeout=2)
    with pytest.raises(CalixConnectionError):
        await client.login()


async def test_login_rejects_non_exos_device(aiohttp_server, session):
    app = web.Application()

    async def not_exos(request: web.Request) -> web.Response:
        return web.Response(text="<html>nope</html>")

    app.router.add_post("/login_nonce.cmd", not_exos)
    server = await aiohttp_server(app)
    client = CalixClient(session, server.host, "u", "p", scheme="http", port=server.port)
    with pytest.raises(CalixResponseError):
        await client.login()


def test_https_requires_trust_decision(session=None):
    with pytest.raises(ValueError):
        CalixClient(None, "gw", "u", "p")  # type: ignore[arg-type]


def test_normalize_fingerprint():
    fp = "3f:65:" + "00:" * 29 + "ff"
    assert len(normalize_fingerprint(fp)) == 32
    with pytest.raises(ValueError):
        normalize_fingerprint("abc")


# --- review hardening -------------------------------------------------------------


async def test_redirect_is_refused_and_not_followed(aiohttp_server, session):
    hits: list[str] = []

    async def redirect(request: web.Request) -> web.Response:
        hits.append(request.path)
        raise web.HTTPTemporaryRedirect("/elsewhere")

    async def elsewhere(request: web.Request) -> web.Response:
        hits.append(request.path)
        return web.Response(text="a" * 64)

    app = web.Application()
    app.router.add_post("/login_nonce.cmd", redirect)
    app.router.add_post("/elsewhere", elsewhere)
    server = await aiohttp_server(app)
    client = CalixClient(session, server.host, "u", "p", scheme="http", port=server.port)
    with pytest.raises(CalixResponseError):
        await client.login()
    assert hits == ["/login_nonce.cmd"]


@pytest.mark.parametrize("body", ["null", "[]", "42", '"no"', "not json"])
async def test_malformed_rejection_is_an_auth_error(aiohttp_server, session, body):
    async def nonce(request: web.Request) -> web.Response:
        return web.Response(text="a" * 64)

    async def login(request: web.Request) -> web.Response:
        return web.Response(status=403, text=body)

    app = web.Application()
    app.router.add_post("/login_nonce.cmd", nonce)
    app.router.add_post("/login.cgi", login)
    server = await aiohttp_server(app)
    client = CalixClient(session, server.host, "u", "p", scheme="http", port=server.port)
    with pytest.raises(CalixAuthError):
        await client.login()


async def test_rejected_credentials_are_latched(gateway, session):
    client = make_client(session, gateway, password="wrong")
    results = await asyncio.gather(*(client.get_system() for _ in range(5)), return_exceptions=True)
    assert all(isinstance(r, CalixAuthError) for r in results)
    assert gateway.failures == 1  # queued reads did not submit the credentials again
    with pytest.raises(CalixAuthError):
        await client.get_wan()
    assert gateway.failures == 1


async def test_explicit_login_clears_latch(gateway, session):
    client = make_client(session, gateway, password="wrong")
    with pytest.raises(CalixAuthError):
        await client.get_system()
    client._password = gateway.password  # credentials fixed on the gateway side
    await client.login()
    assert (await client.get_system()).model == "GS5229XG"


@pytest.mark.parametrize(
    ("cmd", "params"),
    [
        ("rebootinfo.cgi", {}),
        ("device_table.cmd", {"action": "set"}),
        ("wlinfo.cmd", {"action": "set"}),
        ("test_emesh.cmd", {"action": "remove"}),
    ],
)
async def test_non_read_operations_are_refused(gateway, session, cmd, params):
    client = make_client(session, gateway)
    with pytest.raises(ValueError):
        await client.call(cmd, params)
    assert gateway.calls == [] and gateway.logins == 0


async def test_cpu_uses_second_reading(gateway, session):
    import json

    from tests.fixtures_util import load_json

    def body(avg: str) -> str:
        data = load_json("status_system")
        for row in data["cpu_info"]:
            row["CPU Used"] = avg if row["name"] == "avg" else "1.00%"
        return json.dumps(data)

    # First reading: the gateway's fixed snapshot; second: a live value.
    gateway.sequences["status_system.cmd"] = [body("8.43%"), body("21.50%")]
    client = make_client(session, gateway, cpu_sample_seconds=0.05)
    data = await client.get_all()
    assert data.system.cpu_percent == 21.5
    assert [c for c in gateway.calls if c.startswith("status_system.cmd")] == ["status_system.cmd:None"] * 2


async def test_cpu_sampling_can_be_disabled(gateway, session):
    client = make_client(session, gateway, cpu_sample_seconds=0)
    await client.get_all()
    assert sum(c.startswith("status_system.cmd") for c in gateway.calls) == 1
