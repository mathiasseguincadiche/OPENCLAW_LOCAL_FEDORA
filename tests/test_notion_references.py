"""Reference capture is bounded, redacted and scoped to the inventory."""
from __future__ import annotations

import json
import os
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from clawfedora import notion_link_check as probe
from clawfedora import notion_native_inventory as ni
from clawfedora import notion_references as refs
from clawfedora import notion_write as nw

ROOT = "a" * 32
PAGE = "b" * 32
SOURCE = "c" * 32
EXERCISE = "d" * 32
MISSING = "e" * 32
TABLE = "f" * 32
CELL = "1" * 32
IMAGE = "2" * 32
BOOKMARK = "3" * 32
PAGE_LINK = "4" * 32


def _block(
    ident: str, kind: str, parent: str, has_children: bool = False, **payload: Any,
) -> dict[str, Any]:
    parent_kind = "block_id" if parent == TABLE else "page_id"
    return {"id": ident, "object": "block", "type": kind, kind: payload,
            "parent": {"type": parent_kind, parent_kind: parent}, "has_children": has_children}


@pytest.fixture
def reference_capture(monkeypatch: pytest.MonkeyPatch) -> tuple[dict[str, Any], datetime]:
    now = datetime.now(UTC)
    items = {
        ROOT: [
            _block(PAGE, "child_page", ROOT),
            _block(
                SOURCE, "paragraph", ROOT, rich_text=[
                    {"mention": {"type": "page", "page": {"id": PAGE}}},
                    {"mention": {"type": "page", "page": {"id": MISSING}}},
                    {"href": f"https://app.notion.com/p/Exercice-{PAGE}#{EXERCISE}"},
                    {"href": f"https://app.notion.com/p/Mauvaise-page-{ROOT}#{EXERCISE}"},
                    {"text": {"link": {"url": "https://github.com/example/wiki/actions/runs/1"}}},
                    {"href": "https://github.com/example/wiki"},
                    {"mention": {"type": "link_preview", "link_preview": {
                        "url": "https://docs.github.com/en/actions",
                    }}},
                    {"href": "https://example.invalid/public"},
                    {"href": "https://example.invalid/private?token=NE-PAS-COPIER"},
                    {"href": "https://example.invalid/a#ancre-privee"},
                ],
            ),
            _block(IMAGE, "image", ROOT, type="file", file={
                "url": "https://signed.invalid/image?signature=SECRET",
                "expiry_time": (now - timedelta(minutes=3)).isoformat(),
            }),
            _block(BOOKMARK, "bookmark", ROOT, url="https://example.invalid/bookmark"),
            _block(PAGE_LINK, "link_to_page", ROOT, type="page_id", page_id=PAGE),
        ],
        PAGE: [
            _block(EXERCISE, "paragraph", PAGE, rich_text=[{"plain_text": "Texte privé"}]),
            _block(TABLE, "table", PAGE, has_children=True),
        ],
        TABLE: [_block(CELL, "table_row", TABLE, cells=[[{"href": f"#{EXERCISE}"}]])],
    }
    pages = {
        ROOT: {"id": ROOT, "object": "page"},
        PAGE: {"id": PAGE, "object": "page", "parent": {"type": "page_id", "page_id": ROOT},
               "cover": {"type": "file", "file": {
                   "url": "https://signed.invalid/cover",
                   "expiry_time": (now + timedelta(hours=1)).isoformat(),
               }}, "properties": {"documentation": {
                   "type": "url", "url": "https://developers.notion.com/reference/block",
               }}},
    }
    calls = []

    def get(path: str, params: dict[str, str]) -> dict[str, Any]:
        calls.append(path)
        _, _, kind, ident, *_ = path.split("/")
        if kind == "pages":
            return pages[ident]
        return {"results": items[ident], "has_more": False, "next_cursor": None}

    monkeypatch.setattr(ni, "_get", get)
    monkeypatch.setattr(ni.time, "sleep", lambda _: None)
    bundle = refs.capture_references(ROOT)
    assert set(calls) == {
        f"/v1/pages/{ROOT}", f"/v1/pages/{PAGE}", f"/v1/blocks/{ROOT}/children",
        f"/v1/blocks/{PAGE}/children", f"/v1/blocks/{TABLE}/children",
    }

    def reject_network(*args: Any) -> None:
        raise AssertionError("offline audit used Notion")

    monkeypatch.setattr(ni, "_get", reject_network)
    return bundle, now + timedelta(minutes=5)


