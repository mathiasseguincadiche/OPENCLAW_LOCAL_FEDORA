"""One operator-approved absolute pointer motion in the mapped Wayland window."""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import select
import stat
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from clawfedora import desktop_native_session as native
from clawfedora import desktop_portal as portal
from clawfedora.notion_write import _digest

Active = Callable[[], dict[str, Any]]
Sender = Callable[[int, dict[str, Any], int, int, Active], int]
Callback = ctypes.CFUNCTYPE(ctypes.c_int)
ADAPTER = Path(".local/lib/clawfedora/libclawfedora-eis.so")


def _load_sender(*, click: bool = False) -> Sender:
    path = Path.home() / ADAPTER
    if (any(item.is_symlink() for item in (path, *path.parents))
            or not path.is_file() or path.stat().st_uid != os.geteuid()
            or stat.S_IMODE(path.stat().st_mode) & 0o022):
        raise ValueError("adaptateur libei local vérifié requis")
    library = ctypes.CDLL(str(path))
    function = library.clawfedora_eis_click if click else library.clawfedora_eis_move
    function.argtypes = [
        ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.c_uint32, ctypes.c_uint32, Callback,
    ]
    function.restype = ctypes.c_int

    def send(fd: int, stream: dict[str, Any], x: int, y: int, active: Active) -> int:
        def check() -> int:
            try:
                return int(active() == stream)
            except BaseException:
                return 0

        callback = Callback(check)
        return int(function(fd, stream["mapping_id"].encode(), *stream["size"], x, y, callback))

    return send


def _plan(session: native.NativeSession, stream: dict[str, Any], x: int, y: int) -> dict[str, Any]:
    if session.mode != "pointer" or not session.handle or not stream.get("mapping_id"):
        raise ValueError("session pointeur et correspondance de région requises")
    width, height = stream["size"]
    if type(x) is not int or type(y) is not int or not 0 <= x < width or not 0 <= y < height:
        raise ValueError("coordonnées logiques hors fenêtre")
    return {
        "schema": 1, "scope": "NATIVE_WAYLAND_POINTER", "action": "absolute_motion",
        "session_binding_sha256": _digest({"handle": session.handle, "stream": stream}),
        "logical_size": [width, height], "x": x, "y": y,
        "click": False, "keyboard": False, "remote_write": False,
    }


def move(
    session: native.NativeSession, x: int, y: int, *,
    approve: Callable[[dict[str, Any]], str],
    connect: Callable[[str], int], send: Sender,
) -> dict[str, Any]:
    try:
        stream = session.require_active()
        plan = _plan(session, stream, x, y)
        digest = _digest(plan)
        if approve({**plan, "approval_sha256": digest}) != digest:
            raise ValueError("déplacement non approuvé")
        if session.require_active() != stream or session.handle is None:
            raise ValueError("session ou fenêtre divergente")
        fd = connect(session.handle)
        try:
            if session.require_active() != stream:
                raise ValueError("session ou fenêtre divergente")
            status = send(fd, stream, x, y, session.require_active)
            if status != 0 or session.require_active() != stream:
                raise ValueError("déplacement interrompu ou résultat indéterminé")
        finally:
            os.close(fd)
        body = {**plan, "approval_sha256": digest, "status": "SUBMITTED_PROTOCOL_ROUNDTRIP",
                "qualification": "PENDING", "visual_outcome_verified": False}
        return {**body, "receipt_sha256": _digest(body)}
    finally:
        # EIS may only be connected once per portal session; never retry a partial effect.
        session.close("MOTION_SESSION_ENDED")


def _confirm(plan: dict[str, Any], session: native.NativeSession) -> str:
    print(json.dumps(plan, ensure_ascii=False, indent=2), flush=True)
    print("Relire la fenêtre et les coordonnées. Saisir l'empreinte exacte pour déplacer :",
          flush=True)
    while True:
        session.require_active()
        if select.select([sys.stdin], [], [], 0.2)[0]:
            return sys.stdin.readline(128).strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Déplacement unique du pointeur Wayland")
    parser.add_argument("--x", type=int, required=True)
    parser.add_argument("--y", type=int, required=True)
    parser.add_argument("--request-consent", action="store_true")
    args = parser.parse_args(argv)
    if (not args.request_consent or portal.session_type() != "wayland"
            or not os.isatty(0) or os.geteuid() == 0):
        print("WAYLAND_MOTION=REFUSED consentement explicite requis")
        return 2
    try:
        sender = _load_sender()
        transport = native.GioTransport()
        try:
            session = native.NativeSession(transport, "pointer")
            try:
                session.start()
                result = move(
                    session, args.x, args.y, approve=lambda plan: _confirm(plan, session),
                    connect=transport.connect_eis, send=sender,
                )
            finally:
                session.close()
        finally:
            transport.disconnect()
    except (Exception, KeyboardInterrupt):
        print("WAYLAND_MOTION=REFUSED_OR_INDETERMINATE do not replay")
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
