"""Exercise the native portal lifecycle with a strict synthetic transport."""
from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from clawfedora import desktop_native_capture as capture
from clawfedora import desktop_native_click as click
from clawfedora import desktop_native_motion as motion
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


def _png_bytes() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (640, 480), "white").save(output, format="PNG")
    return output.getvalue()


@pytest.mark.parametrize("failure", [None, "revoked", "invalid-image", "expired"])
def test_capture_uses_only_consented_remote_and_closes_fd(
    tmp_path: Path, failure: str | None,
) -> None:
    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    now = [0.0]
    fake = FakePortal()
    session = native.NativeSession(fake, "observe", clock=lambda: now[0])
    session.start()
    descriptor = os.open("/dev/null", os.O_RDONLY)

    def open_remote(handle: str) -> int:
        assert handle == fake.watched
        return descriptor

    def pull(fd: int, stream: dict[str, Any], active: Any) -> bytes:
        assert fd == descriptor and stream == active()
        assert stream["serial"] == 123
        if failure == "revoked":
            fake.revoked = True
        elif failure == "expired":
            now[0] = native.TTL
        if failure == "invalid-image":
            return b"not a PNG"
        return _png_bytes()

    if failure is None:
        receipt = capture.capture(session, root, open_remote=open_remote, pull=pull)
        directory = Path(receipt["directory"])
        assert receipt["qualification"] == "PENDING" and receipt["input"] is False
        assert receipt["capture"]["width"] == 640 and receipt["capture"]["height"] == 480
        assert (directory / "window.png").read_bytes() == _png_bytes()
        assert (directory / "window.png").stat().st_mode & 0o777 == 0o600
        assert (directory / "receipt.json").is_file()
    else:
        with pytest.raises((ValueError, OSError)):
            capture.capture(session, root, open_remote=open_remote, pull=pull)
        assert not list(root.iterdir())
    with pytest.raises(OSError):
        os.fstat(descriptor)


def test_capture_rejects_unapproved_session_and_nonprivate_output(tmp_path: Path) -> None:
    fake = FakePortal()
    session = native.NativeSession(fake, "observe")
    root = tmp_path / "private"
    root.mkdir(mode=0o700)

    def forbidden(_handle: str) -> int:
        pytest.fail("aucune ouverture du flux attendue")

    with pytest.raises(ValueError):
        capture.capture(session, root, open_remote=forbidden)
    session.start()
    root.chmod(0o755)
    with pytest.raises(ValueError):
        capture.capture(session, root, open_remote=forbidden)


def test_capture_refuses_animated_png() -> None:
    output = io.BytesIO()
    first = Image.new("RGB", (640, 480), "white")
    second = Image.new("RGB", (640, 480), "black")
    first.save(output, format="PNG", save_all=True, append_images=[second], duration=100)
    with Image.open(io.BytesIO(output.getvalue())) as image:
        assert getattr(image, "n_frames", None) == 2
    with pytest.raises(ValueError, match="format ou dimensions"):
        capture._validate_png(output.getvalue())


@pytest.mark.parametrize("defect", [
    None, "missing-mapping", "coordinates", "refused", "revoked", "interrupted",
])
def test_native_motion_is_single_use_and_requires_exact_approval(defect: str | None) -> None:
    fake = FakePortal()
    fake.result["devices"] = 2
    if defect != "missing-mapping":
        fake.result["streams"][0][1]["mapping_id"] = "atlas-window"
    session = native.NativeSession(fake, "pointer")
    session.start()
    opened: list[int] = []
    sent: list[tuple[int, int]] = []

    def approve(plan: dict[str, Any]) -> str:
        assert plan["action"] == "absolute_motion" and plan["click"] is False
        if defect == "revoked":
            fake.revoked = True
        return "wrong" if defect == "refused" else str(plan["approval_sha256"])

    def connect(handle: str) -> int:
        assert handle == fake.watched
        fd = os.open("/dev/null", os.O_RDONLY)
        opened.append(fd)
        return fd

    def send(fd: int, stream: dict[str, Any], x: int, y: int, active: Any) -> int:
        assert fd == opened[0] and stream == active()
        assert stream["mapping_id"] == "atlas-window"
        sent.append((x, y))
        return 2 if defect == "interrupted" else 0

    x = 800 if defect == "coordinates" else 200
    if defect is None:
        result = motion.move(session, x, 100, approve=approve, connect=connect, send=send)
        assert result["status"] == "SUBMITTED_PROTOCOL_ROUNDTRIP"
        assert result["visual_outcome_verified"] is False
    else:
        with pytest.raises(ValueError):
            motion.move(session, x, 100, approve=approve, connect=connect, send=send)
    assert session.closed and fake.closed == [fake.watched]
    assert sent == ([(200, 100)] if defect in (None, "interrupted") else [])
    for fd in opened:
        with pytest.raises(OSError):
            os.fstat(fd)
    with pytest.raises(ValueError, match="non active"):
        motion.move(session, 200, 100, approve=approve, connect=connect, send=send)