def test_audit_resolves_notion_links_and_redacts_sensitive_urls(
    reference_capture: tuple[dict[str, Any], datetime],
) -> None:
    bundle, now = reference_capture
    report = refs.audit(bundle, root_page=ROOT, as_of=now)
    assert report["counts_by_status"] == {
        "block_anchor_page_mismatch": 1,
        "not_verified": 8,
        "outside_observed_inventory": 1,
        "present_in_inventory": 4,
        "temporary_url_expired": 1,
        "temporary_url_unexpired_unverified": 1,
    }
    rendered = json.dumps([bundle, report], ensure_ascii=False)
    for private in ("https://", "SECRET", "NE-PAS-COPIER", "Texte privé", "ancre-privee"):
        assert private not in rendered
    assert [row["slot"] for row in report["references"] if row["source_id"] == CELL] == ["cell"]
    classified = [row["kind"] for row in report["references"]]
    assert {"github", "github_ci", "documentation", "external", "redacted_url"} <= set(classified)
    assert report == refs.audit(bundle, root_page=ROOT, as_of=now)
    assert report["report_sha256"] == nw._digest(
        {k: v for k, v in report.items() if k != "report_sha256"}
    )


def test_audit_uses_scoped_operator_observations(
    reference_capture: tuple[dict[str, Any], datetime],
) -> None:
    bundle, now = reference_capture
    sources = {
        row["kind"]: row["reference_id"] for row in bundle["references"]
        if row["kind"] in refs.EXTERNAL
    }
    missing = next(row["reference_id"] for row in bundle["references"]
                   if row["target_id"] == MISSING)
    expected = {"github": (404, "unknown", "absence_unconfirmed"),
                "github_ci": (403, "unknown", "access_restricted"),
                "documentation": (410, "public", "broken_confirmed_public"),
                "external": (429, "unknown", "network_or_server_limited")}
    evidence = [{
        "reference_id": sources[kind], "observed_at": now.isoformat(), "result": "http",
        "status_code": code, "visibility": visibility,
    } for kind, (code, visibility, _) in expected.items()]
    evidence.append({"reference_id": missing, "observed_at": now.isoformat(),
                     "result": "missing_confirmed"})
    observations = {"schema": 1, "capture_sha256": bundle["capture_sha256"], "entries": evidence}
    report = refs.audit(bundle, root_page=ROOT, as_of=now, observations=observations)
    statuses = {row["reference_id"]: row["status"] for row in report["references"]}
    assert all(statuses[sources[kind]] == result for kind, (_, _, result) in expected.items())
    assert statuses[missing] == "broken_confirmed_manual"
    with pytest.raises(ValueError, match="hors périmètre ou répétée"):
        refs.audit(bundle, root_page=ROOT, as_of=now,
                   observations={**observations, "entries": evidence + evidence[:1]})
    with pytest.raises(ValueError, match="hors fenêtre"):
        refs.audit(bundle, root_page=ROOT, as_of=now - timedelta(seconds=1),
                   observations=observations)


def test_audit_refuses_tampered_references_and_wrong_scope(
    reference_capture: tuple[dict[str, Any], datetime],
) -> None:
    bundle, now = reference_capture
    damaged = deepcopy(bundle)
    damaged["references"][0]["source_id"] = MISSING
    with pytest.raises(ValueError, match="source.*hors périmètre"):
        refs.audit(damaged, root_page=ROOT, as_of=now)
    damaged = deepcopy(bundle)
    damaged["references"].pop()
    with pytest.raises(ValueError, match="empreinte de capture"):
        refs.audit(damaged, root_page=ROOT, as_of=now)
    with pytest.raises(ValueError, match="hors périmètre"):
        refs.audit(bundle, root_page=MISSING, as_of=now)


