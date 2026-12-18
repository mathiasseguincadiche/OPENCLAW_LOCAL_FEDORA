"""C8: a forged loopback Origin is not an operator credential."""
from __future__ import annotations

import json
import os
import threading
from collections.abc import Iterator
from http.client import HTTPConnection
from pathlib import Path
from typing import Any

import pytest

from clawfedora import dashboard, operator_access

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def server(tmp_path: Path) -> Iterator[dashboard.DashboardServer]:
    with dashboard.make_server(ROOT, tmp_path, 0) as srv:
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            yield srv
        finally:
            srv.shutdown()
            thread.join(timeout=5)


def _request(server: dashboard.DashboardServer, path: str, *, key: str | None = None,
             data: Any = None, origin: str | None = None,
             auth_headers: tuple[str, ...] = ()) -> tuple[int, dict[str, str], bytes]:
    port = server.server_port
    headers = {"Origin": origin or f"http://127.0.0.1:{port}"}
    if key is not None:
        headers["Authorization"] = operator_access.authorization(key)
    if data is not None:
        headers["Content-Type"] = "application/json"
    conn = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        method = "GET" if data is None else "POST"
        body = b"" if data is None else json.dumps(data).encode()
        if auth_headers:
            # http.client.request takes a mapping, so test repeated raw headers separately.
            conn.putrequest(method, path)
            for name, value in headers.items():
                conn.putheader(name, value)
            for value in auth_headers:
                conn.putheader("Authorization", value)
            conn.putheader("Content-Length", str(len(body)))
            conn.endheaders(body)
        else:
            conn.request(method, path, body if data is not None else None, headers)
        response = conn.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        conn.close()


@pytest.mark.parametrize("path", [
    "/api/approve", "/api/github/create-apply", "/api/github/policy-apply",
    "/api/github/draft-apply", "/api/notion/apply", "/api/notion/rich-apply",
    "/api/notion/media-apply", "/api/vision/review", "/api/chat/recover",
    "/api/chat/send-stream", "/api/create", "/api/complete", "/api/resume",
    "/api/mentor", "/api/github/create-plan", "/api/notion/inspect", "/api/new-future-route",
])
def test_forged_origin_and_confirmation_cannot_dispatch(
    server: dashboard.DashboardServer, monkeypatch: pytest.MonkeyPatch, path: str,
) -> None:
    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        pytest.fail("Unauthenticated request reached action handler")

    for attribute in ("_github_action", "_notion_action", "_project", "_chat_stream"):
        monkeypatch.setattr(dashboard.DashboardHandler, attribute, forbidden)
    monkeypatch.setattr(dashboard.project_ui, "create_from_browser", forbidden)
    monkeypatch.setattr(dashboard.observation_vision, "dashboard_review", forbidden)
    monkeypatch.setattr(dashboard.atelier_chat, "recover", forbidden)
    monkeypatch.setattr(dashboard, "save_profile", forbidden)
    payload = {"human_approved": True, "project_id": "fictitious"}
    status, headers, body = _request(server, path, data=payload)
    assert status == 403 and b"Actions verrouill" in body
    assert "WWW-Authenticate" not in headers  # no implicit authentication/replay on POST
    assert server.access_key.encode() not in body
    assert _request(server, path, data=payload, key=operator_access.new_key())[0] == 403


def test_explicit_challenge_read_only_probe_and_valid_operator_action(
    server: dashboard.DashboardServer,
) -> None:
    status, headers, body = _request(server, "/api/session")
    assert status == 401 and headers["WWW-Authenticate"] == operator_access.REALM
    assert server.access_key.encode() not in body
    assert headers["Cache-Control"] == "no-store"
    status, headers, body = _request(server, "/api/session", key=server.access_key)
    assert status == 200 and b"Actions activ" in body
    assert "Set-Cookie" not in headers and server.access_key.encode() not in body
    assert _request(server, "/api/session?key=" + server.access_key)[0] == 404
    status, _headers, body = _request(server, "/health")
    assert status == 200 and json.loads(body) == {"status": "OK"}
    assert _request(server, "/")[0] == 200  # preserve read-only visual inspection
    assert _request(server, "/api/performance")[0] == 200
    # The real offline planning route is allowed only after local auth; real
    # project/remote approval receipts and human checks remain unchanged.
    payload = {"name": "TestAccess", "description": "Synthétique"}
    path = "/api/github/create-plan"
    status, _, _ = _request(server, path, data=payload, key=server.access_key,
                            origin="http://foreign.example")
    assert status == 403
    assert _request(server, path, data=payload, key=server.access_key)[0] == 200
    assert _request(server, "/api/github/create-apply", data=payload,
                    key=server.access_key)[0] == 400  # auth does not replace human approval


