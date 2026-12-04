"""An in-process fake of the EXOS local web API, driven by sanitized fixtures."""

from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import dataclass, field

from aiohttp import web

from tests.fixtures_util import load_raw

LOGIN_PAGE = "<!DOCTYPE html><html><title>Login - Residential Gateway</title></html>"

# (cmd, action) -> fixture name. Action None matches a request without an action.
ROUTES: dict[tuple[str, str | None], str] = {
    ("status_system.cmd", None): "status_system",
    ("status_connection.cmd", "getStatus"): "status_connection",
    ("internet_status.cmd", "getStatus"): "internet_status",
    ("device_table.cmd", "get"): "device_table",
    ("wlinfo.cmd", "get_status"): "wl_status",
    ("wlinfo.cmd", "get_radio_setup"): "radio_setup",
    ("status_lanstatus_ipv6.cmd", None): "lanstatus",
    ("board_capabilities.cmd", None): "board_caps",
    ("test_emesh.cmd", "read_light"): "test_emesh_light",
    ("test_emesh.cmd", "read_full"): "test_emesh_full",
    ("emesh_status.cmd", "read_full"): "emesh_status_not_supported",
    ("cgi_parameter_value.cmd", "get"): "cgi_sysinfo",
}


@dataclass
class FakeGateway:
    username: str = "admin"
    password: str = "correct horse"
    max_failures: int = 5
    lock_minutes: int = 3
    failures: int = 0
    nonce: str = ""
    sessions: dict[str, str] = field(default_factory=dict)  # auth cookie -> csrf header token
    logins: int = 0
    calls: list[str] = field(default_factory=list)
    overrides: dict[str, str] = field(default_factory=dict)  # cmd -> raw body
    sequences: dict[str, list[str]] = field(default_factory=dict)  # cmd -> bodies served in order

    def expire_sessions(self) -> None:
        self.sessions.clear()

    def app(self) -> web.Application:
        app = web.Application()
        app.router.add_post("/login_nonce.cmd", self._nonce)
        app.router.add_post("/login.cgi", self._login)
        app.router.add_post("/logout.cgi", self._logout)
        app.router.add_post("/{cmd}", self._api)
        return app

    async def _nonce(self, request: web.Request) -> web.Response:
        self.nonce = secrets.token_hex(32)
        return web.Response(text=self.nonce)

    async def _login(self, request: web.Request) -> web.Response:
        form = await request.post()
        if self.failures >= self.max_failures:
            return web.Response(
                status=403,
                text=json.dumps(
                    {
                        "status": 2,
                        "count": self.failures,
                        "total_count": self.max_failures,
                        "locktime": self.lock_minutes,
                    }
                ),
            )
        expected = hashlib.sha256(f"{self.username}:{self.nonce}:{self.password}".encode()).hexdigest()
        if (
            form.get("Username") != self.username
            or form.get("auth") != expected
            or form.get("nonce") != self.nonce
        ):
            self.failures += 1
            return web.Response(
                status=403,
                text=json.dumps(
                    {"status": 1, "count": self.failures, "total_count": self.max_failures, "locktime": 0}
                ),
            )
        self.failures = 0
        self.logins += 1
        auth, csrf = secrets.token_hex(32), secrets.token_hex(16)
        self.sessions[auth] = csrf
        resp = web.Response(text="")
        resp.set_cookie("Authorization", auth)
        resp.set_cookie("csrf_token", f"hdr.{csrf}.sig")
        return resp

    def _authorized(self, request: web.Request) -> bool:
        auth = request.cookies.get("Authorization")
        return bool(
            auth and auth in self.sessions and request.headers.get("X-CSRF-Token") == self.sessions[auth]
        )

    async def _logout(self, request: web.Request) -> web.Response:
        if not self._authorized(request):
            return web.Response(status=403, text="Invalid CSRF token")
        self.sessions.pop(request.cookies["Authorization"], None)
        return web.Response(text="")

    async def _api(self, request: web.Request) -> web.Response:
        cmd = request.match_info["cmd"]
        if not self._authorized(request):
            return web.Response(text=LOGIN_PAGE, content_type="text/html")
        if request.content_type == "application/json":
            body = await request.json()
        else:
            body = dict(await request.post())
        action = body.get("action") if isinstance(body, dict) else None
        self.calls.append(f"{cmd}:{action}")
        if self.sequences.get(cmd):
            return web.Response(text=self.sequences[cmd].pop(0))
        if cmd in self.overrides:
            return web.Response(text=self.overrides[cmd])
        name = ROUTES.get((cmd, action)) or ROUTES.get((cmd, None))
        if name is None:
            return web.Response(text="#ERROR_019")
        return web.Response(text=load_raw(name))