@pytest.mark.parametrize("defect", [None, "changed", "refused", "revoked", "interrupted"])
def test_native_click_requires_stable_approved_frame_and_never_replays(
    tmp_path: Path, defect: str | None,
) -> None:
    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    fake = FakePortal()
    fake.result["devices"] = 2
    fake.result["streams"][0][1]["mapping_id"] = "atlas-window"
    session = native.NativeSession(fake, "pointer")
    session.start()
    initial = _png_bytes()
    buffer = io.BytesIO()
    Image.new("RGB", (640, 480), "black").save(buffer, format="PNG")
    final = buffer.getvalue()
    frames = iter([initial, final if defect == "changed" else initial, final])
    sent: list[tuple[int, int]] = []

    def approve(plan: dict[str, Any]) -> str:
        assert plan["click"] is True
        assert (Path(plan["directory"]) / "before.png").read_bytes() == initial
        if defect == "revoked":
            fake.revoked = True
        return "wrong" if defect == "refused" else str(plan["approval_sha256"])

    def connect(handle: str) -> int:
        assert handle == fake.watched
        return os.open("/dev/null", os.O_RDONLY)

    def send(_fd: int, stream: dict[str, Any], x: int, y: int, active: Any) -> int:
        assert stream == active()
        sent.append((x, y))
        return 2 if defect == "interrupted" else 0

    options = {"frame": lambda: next(frames), "approve": approve,
               "connect": connect, "send": send}
    if defect is None:
        result = click.click(session, root, 200, 100, **options)
        assert result["status"] == "REVIEW_REQUIRED" and result["pixels_changed"] is True
        assert result["visual_outcome_verified"] is False
        directory = Path(result["directory"])
        assert (directory / "before.png").read_bytes() == initial
        assert (directory / "after.png").read_bytes() == final
        assert (directory / "attempt.json").is_file()
    else:
        with pytest.raises(ValueError):
            click.click(session, root, 200, 100, **options)
        if defect == "interrupted":
            directory = next(root.iterdir())
            assert (directory / "attempt.json").is_file()
            assert not (directory / "before.png").exists()
            assert "INDETERMINATE_DO_NOT_REPLAY" in (directory / "receipt.json").read_text()
        else:
            assert not list(root.iterdir())
    assert session.closed and sent == ([(200, 100)] if defect in (None, "interrupted") else [])
    with pytest.raises(ValueError, match="non active"):
        click.click(session, root, 200, 100, **options)


@pytest.mark.parametrize("mode", native.MODES)
def test_e07_observation_cannot_modify_consented_geometry(mode: str) -> None:
    fake = FakePortal()
    if mode == "pointer":
        fake.result["devices"] = portal.POINTER
        fake.result["streams"][0][1]["mapping_id"] = "test-region"
    session = native.NativeSession(fake, mode)
    session.start()
    original = session.require_active()
    changed = session.require_active()
    changed["size"][0] = 16384
    changed["node"] = 99
    assert session.require_active() == original
    if mode == "pointer":
        with pytest.raises(ValueError, match="hors fenêtre"):
            motion._plan(session, session.require_active(), 800, 100)
    session.close()
    with pytest.raises(ValueError, match="non active"):
        session.require_active()
