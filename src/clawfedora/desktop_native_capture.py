"""Capture one consented Wayland window through the restricted PipeWire remote."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import time
from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from typing import Any

from PIL import Image

from clawfedora import browser_rehearsal as proof
from clawfedora import desktop_native_session as native
from clawfedora import desktop_portal as portal
from clawfedora.notion_write import _digest
from clawfedora.visual_capture import _private_destination, _validate_private_directory

MAX_BYTES = 16 * 1024 * 1024
MAX_DIMENSION = 4096
CAPTURE_TIMEOUT = 10
POLL_NS = 100_000_000


def _gst() -> Any:
    gi = import_module("gi")
    gi.require_version("Gst", "1.0")
    gst = import_module("gi.repository.Gst")
    gst.init(None)
    return gst


def _pull(
    fd: int, stream: dict[str, Any], active: Callable[[], dict[str, Any]],
) -> bytes:
    gst = _gst()
    pipeline = gst.Pipeline.new(None)
    names = ("pipewiresrc", "capsfilter", "videoconvert", "pngenc", "appsink")
    elements = [gst.ElementFactory.make(name) for name in names]
    if pipeline is None or any(element is None for element in elements):
        raise ValueError("éléments GStreamer requis indisponibles")
    source, caps, convert, encoder, sink = elements
    source.set_property("fd", fd)
    if stream["serial"] is not None:
        if source.find_property("target-object") is None:
            raise ValueError("identité PipeWire série non prise en charge")
        source.set_property("target-object", str(stream["serial"]))
    else:
        source.set_property("path", str(stream["node"]))
    caps.set_property("caps", gst.Caps.from_string(
        f"video/x-raw,width=(int)[1,{MAX_DIMENSION}],height=(int)[1,{MAX_DIMENSION}]",
    ))
    sink.set_property("sync", False)
    sink.set_property("max-buffers", 1)
    sink.set_property("drop", True)
    sink.set_property("wait-on-eos", False)
    for element in elements:
        pipeline.add(element)
    for upstream, downstream in zip(elements, elements[1:], strict=False):
        if not upstream.link(downstream):
            raise ValueError("chaîne vidéo indisponible")
    try:
        active()
        if pipeline.set_state(gst.State.PLAYING) == gst.StateChangeReturn.FAILURE:
            raise ValueError("démarrage du flux refusé")
        deadline = time.monotonic() + CAPTURE_TIMEOUT
        bus = pipeline.get_bus()
        while time.monotonic() < deadline:
            active()
            if bus.pop_filtered(gst.MessageType.ERROR | gst.MessageType.EOS) is not None:
                raise ValueError("flux PipeWire interrompu")
            sample = sink.emit("try-pull-sample", POLL_NS)
            if sample is None:
                continue
            active()
            buffer = sample.get_buffer()
            if buffer is None or not 0 < buffer.get_size() <= MAX_BYTES:
                raise ValueError("taille du PNG hors limites")
            return bytes(buffer.extract_dup(0, buffer.get_size()))
        raise ValueError("délai de capture dépassé")
    finally:
        pipeline.set_state(gst.State.NULL)


def _validate_png(data: bytes) -> dict[str, Any]:
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_BYTES:
        raise ValueError("image hors limites")
    with Image.open(io.BytesIO(data)) as image:
        width, height = image.size
        if (image.format != "PNG" or getattr(image, "n_frames", None) != 1
                or not 1 <= width <= MAX_DIMENSION or not 1 <= height <= MAX_DIMENSION):
            raise ValueError("format ou dimensions de capture invalides")
        image.verify()
    return {"width": width, "height": height, "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(), "filename": "window.png"}


def capture(
    session: native.NativeSession, root: Path, *,
    open_remote: Callable[[str], int],
    pull: Callable[[int, dict[str, Any], Callable[[], dict[str, Any]]], bytes] = _pull,
) -> dict[str, Any]:
    _validate_private_directory(root)
    if session.mode != "observe" or session.handle is None:
        raise ValueError("session d'observation requise")
    stream = session.require_active()
    fd = open_remote(session.handle)
    try:
        session.require_active()
        data = pull(fd, stream, session.require_active)
        metadata = _validate_png(data)
        session.require_active()
    finally:
        os.close(fd)
    directory = _private_destination(root, prefix="wayland-frame-")
    image_path = directory / "window.png"
    receipt_path = directory / "receipt.json"
    try:
        session.require_active()
        proof._write_exclusive(image_path, data)
        session.require_active()
        body = {
            "schema": 1, "scope": "NATIVE_WAYLAND_WINDOW", "status": "CAPTURED",
            "qualification": "PENDING", "classification": "private_local_only",
            "source_type": "WINDOW", "logical_size": stream["size"],
            "capture": metadata, "input": False, "remote_write": False,
        }
        receipt = {**body, "receipt_sha256": _digest(body)}
        proof._write_exclusive(receipt_path, proof._encoded(receipt))
        session.require_active()
    except BaseException:
        image_path.unlink(missing_ok=True)
        receipt_path.unlink(missing_ok=True)
        directory.rmdir()
        raise
    return {**receipt, "directory": str(directory)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Capturer une fenêtre Wayland consentie")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--request-consent", action="store_true")
    args = parser.parse_args(argv)
    if (not args.request_consent or portal.session_type() != "wayland"
            or not os.isatty(0) or os.geteuid() == 0):
        print("WAYLAND_CAPTURE=REFUSED consentement explicite requis")
        return 2
    try:
        _validate_private_directory(args.output_dir)
        _gst()
        transport = native.GioTransport()
        try:
            session = native.NativeSession(transport, "observe")
            try:
                session.start()
                result = capture(session, args.output_dir, open_remote=transport.open_pipewire)
            finally:
                session.close()
        finally:
            transport.disconnect()
    except (Exception, KeyboardInterrupt):
        print("WAYLAND_CAPTURE=REFUSED_OR_INCOMPLETE")
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
