"""Native inventory is bounded, read-only and fails closed on incomplete traversal."""
from __future__ import annotations

import json
import os
from collections import Counter
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from clawfedora import notion_duplicates as duplicates
from clawfedora import notion_inventory_diff as nd
from clawfedora import notion_native_inventory as ni
from clawfedora import notion_rationalization as rational
from clawfedora import notion_semantic_review as semantic
from clawfedora import notion_write as nw

ROOT = "a" * 32
PAGE = "b" * 32
DB = "c" * 32
SOURCE = "d" * 32
VIEW = "e" * 32
BLOCK = "f" * 32


def _parent(kind: str, ident: str) -> dict[str, str]:
    return {"type": kind, kind: ident}


def _block(ident: str, kind: str, parent: str, **payload: Any) -> dict[str, Any]:
    return {"id": ident, "object": "block", "type": kind, kind: payload,
            "parent": _parent("page_id", parent), "has_children": False}


def _list(*items: dict[str, Any], cursor: str | None = None) -> dict[str, Any]:
    return {"results": list(items), "has_more": cursor is not None, "next_cursor": cursor}


def _fake(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict[str, str]]]:
    calls: list[tuple[str, dict[str, str]]] = []
    responses = {
        f"/v1/pages/{ROOT}": {"id": ROOT, "object": "page"},
        f"/v1/pages/{PAGE}": {"id": PAGE, "object": "page",
                             "parent": _parent("page_id", ROOT)},
        f"/v1/blocks/{PAGE}/children": _list(
            _block(BLOCK, "paragraph", PAGE, rich_text=[{"plain_text": "privé"}]),
        ),
        f"/v1/databases/{DB}": {"id": DB, "object": "database",
                               "parent": _parent("page_id", ROOT),
                               "data_sources": [{"id": SOURCE}]},
        f"/v1/data_sources/{SOURCE}": {
            "id": SOURCE, "object": "data_source", "parent": _parent("database_id", DB),
            "properties": {"Suivi": {"type": "rollup"}, "Module": {"type": "relation"}},
        },
        "/v1/views": _list({"id": VIEW}),
        f"/v1/views/{VIEW}": {"id": VIEW, "object": "view",
                             "parent": _parent("database_id", DB), "type": "gallery"},
    }

    def get(path: str, params: dict[str, str]) -> dict[str, Any]:
        calls.append((path, dict(params)))
        if path == f"/v1/blocks/{ROOT}/children":
            if "start_cursor" not in params:
                return _list(_block(PAGE, "child_page", ROOT), cursor="next")
            return _list(_block(DB, "child_database", ROOT))
        return responses[path]

    monkeypatch.setattr(ni, "_get", get)
    monkeypatch.setattr(ni.time, "sleep", lambda _: None)
    return calls


