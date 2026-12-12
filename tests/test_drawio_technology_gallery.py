"""D06: all fictitious graphs and variants are reproducible, not native evidence."""
import json
from pathlib import Path

from clawfedora.drawio import _document
from clawfedora.drawio_catalog_cache import _sha
from clawfedora.drawio_technology_gallery import VARIANTS, prepare, reference, references

ROOT = Path(__file__).resolve().parents[1]


def test_all_technology_reference_variants_are_generic(tmp_path: Path) -> None:
    cases = references(ROOT)
    assert len(cases) == 9
    for case in cases:
        original, _ = reference(ROOT, case, "light")
        for variant in VARIANTS:
            graph, item = reference(ROOT, case, variant)
            for key in ("nodes", "edges", "node_types", "edge_labels", "boundary_paths"):
                assert original.get(key) == graph.get(key)
            assert all(int(node) < len(graph["nodes"]) for node in item["queries"])
            artifacts = prepare(ROOT, tmp_path, case, variant)
            assert artifacts == prepare(ROOT, tmp_path, case, variant)
            manifest = json.loads(artifacts["manifest.json"])
            assert manifest["native_rendering"] == "NOT_TESTED"
            assert manifest["publication"] == "NOT_AUTHORIZED"
            assert manifest["drawio_sha256"] == _sha(artifacts["generic.drawio"])
            page = _document(artifacts["generic.drawio"].decode()).find("diagram")
            assert page is not None
            assert page.get("clawfedoraNativeCandidate") is None
            assert page.get("clawfedoraAudience") == "private"
