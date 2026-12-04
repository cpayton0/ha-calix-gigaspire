"""The fixture sanitizer must fail closed."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "sanitize_fixtures.py"
spec = importlib.util.spec_from_file_location("sanitize_fixtures", SCRIPT)
sanitize = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sanitize)


def run(tmp_path: Path, files: dict[str, str]) -> tuple[int, Path]:
    raw = tmp_path / "raw"
    raw.mkdir()
    for name, body in files.items():
        (raw / name).write_text(body, encoding="utf-8")
    out = tmp_path / "out"
    sys.argv = ["sanitize_fixtures.py", str(raw), str(out)]
    return sanitize.main(), out


def test_rewrites_identifiers(tmp_path):
    body = {
        "system_info": [
            {"param": "Serial Number", "value": "123456789012"},
            {"param": "FSAN", "value": "CXNK0ABCDEF1"},
            {"param": "Host Name", "value": "my-gateway"},
        ],
        "ipv4": [{"macAddress": "a4:b1:c2:d3:e4:f5", "ipAddress": "10.0.0.7", "deviceName": "Jane's phone"}],
        "csrf_token": "secret",
    }
    code, out = run(tmp_path, {"a.raw": json.dumps(body)})
    assert code == 0
    text = (out / "a.json").read_text()
    for value in ("123456789012", "CXNK0ABCDEF1", "my-gateway", "a4:b1", "10.0.0.7", "Jane", "secret"):
        assert value not in text
    assert "csrf" not in text.lower()


@pytest.mark.parametrize(
    "files",
    [
        {"a.raw": '{"mac": "AABBCCDDEEFF"}'},  # compact MAC is not rewritten -> must be caught
        {"a.raw": "<html>login page</html>"},  # non-JSON, not an error code
        {"a.raw": '{"note": "lease for 172.16.5.9 expired", "x": "fd00:1::5"}'},
    ],
)
def test_fails_closed(tmp_path, files):
    code, out = run(tmp_path, files)
    if code == 0:
        # Anything published must pass validation.
        for path in out.iterdir():
            assert sanitize.validate(path.read_text()) == []
    else:
        assert not out.exists() or not any(out.iterdir())


def test_error_body_allowed(tmp_path):
    code, out = run(tmp_path, {"e.raw": "#ERROR_019"})
    assert code == 0
    assert (out / "e.txt").read_text() == "#ERROR_019\n"