def test_recursive_pages_pagination_database_relations_and_views(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _fake(monkeypatch)
    report = ni.capture(ROOT)
    assert report["counts"] == {
        "page": 2, "block": 3, "database": 1, "data_source": 1, "view": 1,
    }
    assert report["remote_write"] is False and report["native_render_verified"] is False
    assert "privé" not in json.dumps(report, ensure_ascii=False)
    schema = next(r for r in report["objects"] if r["category"] == "data_source")
    assert schema["property_types"] == {"rollup": 1, "relation": 1}
    assert ("/v1/views", {"database_id": DB, "page_size": "100"}) in calls
    assert ni.capture(ROOT)["structure_sha256"] == report["structure_sha256"]


def test_scope_and_repeated_cursor_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake(monkeypatch)
    old = ni._get

    def foreign(path: str, params: dict[str, str]) -> dict[str, Any]:
        if path == f"/v1/pages/{PAGE}":
            return {"id": PAGE, "object": "page", "parent": _parent("page_id", DB)}
        return old(path, params)

    monkeypatch.setattr(ni, "_get", foreign)
    with pytest.raises(ValueError, match="hors du wiki"):
        ni.capture(ROOT)
    monkeypatch.setattr(ni, "_get", lambda *_: _list({"id": PAGE}, cursor="repeat"))
    with pytest.raises(ValueError, match="curseur"):
        ni.Inventory().list_items("/v1/views", {"database_id": DB})


def test_no_network_in_plan_and_private_capture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _fake(monkeypatch)
    tmp_path.chmod(0o700)
    out = tmp_path / "inventory.json"
    args = ["--page", ROOT, "--output", str(out)]
    assert ni.main(args) == 0 and calls == [] and not out.exists()
    assert ni.main([*args, "--capture"]) == 0
    assert out.stat().st_mode & 0o777 == 0o600
    assert json.loads(out.read_text())["root_page"] == ROOT
    before = len(calls)
    assert ni.main([*args, "--capture"]) == 2 and len(calls) == before


def test_transport_refuses_other_endpoints_before_reading_token() -> None:
    for path, params in [
        ("/v1/search", {}), ("/v1/views", {}),
        (f"/v1/pages/{ROOT}", {"start_cursor": "x"}),
        (f"/v1/blocks/{ROOT}/children", {"start_cursor": "x&evil=1"}),
    ]:
        with pytest.raises(ValueError, match="endpoint"):
            ni._get(path, params)


def test_hosted_urls_are_volatile_but_external_url_is_not() -> None:
    first = {"file": {"url": "https://private/one", "expiry_time": "now"},
             "external": {"url": "https://example.org"}}
    second = {"file": {"url": "https://private/two", "expiry_time": "later"},
              "external": {"url": "https://example.org"}}
    assert ni._stable(first) == ni._stable(second)
    second["external"]["url"] = "https://changed.example.org"
    assert ni._stable(first) != ni._stable(second)


def _row(report: dict[str, Any], category: str, ident: str) -> dict[str, Any]:
    return next(r for r in report["objects"] if (r["category"], r["id"]) == (category, ident))


def _seal(report: dict[str, Any]) -> None:
    report["counts"] = dict(Counter(r["category"] for r in report["objects"]))
    report["structure_sha256"] = nw._digest(report["objects"])
    if report["schema"] == ni.SCHEMA:
        report.pop("inventory_sha256", None)
        report["inventory_sha256"] = nw._digest(report)


def test_diff_detects_move_and_effective_content_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake(monkeypatch)
    get = ni._get
    before = ni.capture(ROOT)

    def revised(path: str, params: dict[str, str]) -> dict[str, Any]:
        if path == f"/v1/blocks/{PAGE}/children":
            return _list()
        if path == f"/v1/blocks/{ROOT}/children" and "start_cursor" in params:
            return _list(
                _block(DB, "child_database", ROOT),
                _block(BLOCK, "paragraph", ROOT, rich_text=[{"plain_text": "nouveau texte privé"}]),
            )
        if path == f"/v1/data_sources/{SOURCE}":
            data = deepcopy(get(path, params))
            data["properties"]["Nouveau nom"] = data["properties"].pop("Module")
            return data
        if path == f"/v1/views/{VIEW}":
            return {**get(path, params), "filter": {"test": "secret"}}
        return get(path, params)

    monkeypatch.setattr(ni, "_get", revised)
    after = ni.capture(ROOT)
    report = nd.compare(before, after, root_page=ROOT)
    modified = {(r["category"], r["id"]): r for r in report["modified"]}
    block = modified["block", BLOCK]
    assert block["structure"]["parent_id"] == {"before": PAGE, "after": ROOT}
    assert "observable_sha256" in block["fingerprints"] and "text_sha256" in block["fingerprints"]
    source = modified["data_source", SOURCE]
    assert "properties_sha256" in source["fingerprints"] and not source["metadata_changed"]
    assert "observable_sha256" in modified["view", VIEW]["fingerprints"]
    assert report["added"] == report["absent"] == report["reordered"] == []
    assert "nouveau texte privé" not in json.dumps(report, ensure_ascii=False)
    assert "Nouveau nom" not in json.dumps(report, ensure_ascii=False)
    assert "secret" not in json.dumps(report)
    assert report == nd.compare(before, after, root_page=ROOT)
    assert report["report_sha256"] == nw._digest(
        {k: v for k, v in report.items() if k != "report_sha256"}
    )


def test_diff_detects_reorder_and_absent_objects(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake(monkeypatch)
    before = ni.capture(ROOT)
    after = deepcopy(before)
    _row(after, "block", PAGE)["position"] = 1
    _row(after, "block", DB)["position"] = 0
    after["objects"].remove(_row(after, "view", VIEW))
    added_id = "1" * 32
    after["objects"].append({**_row(after, "block", BLOCK), "id": added_id, "position": 1})
    _seal(after)
    report = nd.compare(before, after, root_page=ROOT)
    assert [(x["category"], x["id"]) for x in report["added"]] == [("block", added_id)]
    assert [(x["category"], x["id"]) for x in report["absent"]] == [("view", VIEW)]
    assert report["reordered"] == [{
        "category": "block", "parent_id": ROOT, "before": [PAGE, DB], "after": [DB, PAGE],
    }]
    assert all(not row["fingerprints"] for row in report["modified"])


def test_diff_distinguishes_ordinal_shift_from_reorder(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake(monkeypatch)
    before = ni.capture(ROOT)
    after = deepcopy(before)
    _row(after, "block", PAGE)["position"] = 1
    _row(after, "block", DB)["position"] = 2
    after["objects"].append({
        **_row(before, "block", BLOCK), "id": "1" * 32, "parent_id": ROOT, "position": 0,
    })
    _seal(after)
    assert nd.compare(before, after, root_page=ROOT)["reordered"] == []


def test_diff_keeps_legacy_and_new_fingerprints_separate(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake(monkeypatch)
    report = ni.capture(ROOT)
    legacy = deepcopy(report)
    legacy["schema"] = 1
    del legacy["inventory_sha256"]
    for row in legacy["objects"]:
        del row["observable_sha256"]
        row.pop("properties_sha256", None)
    _seal(legacy)
    assert nd.compare(legacy, legacy, root_page=ROOT)["modified"] == []
    with pytest.raises(ValueError, match="schémas.*différents"):
        nd.compare(legacy, report, root_page=ROOT)


@pytest.mark.parametrize(("field", "value"), [
    ("root_page", PAGE), ("assessment", "partial"), ("api_version", "2025-09-03"),
    ("schema", True), ("limitations", []), ("requests", 1), ("remote_write", True),
    ("counts", {"page": True}), ("inventory_sha256", "0" * 64),
])
def test_diff_refuses_incompatible_inventory(
    monkeypatch: pytest.MonkeyPatch, field: str, value: Any,
) -> None:
    _fake(monkeypatch)
    report = ni.capture(ROOT)
    with pytest.raises(ValueError):
        nd.compare(report, {**report, field: value}, root_page=ROOT)


@pytest.mark.parametrize("damage", ["altered", "cycle", "gap", "child_missing", "foreign", "dupe"])
def test_diff_refuses_inconsistent_tree(monkeypatch: pytest.MonkeyPatch, damage: str) -> None:
    _fake(monkeypatch)
    report = ni.capture(ROOT)
    other = deepcopy(report)
    if damage == "altered":
        _row(other, "view", VIEW)["sha256"] = "0" * 64
    elif damage == "cycle":
        _row(other, "page", PAGE)["parent_id"] = PAGE
        child = _row(other, "block", PAGE)
        child.update(parent_id=PAGE, position=1)
        _row(other, "block", DB)["position"] = 0
    elif damage == "gap":
        _row(other, "block", DB)["position"] = 2
    elif damage == "child_missing":
        other["objects"].remove(_row(other, "page", PAGE))
    elif damage == "foreign":
        _row(other, "view", VIEW)["parent_id"] = PAGE
    else:
        other["objects"].append(_row(other, "block", DB))
    if damage != "altered":
        _seal(other)
    with pytest.raises(ValueError):
        nd.compare(report, other, root_page=ROOT)


def test_diff_ignores_transport_metadata_in_observable_fingerprint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fake(monkeypatch)
    get = ni._get
    before = ni.capture(ROOT)

    def revised(path: str, params: dict[str, str]) -> dict[str, Any]:
        data = get(path, params)
        if path == f"/v1/pages/{ROOT}":
            return {**data, "last_edited_time": "2026-11-27T12:00:00Z"}
        return data

    monkeypatch.setattr(ni, "_get", revised)
    after = ni.capture(ROOT)
    changes = nd.compare(before, after, root_page=ROOT)["modified"]
    assert len(changes) == 1
    assert set(changes[0]["fingerprints"]) == {"sha256"}


@pytest.mark.skipif(os.name != "posix", reason="private POSIX files")
def test_diff_cli_privacy_and_fail_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    calls = _fake(monkeypatch)
    snapshot = ni.capture(ROOT)
    count = len(calls)
    tmp_path.chmod(0o700)
    source, output = tmp_path / "inventory.json", tmp_path / "report.json"
    source.write_text(json.dumps(snapshot), encoding="utf-8")
    source.chmod(0o600)
    args = ["--page", ROOT, "--before", str(source), "--after", str(source),
            "--output", str(output)]
    assert nd.main(args) == 0
    assert output.stat().st_mode & 0o777 == 0o600
    assert json.loads(output.read_text())["modified"] == []
    assert ROOT not in capsys.readouterr().out
    assert nd.main(args) == 2
    output.unlink()

    source.chmod(0o644)
    assert nd.main(args) == 2 and not output.exists()
    source.chmod(0o600)
    (tmp_path / ".git").touch()
    assert nd.main(args) == 2 and not output.exists()
    (tmp_path / ".git").unlink()
    linked = tmp_path / "linked.json"
    linked.symlink_to(source)
    assert nd.main([*args, "--after", str(linked)]) == 2 and not output.exists()
    source.write_text('{"schema": 2, "schema": 2}', encoding="utf-8")
    assert nd.main(args) == 2 and not output.exists()
    assert len(calls) == count


def _duplicate_snapshot(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    old_get = _fake(monkeypatch)
    get = ni._get
    copy_id, original_id, nested_id, lexical_id = ("1" * 32, "2" * 32, "3" * 32, "4" * 32)
    text = "Préparer le serveur et vérifier les sauvegardes avant le déploiement"
    similar = "Préparer le serveur et vérifier les sauvegardes après le déploiement"
    def label(value: str) -> list[dict[str, str]]:
        return [{"plain_text": value}]

    def revised(path: str, params: dict[str, str]) -> dict[str, Any]:
        if path == f"/v1/blocks/{ROOT}/children" and "start_cursor" in params:
            return _list(
                _block(DB, "child_database", ROOT),
                _block(copy_id, "synced_block", ROOT, synced_from={"block_id": original_id}),
                {**_block(original_id, "synced_block", ROOT, synced_from=None),
                 "has_children": True},
                _block(lexical_id, "paragraph", ROOT, rich_text=label(similar)),
                _block("5" * 32, "paragraph", ROOT, rich_text=label(text.upper())),
                _block("6" * 32, "image", ROOT),
                _block("7" * 32, "image", ROOT),
                _block("8" * 32, "child_database", ROOT),
            )
        if path == f"/v1/blocks/{PAGE}/children":
            return _list(_block(BLOCK, "paragraph", PAGE, rich_text=label(text)))
        if path == f"/v1/blocks/{original_id}/children":
            return _list(_block(nested_id, "paragraph", original_id, rich_text=label(text)))
        if path == f"/v1/databases/{'8' * 32}":
            return {**get(f"/v1/databases/{DB}", params), "id": "8" * 32,
                    "data_sources": [{"id": "9" * 32}]}
        if path == f"/v1/data_sources/{'9' * 32}":
            return {**get(f"/v1/data_sources/{SOURCE}", params), "id": "9" * 32,
                    "parent": _parent("database_id", "8" * 32)}
        if path == "/v1/views" and params["database_id"] == "8" * 32:
            return _list()
        return get(path, params)

    monkeypatch.setattr(ni, "_get", revised)
    report = ni.capture(ROOT)
    assert not any(path == f"/v1/blocks/{copy_id}/children" for path, _ in old_get)
    return report


def _annotations(snapshot: dict[str, Any], *entries: dict[str, Any]) -> dict[str, Any]:
    return {"schema": 1, "root_page": ROOT, "structure_sha256": snapshot["structure_sha256"],
            "entries": list(entries)}


def test_duplicates_from_native_inventory(monkeypatch: pytest.MonkeyPatch) -> None:
    snapshot = _duplicate_snapshot(monkeypatch)
    report = duplicates.analyze(snapshot, root_page=ROOT)
    groups = {group["family"]: group for group in report["findings"]}
    assert set(groups) == {"exact", "database"}
    assert [row["id"] for row in groups["exact"]["objects"]] == ["3" * 32, "5" * 32, BLOCK]
    assert [row["id"] for row in groups["database"]["objects"]] == ["8" * 32, DB]
    assert groups["exact"]["status"] == "protected_context"
    assert groups["database"]["status"] == "review_required"
    assert {row["id"] for row in report["protected_objects"]} == {"1" * 32, "2" * 32, "3" * 32}
    assert set(report["coverage"]["annotation_based_families"].values()) == {"not_examined"}


def test_duplicate_annotations_and_lexical_candidates(monkeypatch: pytest.MonkeyPatch) -> None:
    snapshot = _duplicate_snapshot(monkeypatch)
    evidence = _annotations(
        snapshot, {"category": "page", "id": PAGE, "context": ["archive", "installation"]},
        {"category": "block", "id": BLOCK,
         "text": "Préparer le serveur et vérifier les sauvegardes avant le déploiement",
         "truth_key": "source-privee", "semantic_key": "equivalence-privee",
         "function_key": "fonction-privee", "organization_key": "niveau-prive",
         "navigation_target": {"category": "page", "id": PAGE}},
        {"category": "block", "id": "4" * 32,
         "text": "Préparer le serveur et vérifier les sauvegardes après le déploiement",
         "truth_key": "source-privee", "semantic_key": "equivalence-privee",
         "function_key": "fonction-privee", "organization_key": "niveau-prive",
         "context": ["security_reminder", "teaching_repetition"],
         "navigation_target": {"category": "page", "id": PAGE}},
        *({"category": "block", "id": digit * 32, "diagram_sha256": "f" * 64}
          for digit in ("6", "7")),
    )
    report = duplicates.analyze(snapshot, root_page=ROOT, evidence=evidence)
    assert {group["family"] for group in report["findings"]} == {
        "exact", "semantic", "functional", "navigation", "organizational",
        "source_of_truth", "diagram", "database",
    }
    semantic = {group["signal"]: group for group in report["findings"]
                if group["family"] == "semantic"}
    lexical = semantic["lexical_similarity"]
    assert lexical["similarity_percent"] >= duplicates.MIN_SIMILARITY
    assert lexical["status"] == "protected_context"
    assert {flag for item in lexical["objects"] for flag in item["context"]} == {
        "archive", "installation", "security_reminder", "teaching_repetition",
    }
    assert semantic["operator_annotated_equivalence"]["status"] == "protected_context"
    result = json.dumps(report, ensure_ascii=False)
    for private in ("Préparer", "source-privee", "fonction-privee", "niveau-prive", "f" * 64):
        assert private not in result
    assert report == duplicates.analyze(snapshot, root_page=ROOT, evidence=evidence)
    assert report["report_sha256"] == nw._digest(
        {key: value for key, value in report.items() if key != "report_sha256"}
    )


@pytest.mark.parametrize("annotation", [
    {"id": "0" * 32, "context": ["archive"]},
    {"text": "ne correspond pas au texte capturé"},
    {"context": ["nom privé"]},
    {"diagram_sha256": "f" * 64},
    {"navigation_target": {"category": "page", "id": "0" * 32}},
    {"navigation_target": "https://example.invalid"},
    {"function_key": ["privé"]},
])
def test_duplicate_annotations_refuse_invalid_evidence(
    monkeypatch: pytest.MonkeyPatch, annotation: dict[str, Any],
) -> None:
    snapshot = _duplicate_snapshot(monkeypatch)
    record = {"category": "block", "id": BLOCK, **annotation}
    with pytest.raises(ValueError):
        duplicates.analyze(snapshot, root_page=ROOT, evidence=_annotations(snapshot, record))


def test_duplicate_analysis_refuses_tampered_inputs(monkeypatch: pytest.MonkeyPatch) -> None:
    snapshot = _duplicate_snapshot(monkeypatch)
    evidence = _annotations(snapshot, {"category": "page", "id": PAGE, "context": ["archive"]})
    with pytest.raises(ValueError, match="incompatibles"):
        duplicates.analyze(snapshot, root_page=ROOT,
                           evidence={**evidence, "structure_sha256": "0" * 64})
    snapshot["structure_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="structure divergente"):
        duplicates.analyze(snapshot, root_page=ROOT)


@pytest.mark.skipif(os.name != "posix", reason="private POSIX files")
def test_duplicate_cli_private_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    snapshot = _duplicate_snapshot(monkeypatch)
    tmp_path.chmod(0o700)
    inventory, evidence, output = (tmp_path / name for name in ("capture", "annotations", "report"))
    inventory.write_text(json.dumps(snapshot), encoding="utf-8")
    inventory.chmod(0o600)
    evidence.write_text("null", encoding="utf-8")
    evidence.chmod(0o600)

    def refuse_get(*args: Any) -> None:
        raise AssertionError("network used by the offline audit")

    monkeypatch.setattr(ni, "_get", refuse_get)
    args = ["--page", ROOT, "--inventory", str(inventory), "--output", str(output)]
    assert duplicates.main([*args, "--evidence", str(evidence)]) == 2
    assert not output.exists()
    assert duplicates.main(args) == 0
    assert output.stat().st_mode & 0o777 == 0o600
    original = output.read_bytes()
    assert duplicates.main(args) == 2
    assert output.read_bytes() == original
    assert ROOT not in capsys.readouterr().out


def _semantic_selection(snapshot: dict[str, Any]) -> dict[str, Any]:
    return _annotations(
        snapshot, {"category": "page", "id": PAGE, "context": ["installation"]},
        {"category": "block", "id": BLOCK,
         "text": "Préparer le serveur et vérifier les sauvegardes avant le déploiement"},
        {"category": "block", "id": "4" * 32,
         "text": "Préparer le serveur et vérifier les sauvegardes après le déploiement"},
    )


def test_local_semantic_review_preserves_context_and_rejects_unapproved_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshot = _duplicate_snapshot(monkeypatch)
    evidence = _semantic_selection(snapshot)
    (tmp_path / ".openclaw-fedora-runtime").touch()
    repo_root = Path(__file__).resolve().parents[1]
    plan = semantic.preview(snapshot, evidence, ROOT)
    assert len(plan["pairs"]) == 1
    assert "Préparer" not in json.dumps(plan, ensure_ascii=False)
    calls = []
    model = "gemma4:12b-it-q4_K_M"

    def local_request(url: str, **kwargs: Any) -> dict[str, Any]:
        calls.append((url, kwargs))
        if url.endswith("/api/version"):
            return {"version": semantic.root_contract(repo_root, "runtime_versions.yaml")[
                "ollama"]["version"]}
        if url.endswith("/api/tags"):
            return {"models": [{"name": model, "digest": "a" * 64, "size": 100,
                                "details": {"quantization_level": "Q4_K_M"}}]}
        assert url == semantic.ollama_api.ENDPOINT + "/api/generate"
        assert kwargs["payload"]["model"] == model
        assert kwargs["payload"]["format"] == semantic.SCHEMA
        return {"model": model, "done": True, "done_reason": "stop",
                "response": '{"verdict":"contradiction"}'}

    monkeypatch.setattr(semantic.ollama_api, "request_json", local_request)
    with pytest.raises(ValueError, match="non approuvée"):
        semantic.review(repo_root, tmp_path, snapshot, evidence, ROOT, approval="f" * 64)
    assert calls == []
    state = tmp_path / "state"
    state.mkdir()
    (state / "model-identities.json").write_text(json.dumps({
        "models": {model: {"digest": "a" * 64, "quantization_level": "Q4_K_M"}},
    }))
    report = semantic.review(repo_root, tmp_path, snapshot, evidence, ROOT,
                             approval=plan["approval_sha256"])
    assert report["pairs_examined"] == 1
    row = report["observations"][0]
    assert row["verdict"] == "contradiction" and row["status"] == "protected_context"
    assert report["remote_write"] is False and report["qualified_as_exhaustive"] is False
    assert "Préparer" not in json.dumps(report, ensure_ascii=False)
    assert report["report_sha256"] == nw._digest(
        {key: value for key, value in report.items() if key != "report_sha256"}
    )
    assert semantic.validate_report(report, snapshot, evidence, ROOT) == report
    rationalized = rational.plan(snapshot, root_page=ROOT, annotations=evidence,
                                 semantic_report=report)
    issue = next(row for row in rationalized["issues"]
                 if row["signal"] == "semantic_contradiction")
    assert issue["proof"]["report_sha256"] == report["report_sha256"]
    assert issue["proof"]["observation"]["status"] == "protected_context"
    assert rationalized["executable"] is False
    for altered in ({"verdict": "delete"}, {"status": "review_required"}):
        tampered = deepcopy(report)
        tampered["observations"][0].update(altered)
        tampered["report_sha256"] = nw._digest(
            {key: value for key, value in tampered.items() if key != "report_sha256"}
        )
        with pytest.raises(ValueError, match="constat sémantique"):
            rational.plan(snapshot, root_page=ROOT, annotations=evidence,
                          semantic_report=tampered)
    changed = deepcopy(evidence)
    changed["entries"][1]["text"] = "Texte différent"
    with pytest.raises(ValueError, match="empreinte"):
        semantic.preview(snapshot, changed, ROOT)


@pytest.mark.parametrize("response", [
    '{"verdict":"delete"}', '{"verdict":"equivalent","action":"delete"}',
    '{"verdict":"equivalent","verdict":"different"}', '{"verdict":[]}',
    'not json',
])
def test_semantic_response_is_strict(response: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(semantic.ollama_api, "request_json", lambda *_, **__: {
        "model": "local", "done": True, "done_reason": "stop", "response": response,
    })
    with pytest.raises(ValueError):
        semantic._verdict("local", "A", "B", 8192)


@pytest.mark.parametrize(("model", "reason"), [("other", "stop"), ("local", "length")])
def test_semantic_refuses_truncated_or_other_model(
    model: str, reason: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(semantic.ollama_api, "request_json", lambda *_, **__: {
        "model": model, "done": True, "done_reason": reason,
        "response": '{"verdict":"equivalent"}',
    })
    with pytest.raises(ValueError, match="incomplète"):
        semantic._verdict("local", "A", "B", 8192)
