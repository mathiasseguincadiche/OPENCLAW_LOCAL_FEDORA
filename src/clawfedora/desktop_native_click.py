"""Operator-only click rehearsal with private before/after evidence."""
from __future__ import annotations

import argparse
import io
import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PIL import Image

from clawfedora import browser_rehearsal as proof
from clawfedora import desktop_native_capture as capture
from clawfedora import desktop_native_motion as motion
from clawfedora import desktop_native_session as native
from clawfedora import desktop_portal as portal
from clawfedora.notion_write import _digest
from clawfedora.visual_capture import _private_destination, _validate_private_directory

Frame = Callable[[], bytes]


def _pixels(data: bytes) -> tuple[tuple[int, int], bytes]:
    capture._validate_png(data)
    with Image.open(io.BytesIO(data)) as image:
        return image.size, image.convert("RGBA").tobytes()


def _frame(session: native.NativeSession, open_remote: Callable[[str], int]) -> bytes:
    stream = session.require_active()
    if session.handle is None:
        raise ValueError("session absente")
    fd = open_remote(session.handle)
    try:
        data = capture._pull(fd, stream, session.require_active)
        if session.require_active() != stream:
            raise ValueError("flux divergent")
        return data
    finally:
        os.close(fd)


def click(
    session: native.NativeSession, root: Path, x: int, y: int, *,
    frame: Frame, approve: Callable[[dict[str, Any]], str],
    connect: Callable[[str], int], send: motion.Sender,
) -> dict[str, Any]:
    directory: Path | None = None
    attempted = False
    try:
        _validate_private_directory(root)
        stream = session.require_active()
        plan = motion._plan(session, stream, x, y)
        before = frame()
        before_meta = capture._validate_png(before)
        if session.require_active() != stream:
            raise ValueError("flux divergent")
        directory = _private_destination(root, prefix="wayland-click-")
        proof._write_exclusive(directory / "before.png", before)
        plan.update(action="left_click_rehearsal", click=True,
                    before={**before_meta, "filename": "before.png"},
                    directory=str(directory))
        digest = _digest(plan)
        if approve({**plan, "approval_sha256": digest}) != digest:
            raise ValueError("clic non approuvé")
        if session.require_active() != stream or session.handle is None:
            raise ValueError("session divergente")
        if _pixels(frame()) != _pixels(before):
            raise ValueError("image modifiée depuis l'approbation")
        if session.require_active() != stream:
            raise ValueError("session divergente")
        proof._write_exclusive(directory / "attempt.json", proof._encoded({
            "approval_sha256": digest, "status": "ATTEMPTED_DO_NOT_REPLAY",
        }))
        attempted = True
        fd = connect(session.handle)
        try:
            if session.require_active() != stream:
                raise ValueError("session divergente")
            status = send(fd, stream, x, y, session.require_active)
            if status != 0 or session.require_active() != stream:
                raise ValueError("clic interrompu ou indéterminé")
        finally:
            os.close(fd)
        after = frame()
        after_meta = capture._validate_png(after)
        if session.require_active() != stream:
            raise ValueError("session divergente")
        changed = _pixels(before) != _pixels(after)
        proof._write_exclusive(directory / "after.png", after)
        body = {**plan, "approval_sha256": digest,
                "after": {**after_meta, "filename": "after.png"},
                "status": "REVIEW_REQUIRED", "pixels_changed": changed,
                "visual_outcome_verified": False, "qualification": "PENDING",
                "classification": "private_local_only"}
        receipt = {**body, "receipt_sha256": _digest(body)}
        session.require_active()
        proof._write_exclusive(directory / "receipt.json", proof._encoded(receipt))
        return receipt
    except BaseException:
        if directory is not None:
            for name in ("before.png", "after.png", "receipt.json"):
                (directory / name).unlink(missing_ok=True)
            if attempted:
                proof._write_exclusive(directory / "receipt.json", proof._encoded({
                    "status": "INDETERMINATE_DO_NOT_REPLAY", "qualification": "PENDING",
                }))
            else:
                directory.rmdir()
        raise
    finally:
        session.close("CLICK_SESSION_ENDED")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Clic unique sur une fenêtre de recette")
    parser.add_argument("--x", type=int, required=True)
    parser.add_argument("--y", type=int, required=True)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--request-consent", action="store_true")
    parser.add_argument("--test-window-only", action="store_true")
    args = parser.parse_args(argv)
    if (not args.request_consent or not args.test_window_only
            or portal.session_type() != "wayland" or not os.isatty(0) or os.geteuid() == 0):
        print("WAYLAND_CLICK=REFUSED fenêtre de recette et consentement explicite requis")
        return 2
    try:
        _validate_private_directory(args.output_dir)
        capture._gst()
        sender = motion._load_sender(click=True)
        transport = native.GioTransport()
        try:
            session = native.NativeSession(transport, "pointer")
            try:
                session.start()
                result = click(
                    session, args.output_dir, args.x, args.y,
                    frame=lambda: _frame(session, transport.open_pipewire),
                    approve=lambda plan: motion._confirm(plan, session),
                    connect=transport.connect_eis, send=sender,
                )
            finally:
                session.close()
        finally:
            transport.disconnect()
    except (Exception, KeyboardInterrupt):
        print("WAYLAND_CLICK=REFUSED_OR_INDETERMINATE do not replay")
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
