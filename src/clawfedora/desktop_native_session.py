"""Native XDG portal session lifecycle; no frame capture or input injection yet."""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from collections.abc import Callable
from contextlib import suppress
from importlib import import_module
from typing import Any, Protocol
from uuid import uuid4

from clawfedora import desktop_portal as portal

REQUEST = "org.freedesktop.portal.Request"
SESSION = "org.freedesktop.portal.Session"
TTL = 300
REQUEST_TIMEOUT = 60
MODES = ("observe", "pointer")
Options = dict[str, tuple[str, Any]]


class Transport(Protocol):
    def session_path(self, token: str) -> str: ...
    def watch_closed(self, session: str) -> None: ...
    def request(
        self, interface: str, method: str, args: tuple[Any, ...], options: Options,
    ) -> dict[str, Any]: ...
    def is_closed(self) -> bool: ...
    def close(self, session: str) -> None: ...


class GioTransport:
    """Dedicated user-bus connection; never reuse a handle from another process."""

    def __init__(self) -> None:
        try:
            gi = import_module("gi")
            gi.require_version("Gio", "2.0")
            self.gio = import_module("gi.repository.Gio")
            self.glib = import_module("gi.repository.GLib")
        except (ImportError, ValueError) as exc:
            raise ValueError("Gio/PyGObject indisponible dans cet interpréteur") from exc
        gio = self.gio
        self.context = self.glib.MainContext.new()
        self.context.push_thread_default()
        self.connection: Any = None
        self.closed = False
        self.subscription: int | None = None
        try:
            address = gio.dbus_address_get_for_bus_sync(gio.BusType.SESSION, None)
            flags = (gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
                     | gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION)
            self.connection = gio.DBusConnection.new_for_address_sync(
                address, flags, None, None,
            )
            self.connection.set_exit_on_close(False)
            name = self.connection.get_unique_name()
            if not isinstance(name, str) or not re.fullmatch(r":[0-9]+\.[0-9]+", name):
                raise ValueError("identité D-Bus invalide")
            self.sender = name[1:].replace(".", "_")
            result = self.connection.call_sync(
                "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                "GetNameOwner", self.glib.Variant("(s)", (portal.DESTINATION,)),
                self.glib.VariantType.new("(s)"), gio.DBusCallFlags.NO_AUTO_START, 3000, None,
            ).unpack()
            self.owner = result[0]
            if not isinstance(self.owner, str) or not re.fullmatch(r":[0-9]+\.[0-9]+", self.owner):
                raise ValueError("propriétaire du portail non vérifié")
        except BaseException:
            self.disconnect()
            raise

    def disconnect(self) -> None:
        try:
            if self.connection is not None and not self.connection.is_closed():
                self.connection.close_sync(None)
        finally:
            self.context.pop_thread_default()

    def session_path(self, token: str) -> str:
        return f"{portal.DESKTOP_PATH}/session/{self.sender}/{token}"

    def _pump(self) -> None:
        for _ in range(64):
            if not self.context.pending():
                break
            self.context.iteration(False)

    def is_closed(self) -> bool:
        self._pump()
        return self.closed or bool(self.connection.is_closed())

    def watch_closed(self, session: str) -> None:
        if self.subscription is not None:
            raise ValueError("une seule session par connexion")

        def closed(*_args: Any) -> None:
            self.closed = True

        self.subscription = self.connection.signal_subscribe(
            self.owner, SESSION, "Closed", session, None,
            self.gio.DBusSignalFlags.NONE, closed,
        )

    def _call(self, path: str, interface: str, method: str, signature: str,
              arguments: tuple[Any, ...]) -> Any:
        return self.connection.call_sync(
            self.owner, path, interface, method, self.glib.Variant(signature, arguments),
            None, self.gio.DBusCallFlags.NO_AUTO_START, 3000, None,
        ).unpack()

    def request(
        self, interface: str, method: str, args: tuple[Any, ...], options: Options,
    ) -> dict[str, Any]:
        if self.is_closed():
            raise ValueError("session du portail fermée")
        token = "clawfedora_" + uuid4().hex
        expected = f"{portal.DESKTOP_PATH}/request/{self.sender}/{token}"
        responses: list[Any] = []

        def response(*signal_args: Any) -> None:
            responses.append(signal_args[5].unpack())

        subscription = self.connection.signal_subscribe(
            self.owner, REQUEST, "Response", expected, None,
            self.gio.DBusSignalFlags.NONE, response,
        )
        actual: str | None = None
        complete = False
        try:
            values = {key: self.glib.Variant(kind, value) for key, (kind, value) in
                      (options | {"handle_token": ("s", token)}).items()}
            signatures = {"CreateSession": "(a{sv})", "SelectSources": "(oa{sv})",
                          "SelectDevices": "(oa{sv})", "Start": "(osa{sv})"}
            reply = self._call(portal.DESKTOP_PATH, interface, method,
                               signatures[method], (*args, values))
            if len(reply) != 1 or reply[0] != expected:
                # Close only our own request path, never an arbitrary returned object.
                raise ValueError("identité de requête divergente")
            actual = expected
            deadline = time.monotonic() + REQUEST_TIMEOUT
            while not responses and time.monotonic() < deadline and not self.is_closed():
                time.sleep(0.02)
            if self.is_closed() or len(responses) != 1:
                raise ValueError("requête interrompue ou expirée")
            code, result = responses[0]
            complete = True
            if type(code) is not int or code != 0 or not isinstance(result, dict):
                raise ValueError("consentement du portail refusé")
            return result
        finally:
            self.connection.signal_unsubscribe(subscription)
            if not complete:
                with suppress(Exception):
                    self._call(actual or expected, REQUEST, "Close", "()", ())

    def open_pipewire(self, session: str) -> int:
        return self._open_remote(session, portal.SOURCES, "OpenPipeWireRemote")

    def connect_eis(self, session: str) -> int:
        return self._open_remote(session, portal.DEVICES, "ConnectToEIS")

    def _open_remote(self, session: str, interface: str, method: str) -> int:
        if self.is_closed():
            raise ValueError("session du portail fermée")
        result, fd_list = self.connection.call_with_unix_fd_list_sync(
            self.owner, portal.DESKTOP_PATH, interface, method,
            self.glib.Variant("(oa{sv})", (session, {})),
            self.glib.VariantType.new("(h)"), self.gio.DBusCallFlags.NO_AUTO_START,
            3000, None, None,
        )
        handles = result.unpack()
        if (fd_list is None or fd_list.get_length() != 1 or len(handles) != 1
                or type(handles[0]) is not int or handles[0] != 0):
            raise ValueError("descripteur du portail divergent")
        fd = fd_list.get(handles[0])
        if type(fd) is not int or fd < 0:
            raise ValueError("descripteur du portail invalide")
        try:
            os.set_inheritable(fd, False)
            if self.is_closed():
                raise ValueError("portail fermé")
        except BaseException:
            os.close(fd)
            raise
        return fd

    def close(self, session: str) -> None:
        try:
            if not self.is_closed():
                self._call(session, SESSION, "Close", "()", ())
        finally:
            self.closed = True
            if self.subscription is not None:
                self.connection.signal_unsubscribe(self.subscription)
                self.subscription = None