@pytest.mark.skipif(os.name != "posix", reason="private POSIX files")
def test_audit_cli_keeps_report_private(
    tmp_path: Path, reference_capture: tuple[dict[str, Any], datetime],
    capsys: pytest.CaptureFixture[str],
) -> None:
    bundle, now = reference_capture
    tmp_path.chmod(0o700)
    source, output = tmp_path / "references.json", tmp_path / "audit.json"
    source.write_text(json.dumps(bundle), encoding="utf-8")
    source.chmod(0o600)
    args = ["audit", "--page", ROOT, "--capture-file", str(source), "--output", str(output),
            "--as-of", now.isoformat()]
    assert refs.main(args) == 0
    assert output.stat().st_mode & 0o777 == 0o600
    assert json.loads(output.read_text())["remote_write"] is False
    assert refs.main(args) == 2
    assert ROOT not in capsys.readouterr().out


def _approved_links(bundle: dict[str, Any]) -> dict[str, Any]:
    urls = [
        ("https://docs.github.com/en/actions", "public"),
        ("https://github.com/example/wiki", "unknown"),
        ("https://example.invalid/bookmark", "unknown"),
    ]
    entries = []
    for url, visibility in urls:
        target = refs._url(url)
        reference = next(row for row in bundle["references"]
                         if row["url_sha256"] == target.url_sha256)
        entries.append({"reference_id": reference["reference_id"], "url": url,
                        "visibility": visibility})
    return {"schema": 1, "capture_sha256": bundle["capture_sha256"], "entries": entries}


def test_approved_external_checks_are_bound_and_redacted(
    reference_capture: tuple[dict[str, Any], datetime], monkeypatch: pytest.MonkeyPatch,
) -> None:
    bundle, _ = reference_capture
    selection = _approved_links(bundle)
    calls = []
    monkeypatch.setattr(probe, "_public_ip", lambda _: "93.184.216.34")

    def head(host: str, path: str, address: str) -> int:
        calls.append((host, path, address))
        if host == "example.invalid":
            raise OSError("sensitive network error")
        return 410 if host == "docs.github.com" else 404

    monkeypatch.setattr(probe, "_head", head)
    with pytest.raises(ValueError, match="non approuvée"):
        probe.check(bundle, ROOT, selection, approval="f" * 64)
    assert calls == []
    observed = probe.check(bundle, ROOT, selection, approval=nw._digest(selection))
    assert len(calls) == 3
    assert calls[0] == ("docs.github.com", "/en/actions", "93.184.216.34")
    report = refs.audit(bundle, root_page=ROOT, as_of=datetime.now(UTC), observations=observed)
    statuses = {row["reference_id"]: row["status"] for row in report["references"]}
    assert [statuses[row["reference_id"]] for row in selection["entries"]] == [
        "broken_confirmed_public", "absence_unconfirmed", "network_or_server_limited",
    ]
    rendered = json.dumps(observed)
    assert "https://" not in rendered and "93.184.216.34" not in rendered
    assert "sensitive network error" not in rendered


def test_link_selection_rejects_tampering_before_any_network(
    reference_capture: tuple[dict[str, Any], datetime], monkeypatch: pytest.MonkeyPatch,
) -> None:
    bundle, _ = reference_capture
    original = _approved_links(bundle)

    def forbidden(*args: Any) -> str:
        raise AssertionError("unapproved DNS request")

    monkeypatch.setattr(probe, "_public_ip", forbidden)
    for change in ("different", "query", "duplicate", "other_capture"):
        selected = deepcopy(original)
        if change == "different":
            selected["entries"][0]["url"] = "https://docs.github.com/en/other"
        elif change == "query":
            selected["entries"][0]["url"] += "?token=secret"
        elif change == "duplicate":
            selected["entries"].append(selected["entries"][0])
        else:
            selected["capture_sha256"] = "f" * 64
        with pytest.raises(ValueError):
            probe.check(bundle, ROOT, selected, approval=nw._digest(selected))


