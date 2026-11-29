"""Exercise the native portal lifecycle with a strict synthetic transport."""
from __future__ import annotations

from typing import Any

import pytest

from clawfedora import desktop_native_session as native
from clawfedora import desktop_portal as portal


class FakePortal:
    def __init__(self, *, result: dict[str, Any] | None = None) -> None:
        self.calls: list[tuple[str, str, tuple[Any, ...], native.Options]] = []
        self.watched: str | None = None
        self.closed: list[str] = []
        self.revoked = False
        self.result = result if result is not None else {
            "streams": [(17, {"source_type": 2, "size": (800, 600), "pipewire-serial": 123})],
        }

    def session_path(self, token: str) -> str:
        return f"{portal.DESKTOP_PATH}/session/1_42/{token}"

    def watch_closed(self, session: str) -> None:
        self.watched = session

    def request(
        self, interface: str, method: str, args: tuple[Any, ...], options: native.Options,
    ) -> dict[str, Any]:
        self.calls.append((interface, method, args, options))
        if method == "CreateSession":
            assert self.watched == self.session_path(options["session_handle_token"][1])
            return {"session_handle": self.watched}
        if method == "Start":
            return self.result
        return {}

    def is_closed(self) -> bool:
        return self.revoked

    def close(self, session: str) -> None:
        self.closed.append(session)


@pytest.mark.parametrize("mode", native.MODES)
def test_native_portal_lifecycle_requests_only_one_window(mode: str) -> None:
    fake = FakePortal()
    if mode == "pointer":
        fake.result["devices"] = 2
    session = native.NativeSession(fake, mode)
    with pytest.raises(ValueError, match="non active"):
        session.require_active()
    result = session.start()
    handle = fake.watched
    assert result == {
        "mode": mode, "source_type": "WINDOW", "devices": 2 if mode == "pointer" else 0,
        "qualification": "PENDING", "capture": False, "input": False,
    }
    interface = portal.SOURCES if mode == "observe" else portal.DEVICES
    assert fake.calls[0][:3] == (interface, "CreateSession", ())
    expected = []
    if mode == "pointer":
        expected.append((portal.DEVICES, "SelectDevices", (handle,),
                         {"types": ("u", 2), "persist_mode": ("u", 0)}))
    sources = {"types": ("u", 2), "multiple": ("b", False)}
    if mode == "observe":
        sources["persist_mode"] = ("u", 0)
    expected.extend([
        (portal.SOURCES, "SelectSources", (handle,), sources),
        (interface, "Start", (handle, ""), {}),
    ])
    assert fake.calls[1:] == expected
    assert session.require_active() == {"node": 17, "serial": 123, "size": [800, 600]}
    session.close()
    session.close()
    assert fake.closed == [handle]
    with pytest.raises(ValueError, match="non active"):
        session.require_active()


@pytest.mark.parametrize("change", [
    {"streams": []},
    {"streams": [(17, {"source_type": 1, "size": (800, 600)})]},
    {"streams": [(17, {"source_type": 2, "size": (0, 600)})]},
    {"streams": [(True, {"source_type": 2, "size": (800, 600)})]},
    {"streams": [(17, {"source_type": 2, "size": (800, 600), "pipewire-serial": -1})]},
    {"devices": 1},
    {"restore_token": "unexpected"},
    {"clipboard_enabled": True},
])
def test_native_portal_refuses_grants_outside_scope(change: dict[str, Any]) -> None:
    fake = FakePortal()
    fake.result.update(change)
    session = native.NativeSession(fake, "observe")
    with pytest.raises(ValueError):
        session.start()
    assert session.closed and fake.closed == [fake.watched]
    assert session.stream is None


@pytest.mark.parametrize("reason", ["expired", "revoked"])
def test_native_portal_closes_on_expiration_or_revocation(reason: str) -> None:
    now = [0.0]
    fake = FakePortal()
    session = native.NativeSession(fake, "observe", clock=lambda: now[0])
    session.start()
    if reason == "expired":
        now[0] = native.TTL
    else:
        fake.revoked = True
    with pytest.raises(ValueError):
        session.require_active()
    assert session.closed and fake.closed == [fake.watched]
    assert session.events[-1] == ("EXPIRED" if reason == "expired" else "PORTAL_CLOSED")


def test_native_portal_refusal_closes_predicted_session(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakePortal()

    def denied(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
        raise ValueError("consentement refusé")

    monkeypatch.setattr(fake, "request", denied)
    session = native.NativeSession(fake, "observe")
    with pytest.raises(ValueError, match="refusé"):
        session.start()
    assert session.closed and fake.closed == [fake.watched]


def test_native_cli_does_not_open_portal_without_opt_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden() -> None:
        pytest.fail("aucune ouverture du bus sans opt-in")

    monkeypatch.setattr(native, "GioTransport", forbidden)
    assert native.main([]) == 2
