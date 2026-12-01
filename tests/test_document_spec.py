from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from clawfedora.document_spec import SUPPORTS, canonical_bytes, inspect, normalize

FIXTURE = Path(__file__).resolve().parents[1] / "docs/editorial-demo/atlas-document-spec.json"


def sample() -> dict[str, Any]:
    result: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return result


def test_normalized_contract_is_stable_across_supports() -> None:
    raw = json.dumps(sample(), ensure_ascii=False)
    normalized = normalize(raw)
    assert normalize(canonical_bytes(normalized).decode()) == normalized
    reports = [inspect(raw, support) for support in SUPPORTS]
    assert len({report["source_sha256"] for report in reports}) == 1
    assert all(report["verdict"] == "STRUCTURE_VALID" for report in reports)
    assert all(not report["rendered"] and not report["publication_approved"] for report in reports)
    assert all(not report["source_bytes_verified"] for report in reports)


@pytest.mark.parametrize(
    "path", ["../private", "/etc/passwd", "docs/../private", "https://x", "a//b"],
)
def test_source_paths_are_local_and_canonical(path: str) -> None:
    spec = sample()
    spec["sources"][0]["path"] = path
    with pytest.raises(ValueError, match="chemin"):
        normalize(json.dumps(spec))


def test_private_sources_cannot_be_declared_public() -> None:
    spec = sample()
    spec["sources"][0]["visibility"] = "private"
    with pytest.raises(ValueError, match="privée"):
        normalize(json.dumps(spec))
    spec["visibility"] = "private"
    with pytest.raises(ValueError, match="référence privée"):
        normalize(json.dumps(spec))
    for block in spec["blocks"]:
        block["visibility"] = "private"
    assert inspect(json.dumps(spec), "notion")["verdict"] == "STRUCTURE_VALID"
    with pytest.raises(ValueError, match="GitHub"):
        inspect(json.dumps(spec), "github")


@pytest.mark.parametrize("field,value", [
    ("schema_version", "2.0.0"), ("visibility", []), ("document_id", "../x"),
    ("language", "xx"), ("title", "a" * 181),
])
def test_bad_root_fields_are_refused(field: str, value: Any) -> None:
    spec = sample()
    spec[field] = value
    with pytest.raises(ValueError):
        normalize(json.dumps(spec))


def test_duplicate_ids_unknown_references_and_ragged_tables_are_refused() -> None:
    spec = sample()
    spec["blocks"][1]["id"] = "intro"
    with pytest.raises(ValueError, match="dupliqué"):
        normalize(json.dumps(spec))
    spec = sample()
    spec["blocks"][0]["sources"] = ["missing"]
    with pytest.raises(ValueError, match="référence"):
        normalize(json.dumps(spec))
    spec = sample()
    spec["blocks"][3]["rows"] = [["too short"]]
    with pytest.raises(ValueError, match="liste"):
        normalize(json.dumps(spec))


def test_unknown_fields_duplicate_keys_and_invalid_palette_are_refused() -> None:
    spec = sample()
    spec["publish"] = True
    with pytest.raises(ValueError, match="champs"):
        normalize(json.dumps(spec))
    raw = json.dumps(sample())
    with pytest.raises(ValueError, match="dupliquée"):
        normalize(
            raw.replace('"schema_version":', '"schema_version":"1.0.0","schema_version":', 1)
        )
    spec = sample()
    spec["identity"]["palette"] = ["#FFFFFF"] * 3
    with pytest.raises(ValueError, match="contraste"):
        normalize(json.dumps(spec))


def test_limits_and_unknown_target_are_refused() -> None:
    with pytest.raises(ValueError, match="budget"):
        normalize("x" * 60001)
    with pytest.raises(ValueError, match="inconnue"):
        inspect(json.dumps(sample()), "html")