class NativeSession:
    """Single-window, nonpersistent consent; transport injected for software tests."""

    def __init__(
        self, transport: Transport, mode: str, *, clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if mode not in MODES:
            raise ValueError("mode Wayland inconnu")
        self.transport = transport
        self.mode = mode
        self.clock = clock
        self.handle: str | None = None
        self.expires: float | None = None
        self.closed = False
        self.stream: dict[str, Any] | None = None
        self.events: list[str] = []

    def start(self) -> dict[str, Any]:
        if self.handle is not None or self.closed:
            raise ValueError("session déjà décidée")
        interface = portal.SOURCES if self.mode == "observe" else portal.DEVICES
        token = "clawfedora_" + uuid4().hex
        self.handle = self.transport.session_path(token)
        try:
            self.transport.watch_closed(self.handle)
            created = self.transport.request(
                interface, "CreateSession", (), {"session_handle_token": ("s", token)},
            )
            if created.get("session_handle") != self.handle:
                raise ValueError("identité de session divergente")
            if self.mode == "pointer":
                self.transport.request(portal.DEVICES, "SelectDevices", (self.handle,),
                                       {"types": ("u", portal.POINTER), "persist_mode": ("u", 0)})
            options: Options = {"types": ("u", portal.WINDOW), "multiple": ("b", False)}
            if self.mode == "observe":
                options["persist_mode"] = ("u", 0)
            self.transport.request(portal.SOURCES, "SelectSources", (self.handle,), options)
            result = self.transport.request(interface, "Start", (self.handle, ""), {})
            if result.get("restore_token") or result.get("clipboard_enabled"):
                raise ValueError("permission persistante ou presse-papiers non autorisé")
            devices = result.get("devices", 0)
            expected = portal.POINTER if self.mode == "pointer" else 0
            if type(devices) is not int or devices != expected:
                raise ValueError("périphériques accordés hors périmètre")
            self.stream = _stream(result)
            if self.transport.is_closed():
                raise ValueError("portail fermé avant validation")
            self.expires = self.clock() + TTL
            self.events.append("CONSENT_GRANTED")
            return {"mode": self.mode, "source_type": "WINDOW", "devices": devices,
                    "qualification": "PENDING", "capture": False, "input": False}
        except BaseException:
            self.close("REFUSED_OR_INTERRUPTED")
            raise

    def require_active(self) -> dict[str, Any]:
        if self.closed or self.expires is None or self.stream is None:
            raise ValueError("session non active")
        if self.transport.is_closed():
            self.close("PORTAL_CLOSED")
            raise ValueError("portail fermé")
        if self.clock() >= self.expires:
            self.close("EXPIRED")
            raise ValueError("consentement expiré")
        # The stream contains a mutable list of logical dimensions. A caller
        # must not be able to change the consented geometry via an observation.
        return {**self.stream, "size": list(self.stream["size"])}

    def close(self, reason: str = "REVOKED") -> None:
        if self.closed:
            return
        self.closed = True
        self.stream = None
        self.events.append(reason)
        if self.handle is not None:
            self.transport.close(self.handle)


def _stream(result: dict[str, Any]) -> dict[str, Any]:
    streams = result.get("streams")
    if not isinstance(streams, (list, tuple)) or len(streams) != 1:
        raise ValueError("une seule fenêtre accordée requise")
    stream = streams[0]
    if not isinstance(stream, (list, tuple)) or len(stream) != 2:
        raise ValueError("flux du portail invalide")
    node, props = stream
    if (type(node) is not int or not 0 < node <= 0xFFFFFFFF
            or not isinstance(props, dict) or type(props.get("source_type")) is not int
            or props["source_type"] != portal.WINDOW):
        raise ValueError("source fenêtre non vérifiée")
    size = props.get("size")
    if (not isinstance(size, (tuple, list)) or len(size) != 2
            or any(type(n) is not int or not 0 < n <= 16384 for n in size)):
        raise ValueError("dimensions logiques non vérifiées")
    serial = props.get("pipewire-serial")
    if serial is not None and (type(serial) is not int or not 0 < serial < 2**64):
        raise ValueError("identité PipeWire invalide")
    stream_info: dict[str, Any] = {"node": node, "serial": serial, "size": list(size)}
    mapping = props.get("mapping_id")
    if mapping is not None:
        if (not isinstance(mapping, str) or not 1 <= len(mapping.encode()) <= 256
                or any(not char.isprintable() for char in mapping)):
            raise ValueError("identité de région EIS invalide")
        stream_info["mapping_id"] = mapping
    return stream_info


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Recette native du consentement Wayland")
    parser.add_argument("--mode", choices=MODES, default="observe")
    parser.add_argument("--request-consent", action="store_true")
    args = parser.parse_args(argv)
    if (not args.request_consent or portal.session_type() != "wayland"
            or not os.isatty(0) or os.geteuid() == 0):
        print("WAYLAND_SESSION=REFUSED terminal Wayland utilisateur et consentement explicite requis")
        return 2
    try:
        transport = GioTransport()
        try:
            session = NativeSession(transport, args.mode)
            try:
                result = session.start()
                session.require_active()
            finally:
                session.close()
        finally:
            transport.disconnect()
    except (Exception, KeyboardInterrupt):
        print("WAYLAND_SESSION=REFUSED_OR_INCOMPLETE")
        return 2
    print(json.dumps({**result, "status": "CONSENT_TESTED", "closed": True}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
