from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from clawfedora.storage import load_settings, validate_layout


@dataclass(frozen=True)
class ContractReport:
    failures: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.failures


def _load_yaml(path: Path) -> dict[str, Any]:
    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError(f"contrat illisible: {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"contrat invalide: {path}: racine YAML non mapping")
    return payload


def validate_repository(root: Path) -> ContractReport:
    failures: list[str] = []
    warnings: list[str] = []
    version_path = root / "VERSION"
    if not version_path.is_file():
        return ContractReport(("VERSION absent",), ())
    version = version_path.read_text(encoding="utf-8").strip()

    required = {
        "platform": root / "config" / "platform.yaml",
        "hardware": root / "config" / "hardware.yaml",
        "models": root / "config" / "model_catalog.yaml",
    }
    missing = [str(path.relative_to(root)) for path in required.values() if not path.is_file()]
    if missing:
        return ContractReport(tuple(f"fichier requis absent: {item}" for item in missing), ())

    contracts = {name: _load_yaml(path) for name, path in required.items()}
    for name, payload in contracts.items():
        if str(payload.get("platform_version", "")) != version:
            failures.append(f"{name}: platform_version != VERSION ({version})")

    try:
        storage = load_settings(root, use_environment=False)
        validate_layout(storage.runtime_root, storage)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        failures.append(f"storage: {exc}")

    platform = contracts["platform"]
    os_cfg = platform.get("os", {})
    runtime = platform.get("runtime", {})
    security = platform.get("security", {})
    if platform.get("deployment_mode") != "fedora-native":
        failures.append("platform: deployment_mode doit être fedora-native")
    if os_cfg.get("distribution") != "Fedora Linux" or int(os_cfg.get("release", 0)) != 45:
        failures.append("platform: Fedora Linux 45 requis")
    if os_cfg.get("desktop") != "GNOME" or int(os_cfg.get("desktop_major", 0)) != 51:
        failures.append("platform: GNOME 51 requis")
    if os_cfg.get("edition") != "Workstation":
        failures.append("platform: édition Workstation requise")
    if os_cfg.get("display_server") != "wayland":
        failures.append("platform: Wayland requis")
    if runtime.get("storage_contract") != "config/storage.json":
        failures.append("platform: contrat de stockage partagé requis")
    if runtime.get("service_manager") != "systemd-user":
        failures.append("platform: systemd-user requis pour le cycle de vie OpenClaw")
    if security.get("selinux_required") != "enforcing":
        failures.append("platform: SELinux enforcing doit rester requis")
    if security.get("local_model_loopback_only") is not True:
        failures.append("platform: providers locaux doivent rester loopback-only")
    if security.get("cloud_enabled_by_default") is not False:
        failures.append("platform: cloud doit être désactivé par défaut")

    hardware = contracts["hardware"].get("host", {})
    cpu = hardware.get("cpu", {})
    memory = hardware.get("memory", {})
    gpu = hardware.get("gpu", {})
    if cpu.get("model") != "Ryzen 7 7700" or int(cpu.get("cores", 0)) != 8:
        failures.append("hardware: cible CPU Ryzen 7 7700 8C requise")
    if int(memory.get("minimum_supported_gib", 0)) < 48:
        failures.append("hardware: minimum RAM ne doit pas descendre sous 48 Gio")
    if gpu.get("model") != "Arc B580" or int(gpu.get("vram_gib", 0)) != 12:
        failures.append("hardware: Intel Arc B580 12 Gio requise")
    if gpu.get("kernel_driver") != "xe":
        failures.append("hardware: driver kernel xe requis")
    if gpu.get("require_resizable_bar") is not True:
        failures.append("hardware: Resizable BAR doit rester requis")

    models = contracts["models"]
    model_map = models.get("models")
    expected = {"qwen-max", "ornith-code", "gemma-expert"}
    if not isinstance(model_map, dict) or set(model_map) != expected:
        failures.append("models: Qwen, Ornith et Gemma sont les trois modèles locaux requis")
    if not isinstance(model_map, dict):
        model_map = {}
    runtime_ids: set[str] = set()
    digests: set[str] = set()
    for alias, spec in model_map.items():
        if not isinstance(spec, dict):
            failures.append(f"models: déclaration invalide: {alias}")
            continue
        if spec.get("required") is not True:
            failures.append(f"models: modèle requis: {alias}")
        if spec.get("provider") != "ollama":
            failures.append("models: aucun fournisseur distant autorisé")
        runtime_id = spec.get("runtime_id")
        if (
            not isinstance(runtime_id, str)
            or not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9_.-]*:[A-Za-z0-9][A-Za-z0-9_.-]*", runtime_id
            )
            or runtime_id.casefold() in runtime_ids
        ):
            failures.append(f"models: runtime_id absents ou dupliqués: {alias}")
        else:
            runtime_ids.add(runtime_id.casefold())
        digest = spec.get("reference_digest")
        if (
            not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or digest in digests
        ):
            failures.append(f"models: reference_digest invalide ou dupliqué: {alias}")
        else:
            digests.add(digest)
        if spec.get("quantization") != "Q4_K_M":
            failures.append(f"models: quantification nominale Q4_K_M requise: {alias}")
        weight = spec.get("approximate_weight_gib")
        if (
            isinstance(weight, bool) or not isinstance(weight, (int, float))
            or not 0 < weight < 12
        ):
            failures.append(f"models: poids nominal invalide: {alias}")
        inputs = spec.get("input")
        capabilities = spec.get("capabilities")
        if inputs != (["text", "image"] if alias == "qwen-max" else ["text"]):
            failures.append(f"models: entrées nominales divergentes: {alias}")
        if (
            not isinstance(capabilities, list)
            or any(not isinstance(item, str) for item in capabilities)
            or len(capabilities) != len(set(capabilities))
        ):
            failures.append(f"models: capacités invalides: {alias}")
            continue
        if "tools" not in capabilities or "orchestration" not in capabilities:
            failures.append(f"models: capacités outils/orchestration requises: {alias}")
        if ("vision" in capabilities) != (alias == "qwen-max"):
            failures.append(f"models: vision réservée à Qwen: {alias}")
        if alias == "ornith-code" and not {"coding", "thinking"} <= set(capabilities):
            failures.append("models: Ornith doit déclarer coding et thinking")
        if ("thinking" in capabilities) != (alias in {"qwen-max", "ornith-code"}):
            failures.append(f"models: capacité thinking divergente: {alias}")
        if alias in {"qwen-max", "gemma-expert"} and "research" not in capabilities:
            failures.append(f"models: capacité research requise: {alias}")
        level = spec.get("thinking_default", "off")
        if level != ("low" if alias == "ornith-code" else "off"):
            failures.append(f"models: profil de réflexion nominal divergent: {alias}")
    fleet_policy = models.get("fleet_policy")
    if not isinstance(fleet_policy, dict):
        fleet_policy = {}
    if fleet_policy.get("exact_required_model_count") != 3:
        failures.append("models: trois modèles locaux requis")
    if (
        fleet_policy.get("local_only") is not True
        or fleet_policy.get("cloud_models_supported") is not False
        or fleet_policy.get("cloud_enabled_by_default") is not False
    ):
        failures.append("models: fonctionnement exclusivement local requis")
    if fleet_policy.get("cloud_model_as_local_fallback") is not False:
        failures.append("models: fallback cloud interdit")
    if fleet_policy.get("identity_digest_required") is not True:
        failures.append("models: identité digest obligatoire")
    if fleet_policy.get("target_gpu_vram_gib") != gpu.get("vram_gib"):
        failures.append("models: cible VRAM divergente du contrat matériel")

    return ContractReport(tuple(failures), tuple(warnings))
