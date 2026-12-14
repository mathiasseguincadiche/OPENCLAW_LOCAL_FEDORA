from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from clawfedora.contracts import validate_repository

ROOT = Path(__file__).resolve().parents[1]


def _sandbox(tmp_path: Path) -> Path:
    (tmp_path / "config").mkdir()
    shutil.copy(ROOT / "VERSION", tmp_path / "VERSION")
    for source in (ROOT / "config").glob("*.yaml"):
        shutil.copy(source, tmp_path / "config" / source.name)
    shutil.copy(ROOT / "config/storage.json", tmp_path / "config/storage.json")
    return tmp_path


def test_repository_contracts_pass() -> None:
    report = validate_repository(ROOT)
    assert report.ok, report.failures
    assert not (ROOT / "config/kernel_policy.yaml").exists()


def test_missing_required_contract_is_rejected(tmp_path: Path) -> None:
    root = _sandbox(tmp_path)
    (root / "config" / "platform.yaml").unlink()
    report = validate_repository(root)
    assert not report.ok
    assert any("fichier requis absent" in failure for failure in report.failures)


def test_invalid_yaml_is_fail_closed(tmp_path: Path) -> None:
    root = _sandbox(tmp_path)
    path = root / "config" / "platform.yaml"
    path.write_text("platform: [broken\n", encoding="utf-8")
    with pytest.raises(ValueError, match="contrat illisible"):
        validate_repository(root)


@pytest.mark.parametrize(
    ("key", "value", "error"),
    [
        ("release", 44, "Fedora Linux 45 requis"),
        ("desktop_major", 50, "GNOME 51 requis"),
    ],
)
def test_old_platform_versions_are_rejected(
    tmp_path: Path, key: str, value: int, error: str,
) -> None:
    root = _sandbox(tmp_path)
    config = root / "config/platform.yaml"
    payload = yaml.safe_load(config.read_text(encoding="utf-8"))
    payload["os"][key] = value
    config.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    report = validate_repository(root)
    assert not report.ok
    assert any(error in failure for failure in report.failures)


@pytest.mark.parametrize(
    ("alias", "key", "value", "error"),
    [
        ("qwen-max", "reference_digest", "not-a-digest", "reference_digest invalide"),
        ("qwen-max", "reference_digest", True, "reference_digest invalide"),
        ("qwen-max", "runtime_id", "-bad:tag", "runtime_id absents ou dupliqués"),
        ("ornith-code", "runtime_id", "QWEN3.5:9B-Q4_K_M", "runtime_id absents ou dupliqués"),
        ("ornith-code", "quantization", "Q8_0", "quantification nominale"),
        ("gemma-expert", "approximate_weight_gib", True, "poids nominal invalide"),
        ("gemma-expert", "approximate_weight_gib", float("nan"), "poids nominal invalide"),
        ("gemma-expert", "input", ["text", "image"], "entrées nominales"),
        ("qwen-max", "input", ["text"], "entrées nominales"),
        ("gemma-expert", "capabilities", ["tools", "orchestration", "vision"], "vision réservée"),
        ("ornith-code", "capabilities", ["tools", "orchestration"], "coding et thinking"),
        ("qwen-max", "capabilities", ["tools", "orchestration", "research", "vision"],
         "thinking divergente"),
        ("gemma-expert", "capabilities", ["tools", "tools"], "capacités invalides"),
        ("ornith-code", "thinking_default", "high", "profil de réflexion nominal"),
        ("gemma-expert", "required", False, "modèle requis"),
    ],
)
def test_nominal_model_metadata_drift_is_rejected(
    tmp_path: Path, alias: str, key: str, value: object, error: str,
) -> None:
    root = _sandbox(tmp_path)
    path = root / "config/model_catalog.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["models"][alias][key] = value
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert any(error in failure for failure in validate_repository(root).failures)


@pytest.mark.parametrize("damage", ["extra", "duplicate_digest", "identity", "vram", "cloud"])
def test_nominal_fleet_policy_drift_is_rejected(tmp_path: Path, damage: str) -> None:
    root = _sandbox(tmp_path)
    path = root / "config/model_catalog.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    models = data["models"]
    if damage == "extra":
        models["experimental"] = {**models["qwen-max"], "required": False}
    elif damage == "duplicate_digest":
        models["ornith-code"]["reference_digest"] = models["qwen-max"]["reference_digest"]
    elif damage == "identity":
        data["fleet_policy"]["identity_digest_required"] = False
    elif damage == "vram":
        data["fleet_policy"]["target_gpu_vram_gib"] = 16
    else:
        data["fleet_policy"]["cloud_enabled_by_default"] = True
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert not validate_repository(root).ok
