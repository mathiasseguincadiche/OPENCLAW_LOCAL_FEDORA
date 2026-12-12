"""D07: receipt mutation, graph revalidation and format comparison on synthetic evidence."""
import json
from pathlib import Path

import pytest
from PIL import Image

from clawfedora import drawio_native_review as review
from clawfedora.drawio_catalog_cache import _sha


def test_replay_checks_current_candidate_and_output_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = "a" * 32
    root = tmp_path / "runtime/drawio-catalog/native-exports" / run
    root.mkdir(parents=True, mode=0o700)
    source = "<mxfile/>"
    candidate = {
        "drawio": source, "drawio_sha256": _sha(source.encode()),
        "changes": [{"view_index": 0}], "graph_preserved": True,
        "approval_sha256": "b" * 64, "plan_sha256": "f" * 64,
        "publication": "NOT_AUTHORIZED",
    }
    monkeypatch.setattr(review, "prepare_candidate", lambda *_: candidate)
    config = tmp_path / "config/drawio"
    config.mkdir(parents=True)
    (config / "desktop-release-lock.json").write_text(json.dumps({
        "asset": {"sha256": "c" * 64},
    }))
    monkeypatch.setattr(review, "REPO_ROOT", tmp_path)
    png = root / "view.png"
    Image.new("RGB", (20, 15), "white").save(png)
    source_path = root / "candidate.drawio"
    source_path.write_text(source)
    raw = png.read_bytes()
    receipt = {
        **{key: value for key, value in candidate.items() if key != "drawio"},
        "format": "png", "page": 1, "image_id": "sha256:" + "d" * 64,
        "rpm_sha256": "c" * 64, "network": "none",
        "state": "NATIVE_PNG_PRODUCED_VISUAL_REVIEW_REQUIRED",
        "native_rendering": "PNG_PRODUCED_NOT_VISUALLY_QUALIFIED",
        "rpm_package_check": "MATCHED_METADATA_AND_RPM_VERIFY",
        "image_provenance": "OPERATOR_SELECTED_NOT_ATTESTED",
        "png_sha256": _sha(raw), "png_bytes": len(raw),
        "dimensions": {"width": 20, "height": 15},
        "intake": {"validation": "PNG_DECODED", "width": 20, "height": 15},
    }
    path = root / "receipt.json"
    path.write_text(json.dumps(receipt))
    for file in root.iterdir():
        file.chmod(0o600)
    result = review.inspect_export(tmp_path, run, {}, [], tmp_path)
    assert result["visual_fidelity"] == "NOT_EVALUATED"
    assert result["native_execution_attested"] is False
    assert result["publication"] == "NOT_AUTHORIZED"
    paired = review.compare_exports([result, {**result, "format": "svg"}])
    assert paired["visual_equivalence"] == "NOT_EVALUATED"
    with pytest.raises(ValueError):
        review.compare_exports([result, {**result, "format": "svg", "page": 2}])
    with pytest.raises(ValueError):
        review.compare_exports([result, {**result, "format": "svg", "approval_sha256": "e" * 64}])
    candidate["approval_sha256"] = "e" * 64
    with pytest.raises(ValueError, match="divergent"):
        review.inspect_export(tmp_path, run, {}, [], tmp_path)
    candidate["approval_sha256"] = receipt["approval_sha256"]
    Image.new("RGB", (20, 15), "black").save(png)
    with pytest.raises(ValueError, match="divergent"):
        review.inspect_export(tmp_path, run, {}, [], tmp_path)
    with pytest.raises(ValueError):
        review.inspect_export(tmp_path, "../escape", {}, [], tmp_path)
