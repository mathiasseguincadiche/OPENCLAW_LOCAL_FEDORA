"""Production provisioning must refuse a changed mutable model tag."""
from pathlib import Path

import pytest

from clawfedora import ops_cli
from clawfedora.core_config import root_contract

ROOT = Path(__file__).resolve().parents[1]


def test_reference_digests_are_required_before_adoption(monkeypatch):
    catalog = root_contract(ROOT, "model_catalog.yaml")["models"]
    tags = {"models": [
        {"name": spec["runtime_id"], "digest": spec["reference_digest"],
         "details": {"quantization_level": "Q4_K_M"}}
        for spec in catalog.values()
    ]}
    monkeypatch.setattr(ops_cli.ollama_api, "request_json", lambda *_: tags)
    ops_cli._verify_reference_models(ROOT)
    tags["models"][-1]["digest"] = "0" * 64
    with pytest.raises(ValueError, match="digest de référence divergent"):
        ops_cli._verify_reference_models(ROOT)


@pytest.mark.parametrize("missing", [False, True])
def test_models_verify_checks_the_required_fleet_without_pulling(monkeypatch, capsys, missing):
    catalog = root_contract(ROOT, "model_catalog.yaml")["models"]
    tags = {"models": [
        {"name": spec["runtime_id"], "digest": spec["reference_digest"],
         "details": {"quantization_level": spec["quantization"]}}
        for spec in catalog.values() if spec["required"]
    ]}
    if missing:
        tags["models"].pop()
    monkeypatch.setattr(ops_cli.ollama_api, "request_json", lambda *_: tags)

    def unexpected_pull(*args, **kwargs):
        pytest.fail("models --verify ne doit lancer aucune commande")

    monkeypatch.setattr(ops_cli.subprocess, "run", unexpected_pull)
    result = ops_cli.main(["--root", str(ROOT), "models", "--verify"])
    assert result == (2 if missing else 0)
    output = capsys.readouterr().out
    assert ("modèle requis absent" if missing else "MODEL_VERIFY_RESULT=PASS") in output


@pytest.mark.parametrize("ambiguity", ["duplicate", "casefold", "contradiction"])
def test_reference_model_verification_rejects_ambiguous_inventory(monkeypatch, ambiguity):
    catalog = root_contract(ROOT, "model_catalog.yaml")["models"]
    tags = {"models": [
        {"name": spec["runtime_id"], "model": spec["runtime_id"],
         "digest": spec["reference_digest"],
         "details": {"quantization_level": spec["quantization"]}}
        for spec in catalog.values()
    ]}
    ops_cli.ollama_api.model_inventory(tags, ops_cli.model_plan(ROOT))
    first = tags["models"][0]
    if ambiguity == "duplicate":
        tags["models"].insert(0, {**first, "digest": "0" * 64})
    elif ambiguity == "casefold":
        name = first["name"].upper()
        tags["models"].append({**first, "name": name, "model": name})
    else:
        first["model"] = "other:latest"
    monkeypatch.setattr(ops_cli.ollama_api, "request_json", lambda *_: tags)
    with pytest.raises(ValueError, match="identité dupliquée|noms de modèle contradictoires"):
        ops_cli._verify_reference_models(ROOT)
