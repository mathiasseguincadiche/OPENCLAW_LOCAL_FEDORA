"""Check explicitly approved Notion external references without retaining URLs."""
from __future__ import annotations

import argparse
import ipaddress
import re
import socket
import ssl
from datetime import UTC, datetime
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from clawfedora import notion_inventory_diff as nd
from clawfedora import notion_references as refs
from clawfedora import notion_write as nw

MAX_TARGETS = 20
TIMEOUT = 4.0
HOST = re.compile(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
                  r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")
SELECTION_FIELDS = {"schema", "capture_sha256", "entries"}
ENTRY_FIELDS = {"reference_id", "url", "visibility"}


def _destination(url: str) -> tuple[str, str]:
    target = refs._url(url)
    parts = urlsplit(url)
    host = parts.hostname or ""
    if (
        target.kind not in refs.EXTERNAL or parts.scheme != "https"
        or parts.netloc != host or HOST.fullmatch(host) is None
        or any(not 33 <= ord(char) <= 126 or char == "\\" for char in url)
        or host.endswith((".local", ".internal", ".localhost", ".home.arpa", ".onion"))
    ):
        raise nw.NotionWriteError("destination HTTPS publique non admissible")
    return host, parts.path or "/"


def _selection(
    bundle: dict[str, Any], root: str, selection: object,
) -> list[dict[str, Any]]:
    _, _, references = refs._validated_bundle(bundle, nw._id(root))
    if (
        not isinstance(selection, dict) or set(selection) != SELECTION_FIELDS
        or type(selection["schema"]) is not int or selection["schema"] != 1
        or selection["capture_sha256"] != bundle["capture_sha256"]
        or not isinstance(selection["entries"], list)
        or not 1 <= len(selection["entries"]) <= MAX_TARGETS
    ):
        raise nw.NotionWriteError("sélection de liens incompatible ou hors budget")
    selected: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in selection["entries"]:
        if not isinstance(row, dict) or set(row) != ENTRY_FIELDS:
            raise nw.NotionWriteError("entrée de sélection invalide")
        ident, url = row["reference_id"], row["url"]
        if (
            not isinstance(ident, str) or ident not in references or ident in seen
            or not isinstance(url, str) or row["visibility"] not in ("public", "unknown")
        ):
            raise nw.NotionWriteError("référence hors périmètre ou répétée")
        reference = references[ident]
        target = refs._url(url)
        if (
            reference["kind"] not in refs.EXTERNAL or target.kind != reference["kind"]
            or target.url_sha256 != reference["url_sha256"]
        ):
            raise nw.NotionWriteError("URL différente de la référence capturée")
        _destination(url)
        seen.add(ident)
        selected.append(row)
    return selected


def _public_ip(host: str) -> str:
    # Reject the entire DNS answer if any address is outside the public Internet.
    # The chosen numeric address is then used for the socket, without resolving
    # the hostname again; TLS still verifies the original hostname.
    answers = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    addresses: list[str] = []
    for answer in answers:
        raw = str(answer[4][0])
        address = ipaddress.ip_address(raw)
        if (
            not address.is_global or address.is_multicast or address.is_reserved
            or address.is_loopback or address.is_link_local or address.is_unspecified
            or (isinstance(address, ipaddress.IPv6Address) and (
                address not in ipaddress.IPv6Network("2000::/3")
                or address.ipv4_mapped is not None or address.sixtofour is not None
                or address.teredo is not None or address.scope_id is not None
            ))
        ):
            raise nw.NotionWriteError("résolution vers une adresse non publique")
        addresses.append(str(address))
    if not addresses:
        raise nw.NotionWriteError("résolution DNS vide")
    return addresses[0]


def _head(host: str, path: str, address: str) -> int:
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    connection = HTTPSConnection(host, timeout=TIMEOUT, context=context)
    try:
        with (
            socket.create_connection((address, 443), timeout=TIMEOUT) as raw,
            context.wrap_socket(raw, server_hostname=host) as secured,
        ):
            connection.sock = secured
            connection.request("HEAD", path, headers={"User-Agent": "ClawFedora-Link-Audit/1"})
            response = connection.getresponse()
            try:
                return response.status
            finally:
                response.close()
    finally:
        connection.close()


def check(
    bundle: dict[str, Any], root: str, selection: object, *, approval: str,
) -> dict[str, Any]:
    rows = _selection(bundle, root, selection)
    if approval != nw._digest(selection):
        raise nw.NotionWriteError("empreinte de sélection non approuvée")
    captured_at = refs._utc(bundle["inventory"]["captured_at"])
    if captured_at > datetime.now(UTC):
        raise nw.NotionWriteError("capture datée dans le futur")
    entries: list[dict[str, Any]] = []
    for row in rows:
        host, path = _destination(row["url"])
        entry: dict[str, Any] = {"reference_id": row["reference_id"]}
        try:
            address = _public_ip(host)
            code = _head(host, path, address)
        except (OSError, ValueError, HTTPException):
            entry["result"] = "network_error"
        else:
            if type(code) is not int or not 200 <= code <= 599:
                entry["result"] = "network_error"
            else:
                entry.update(result="http", status_code=code, visibility=row["visibility"])
        entry["observed_at"] = datetime.now(UTC).isoformat()
        entries.append(entry)
    observations = {"schema": 1, "capture_sha256": bundle["capture_sha256"], "entries": entries}
    # Reuse the existing observation validation and reporting contract.
    refs.audit(bundle, root_page=root, as_of=datetime.now(UTC), observations=observations)
    return observations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Vérifier une sélection privée de liens Notion")
    parser.add_argument("--page", required=True)
    parser.add_argument("--capture-file", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--approve-sha256")
    args = parser.parse_args(argv)
    try:
        bundle = nd._load_snapshot(args.capture_file)
        selection = nd._load_snapshot(args.selection)
        if not isinstance(bundle, dict):
            raise nw.NotionWriteError("capture invalide")
        rows = _selection(bundle, args.page, selection)
        if args.approve_sha256 is None:
            if args.output is not None:
                raise nw.NotionWriteError("aperçu sans fichier de sortie")
            print(f"NOTION_LINKS=PREVIEW targets={len(rows)} approval_sha256={nw._digest(selection)}")
            return 0
        if args.output is None:
            raise nw.NotionWriteError("destination privée requise")
        output = nd._private_path(args.output)
        if output.exists():
            raise nw.NotionWriteError("destination déjà présente")
        result = check(bundle, args.page, selection, approval=args.approve_sha256)
        nd._write_private_report(output, result)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        # Never print network exceptions or raw URLs from a private wiki.
        print("NOTION_LINKS=REFUSED sélection, capture, réseau ou destination invalide")
        return 2
    print(f"NOTION_LINKS=REVIEW_REQUIRED observations={len(result['entries'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
