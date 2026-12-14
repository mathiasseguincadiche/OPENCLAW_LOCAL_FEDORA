from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from clawfedora.lifecycle_contracts import validate_lifecycle_contracts

ROOT = Path(__file__).resolve().parents[1]


def _sandbox(tmp_path: Path) -> Path:
    (tmp_path / "config/core").mkdir(parents=True)
    for relative in (
        "config/lifecycle_policy.yaml",
    ):
        target = tmp_path / relative
        shutil.copy(ROOT / relative, target)
    return tmp_path


def test_lifecycle_contract_passes() -> None:
    failures, warnings = validate_lifecycle_contracts(ROOT)
    assert failures == ()
    assert warnings == ()


def test_lifecycle_rejects_dangerous_uninstall(tmp_path: Path) -> None:
    root = _sandbox(tmp_path)
    path = root / "config/lifecycle_policy.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    payload["uninstall"]["preserve_projects"] = False
    payload["uninstall"]["purge_data_requires_explicit_flag"] = False
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    failures, _ = validate_lifecycle_contracts(root)
    joined = "\n".join(failures)
    assert "preserve_projects" in joined
    assert "purge explicite" in joined


def test_lifecycle_rejects_implicit_models_and_non_loopback_gateway(tmp_path: Path) -> None:
    root = _sandbox(tmp_path)
    path = root / "config/lifecycle_policy.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    payload["installation"]["implicit_model_downloads"] = True
    payload["service"]["bind"] = "0.0.0.0"
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    failures, _ = validate_lifecycle_contracts(root)
    joined = "\n".join(failures)
    assert "téléchargements implicites" in joined
    assert "Gateway loopback" in joined


def test_lifecycle_rejects_unsafe_restore(tmp_path: Path) -> None:
    root = _sandbox(tmp_path)
    path = root / "config/lifecycle_policy.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    payload["backup"]["restore_overwrite_allowed"] = True
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    failures, _ = validate_lifecycle_contracts(root)
    joined = "\n".join(failures)
    assert "écrasement interdite" in joined


def test_lifecycle_rejects_fedora_44_as_installation_target(tmp_path: Path) -> None:
    root = _sandbox(tmp_path)
    config = root / "config/lifecycle_policy.yaml"
    payload = yaml.safe_load(config.read_text(encoding="utf-8"))
    payload["installation"]["fedora_release"] = 44
    config.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    failures, _ = validate_lifecycle_contracts(root)
    assert any("Fedora 45 requis" in failure for failure in failures)


@pytest.mark.parametrize(
    ("section", "key", "value", "expected"),
    [
        ("installation", "fedora_release", 45.9, "Fedora 45 requis"),
        ("installation", "fedora_release", "45", "Fedora 45 requis"),
        ("installation", "fedora_release", None, "Fedora 45 requis"),
        ("installation", "fedora_release", {}, "Fedora 45 requis"),
        ("service", "restart_prevent_exit_status", 78.9, "RestartPreventExitStatus=78"),
        ("service", "restart_prevent_exit_status", "78", "RestartPreventExitStatus=78"),
        ("service", "restart_prevent_exit_status", True, "RestartPreventExitStatus=78"),
        ("service", "restart_prevent_exit_status", [], "RestartPreventExitStatus=78"),
    ],
)
def test_lifecycle_rejects_malformed_numeric_fields_without_exception(
    tmp_path: Path, section: str, key: str, value: object, expected: str,
) -> None:
    root = _sandbox(tmp_path)
    path = root / "config/lifecycle_policy.yaml"
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    payload[section][key] = value
    path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    failures, warnings = validate_lifecycle_contracts(root)
    assert any(expected in failure for failure in failures)
    assert warnings == ()