def test_malformed_and_duplicate_authorization_are_rejected(
    server: dashboard.DashboardServer,
) -> None:
    good = operator_access.authorization(server.access_key)
    for value in ("Basic invalid", "Bearer " + server.access_key, "Basic é"):
        status, _, _ = _request(server, "/api/session", auth_headers=(value,))
        assert status == 401
    assert _request(server, "/api/session", auth_headers=(good, good))[0] == 401
    assert _request(server, "/api/github/create-plan", data={},
                    auth_headers=(good, good))[0] == 403


@pytest.fixture
def key_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    run = tmp_path / "run-user"
    directory = run / str(os.geteuid())
    directory.mkdir(parents=True, mode=0o700)
    directory.chmod(0o700)
    monkeypatch.setattr(operator_access, "RUN_USER", run)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "untrusted"))
    return directory


def test_private_key_rotates_and_is_removed_after_clean_stop(key_directory: Path) -> None:
    previous, key = operator_access.new_key(), operator_access.new_key()
    path = key_directory / "clawfedora-operator-18890.key"
    path.write_text(previous)
    path.chmod(0o600)
    with operator_access.publish_key(18890, key):
        assert operator_access.read_key() == key != previous
        assert path.stat().st_mode & 0o777 == 0o600
        assert list(key_directory.iterdir()) == [path]
        assert not operator_access.authorized([operator_access.authorization(previous)], key)
    assert not path.exists()


@pytest.mark.parametrize("kind", ["world-readable", "symlink", "hardlink", "fifo", "corrupt"])
def test_unsafe_key_is_not_read_or_overwritten(key_directory: Path, kind: str) -> None:
    path = key_directory / "clawfedora-operator-18890.key"
    outside = key_directory / "sentinel"
    outside.write_text(operator_access.new_key())
    outside.chmod(0o600)
    original = outside.read_bytes()
    if kind == "symlink":
        path.symlink_to(outside)
    elif kind == "hardlink":
        os.link(outside, path)
    elif kind == "fifo":
        os.mkfifo(path, 0o600)
    else:
        path.write_text("x" * (64 if kind == "corrupt" else 32))
        path.chmod(0o644 if kind == "world-readable" else 0o600)
    with pytest.raises((OSError, ValueError)):
        operator_access.read_key()
    with pytest.raises((OSError, ValueError)), operator_access.publish_key(
        18890, operator_access.new_key(),
    ):
        pytest.fail("An unsafe credential must never be replaced")
    assert outside.read_bytes() == original


def test_nonprivate_session_directory_fails_closed(key_directory: Path) -> None:
    key_directory.chmod(0o755)
    with pytest.raises(ValueError, match="0700"):
        operator_access.read_key()
    with pytest.raises(ValueError, match="0700"), operator_access.publish_key(
        18890, operator_access.new_key(),
    ):
        pytest.fail("Nonprivate directory cannot hold credentials")


def test_explicit_cli_key_read(key_directory: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from clawfedora.cli import main

    key = operator_access.new_key()
    with operator_access.publish_key(18890, key):
        assert main(["--root", str(ROOT), "dashboard", "--access-key"]) == 0
        assert capsys.readouterr().out == key + "\n"
    assert main(["--root", str(ROOT), "dashboard", "--access-key"]) == 2
    assert key not in capsys.readouterr().out


def test_serve_publishes_only_for_bound_lifetime(
    key_directory: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: list[str] = []

    def check(server: dashboard.DashboardServer) -> None:
        assert operator_access.read_key(server.server_port) == server.access_key
        observed.append(server.access_key)

    monkeypatch.setattr(dashboard.DashboardServer, "serve_forever", check)
    dashboard.serve(ROOT, tmp_path, 0)
    dashboard.serve(ROOT, tmp_path, 0)
    assert len(set(observed)) == 2
    assert not list(key_directory.iterdir())