@pytest.mark.parametrize("url", [
    "http://docs.github.com/en/actions", "https://127.0.0.1/",
    "https://[::1]/", "https://user:pass@example.org/", "https://example.org:444/",
    "https://example.org/a?token=secret", "https://example.org/a#secret",
    "https://host.internal/", "https://example.org/a\\\\b",
])
def test_unsafe_external_destinations_refused(url: str) -> None:
    with pytest.raises(ValueError):
        probe._destination(url)


@pytest.mark.parametrize("address", [
    "127.0.0.1", "10.0.0.1", "169.254.169.254", "100.64.0.1",
    "192.168.1.1", "224.0.0.1", "::1", "fc00::1", "::ffff:127.0.0.1",
    "64:ff9b::a00:1", "64:ff9b:1::a00:1",
])
def test_dns_mixed_public_private_answers_are_refused(
    monkeypatch: pytest.MonkeyPatch, address: str,
) -> None:
    monkeypatch.setattr(probe.socket, "getaddrinfo", lambda *_, **__: [
        (2, 1, 6, "", ("93.184.216.34", 443)),
        (2, 1, 6, "", (address, 443)),
    ])
    with pytest.raises(ValueError, match="adresse non publique"):
        probe._public_ip("example.org")


def test_public_dns_returns_numeric_address(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(probe.socket, "getaddrinfo", lambda *_, **__: [
        (2, 1, 6, "", ("93.184.216.34", 443)),
    ])
    assert probe._public_ip("example.org") == "93.184.216.34"


def test_redirect_is_reported_without_following(
    reference_capture: tuple[dict[str, Any], datetime], monkeypatch: pytest.MonkeyPatch,
) -> None:
    bundle, _ = reference_capture
    selection = _approved_links(bundle)
    selection["entries"] = selection["entries"][:1]
    calls = []
    monkeypatch.setattr(probe, "_public_ip", lambda _: "93.184.216.34")

    def head(host: str, path: str, address: str) -> int:
        calls.append((host, path, address))
        return 302

    monkeypatch.setattr(probe, "_head", head)
    observed = probe.check(bundle, ROOT, selection, approval=nw._digest(selection))
    assert len(calls) == 1
    report = refs.audit(bundle, root_page=ROOT, as_of=datetime.now(UTC), observations=observed)
    assert report["counts_by_status"]["http_redirect_unverified"] == 1


def test_head_enforces_tls_and_uses_only_the_pinned_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = probe.ssl.create_default_context()
    raw, secured, response, connection = (MagicMock() for _ in range(4))
    response.status = 302
    connection.getresponse.return_value = response
    raw.__enter__.return_value = raw
    secured.__enter__.return_value = secured
    dial = MagicMock(return_value=raw)
    wrap = MagicMock(return_value=secured)
    monkeypatch.setattr(probe.ssl, "create_default_context", lambda: context)
    monkeypatch.setattr(context, "wrap_socket", wrap)
    monkeypatch.setattr(probe.socket, "create_connection", dial)
    constructor = MagicMock(return_value=connection)
    monkeypatch.setattr(probe, "HTTPSConnection", constructor)
    assert probe._head("docs.github.com", "/en/actions", "93.184.216.34") == 302
    assert context.minimum_version == probe.ssl.TLSVersion.TLSv1_2
    assert context.check_hostname and context.verify_mode == probe.ssl.CERT_REQUIRED
    dial.assert_called_once_with(("93.184.216.34", 443), timeout=probe.TIMEOUT)
    wrap.assert_called_once_with(raw, server_hostname="docs.github.com")
    constructor.assert_called_once_with("docs.github.com", timeout=probe.TIMEOUT, context=context)
    connection.request.assert_called_once_with(
        "HEAD", "/en/actions", headers={"User-Agent": "ClawFedora-Link-Audit/1"},
    )
    response.close.assert_called_once()
    connection.close.assert_called_once()
