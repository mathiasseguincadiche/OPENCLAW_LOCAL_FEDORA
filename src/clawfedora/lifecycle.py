from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from clawfedora import ollama_api
from clawfedora.agent_environment import AGENT_CWD
from clawfedora.agents import load_agent_specs
from clawfedora.contracts import validate_repository
from clawfedora.core_config import daily_limits, openclaw_environment, openclaw_path, root_contract
from clawfedora.hardware_gate import collect_hardware_gate
from clawfedora.version_lock import extract_openclaw_version

MANAGED_MARKER = ".openclaw-fedora-managed"
RUNTIME_MARKER = ".openclaw-fedora-runtime"


@dataclass(frozen=True)
class HealthCheck:
    id: str
    status: str
    detail: str


@dataclass(frozen=True)
class HealthReport:
    checks: tuple[HealthCheck, ...]

    @property
    def ok(self) -> bool:
        return all(check.status == "PASS" for check in self.checks)

    def payload(self) -> dict[str, Any]:
        return {
            "verdict": "PASS" if self.ok else "FAIL",
            "checks": [check.__dict__ for check in self.checks],
        }


def model_plan(repo_root: Path) -> list[dict[str, Any]]:
    catalog = root_contract(repo_root, "model_catalog.yaml")
    models = catalog.get("models", {})
    if not isinstance(models, dict):
        raise ValueError("model_catalog.yaml: models invalide")
    result: list[dict[str, Any]] = []
    for alias, raw in models.items():
        if not isinstance(raw, dict) or raw.get("required") is not True:
            continue
        result.append(
            {
                "alias": str(alias),
                "runtime_id": str(raw.get("runtime_id", "")),
                "approximate_weight_gib": float(raw.get("approximate_weight_gib", 0.0)),
            }
        )
    if (
        len(result) != 3
        or {item["alias"] for item in result} != {"qwen-max", "ornith-code", "gemma-expert"}
        or any(not item["runtime_id"] for item in result)
    ):
        raise ValueError("lifecycle: flotte nominale invalide")
    return result


def _command_json(command: list[str], runtime_root: Path | None = None) -> tuple[bool, str]:
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
            env=openclaw_environment(runtime_root) if runtime_root is not None else None,
            cwd=AGENT_CWD if runtime_root is not None else None,
        )
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    detail = completed.stdout.strip() or completed.stderr.strip()
    return completed.returncode == 0, detail[:100_000]


def _runtime_is_managed(runtime_root: Path) -> bool:
    runtime = runtime_root.resolve()
    return runtime != Path("/") and (runtime / RUNTIME_MARKER).is_file()


def _require_managed_runtime(runtime_root: Path) -> Path:
    runtime = runtime_root.resolve()
    if runtime == Path("/"):
        raise ValueError("lifecycle: runtime root / interdit")
    marker = runtime / RUNTIME_MARKER
    if not marker.is_file():
        raise ValueError(f"lifecycle: marqueur runtime géré absent: {marker}")
    return runtime


def collect_health(
    repo_root: Path, runtime_root: Path, *, probe: bool = False,
    ollama_request: Callable[..., dict[str, Any]] | None = None,
) -> HealthReport:
    request = ollama_request or ollama_api.request_json
    checks: list[HealthCheck] = []
    contracts = validate_repository(repo_root)
    checks.append(
        HealthCheck(
            "repository-contracts",
            "PASS" if contracts.ok else "FAIL",
            "ok" if contracts.ok else "; ".join(contracts.failures[:3]),
        )
    )
    runtime_ok = runtime_root.is_dir() and _runtime_is_managed(runtime_root)
    checks.append(
        HealthCheck(
            "runtime-root",
            "PASS" if runtime_ok else "FAIL",
            str(runtime_root),
        )
    )
    openclaw = shutil.which("openclaw", path=openclaw_path())
    checks.append(
        HealthCheck(
            "openclaw-cli",
            "PASS" if openclaw else "FAIL",
            openclaw or "absent",
        )
    )
    ollama = shutil.which("ollama")
    checks.append(HealthCheck("ollama", "PASS" if ollama else "FAIL", ollama or "absent"))
    if openclaw:
        ok, detail = _command_json([openclaw, "gateway", "status", "--json"], runtime_root)
        try:
            status = json.loads(detail)
            rpc = status.get("rpc", {})
            ok = ok and isinstance(rpc, dict) and rpc.get("ok") is True
        except (ValueError, AttributeError):
            ok = False
        checks.append(
            HealthCheck(
                "openclaw-gateway",
                "PASS" if ok else "FAIL",
                detail or "no output",
            )
        )
    else:
        checks.append(HealthCheck("openclaw-gateway", "FAIL", "openclaw absent"))
    workspaces = runtime_root / "workspaces"
    expected = load_agent_specs(repo_root)
    missing = [
        spec.agent_id
        for spec in expected
        if not (workspaces / spec.agent_id / MANAGED_MARKER).is_file()
    ]
    checks.append(
        HealthCheck(
            "agent-workspaces",
            "PASS" if not missing else "FAIL",
            f"{len(expected)} managed" if not missing else f"missing={missing}",
        )
    )
    versions: dict[str, Any] = {}
    try:
        versions = root_contract(repo_root, "runtime_versions.yaml")
        ok, output = _command_json([openclaw or "openclaw", "--version"], runtime_root)
        detected = extract_openclaw_version(output)
        match = ok and detected == str(versions["openclaw"]["version"])
        checks.append(HealthCheck("openclaw-version", "PASS" if match else "FAIL", detected))
    except (OSError, ValueError):
        checks.append(HealthCheck("openclaw-version", "FAIL", "version non confirmée"))
    endpoint = "http://127.0.0.1:11434"
    try:
        version = request(endpoint + "/api/version")
        expected_version = str(versions["ollama"]["version"])
        version_ok = version.get("version") == expected_version
        checks.append(
            HealthCheck(
                "ollama-version", "PASS" if version_ok else "FAIL", str(version.get("version"))
            )
        )
        tags = request(endpoint + "/api/tags")
        identities = ollama_api.model_inventory(tags, model_plan(repo_root))
        from clawfedora.model_identity import verify_model_lock

        verify_model_lock(runtime_root, identities)
        checks.append(
            HealthCheck("model-inventory", "PASS", "digests et Q4_K_M conformes au verrou local")
        )
        if probe:
            for required_model in model_plan(repo_root):
                model = str(required_model["runtime_id"])
                answer = request(
                    endpoint + "/api/generate",
                    payload={
                        "model": model,
                        "prompt": "Réponds OK",
                        "stream": False,
                        "think": False,
                        "options": {
                            "num_ctx": int(daily_limits(repo_root)["context_tokens"]),
                            "num_predict": 8,
                        },
                        "keep_alive": "3m",
                    },
                    timeout=120,
                )
                runners = request(endpoint + "/api/ps").get("models", [])
                resident = next(
                    (
                        item for item in runners
                        if isinstance(item, dict) and item.get("name") == model
                    ),
                    {},
                )
                vram = int(resident.get("size_vram", 0))
                size = int(resident.get("size", 0))
                share = f"{min(vram / size, 1):.0%}" if size > 0 else "indéterminée"
                ok = answer.get("done") is True and bool(answer.get("response")) and vram > 0
                checks.append(
                    HealthCheck(
                        "model-gpu-probe-" + str(required_model["alias"]),
                        "PASS" if ok else "FAIL",
                        f"modèle={model}, VRAM={vram} octets, part GPU={share}",
                    )
                )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        checks.append(HealthCheck("model-inventory", "FAIL", str(exc)))
    for command, check_id, expected_value in (
        (["getenforce"], "selinux-enforcing", "Enforcing"),
        (["systemctl", "is-active", "firewalld.service"], "firewalld", "active"),
    ):
        ok, output = _command_json(command)
        checks.append(
            HealthCheck(check_id, "PASS" if ok and output == expected_value else "FAIL", output)
        )
    gpu = collect_hardware_gate(repo_root, "gpu")
    checks.append(
        HealthCheck(
            "b580-vulkan",
            "PASS" if gpu.ok else "FAIL",
            "; ".join(item.detail for item in gpu.checks if item.status != "PASS")
            or "xe/Mesa/Vulkan observés",
        )
    )
    # Read the effective systemd environment, not the contents of a desired config file.
    ok, environment = _command_json(
        ["systemctl", "show", "ollama.service", "--property=Environment", "--value"]
    )
    required_env = {
        "OLLAMA_NUM_PARALLEL": "1",
        "OLLAMA_MAX_LOADED_MODELS": "1",
        "OLLAMA_MAX_QUEUE": "4",
        "OLLAMA_VULKAN": "1",
        "OLLAMA_HOST": "127.0.0.1:11434",
        "OLLAMA_NO_CLOUD": "1",
        "OLLAMA_MODELS": str(runtime_root / "models/ollama"),
    }
    limits_ok = ok and all(
        re.search(rf"(?:^|[\s\"]){key}={re.escape(value)}(?:$|[\s\"])", environment)
        for key, value in required_env.items()
    )
    checks.append(
        HealthCheck(
            "effective-inference-limits",
            "PASS" if limits_ok else "FAIL",
            "one model/one inference/queue=4/loopback/cloud disabled"
            if limits_ok
            else "environnement service divergent",
        )
    )
    return HealthReport(tuple(checks))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


# Backups are not encrypted. Old provider credentials, old WebUI tokens/session keys and
# outstanding one-use chat approvals are deliberately excluded; regenerate after restore.
SECRET_BACKUP_SUFFIXES = {".key", ".token", ".tmp"}
BACKUP_ROOTS = ("state", "projects", "proofs", "workspaces", "runtime/generated")
# G05-T4b: OpenClaw's own scratch and rebuilt link index. They hold links to the installed
# package, so any backup made after the Gateway had run was refused. Nothing else is skipped.
BACKUP_SCRATCH = ("state/openclaw/tmp", "state/openclaw/plugin-skills")


def _is_backup_secret(relative: Path) -> bool:
    if relative.parts[:2] == ("state", "cloud"):
        return relative.suffix in SECRET_BACKUP_SUFFIXES
    if relative.parts[:2] == ("state", "webui") and len(relative.parts) == 3:
        return relative.name in {"bridge.token", "speech.token", "session.key", "webui.env"}
    return relative.parts[:2] in (("state", "chat-approvals"), ("state", "remote-tokens"))


def _backup_sources(runtime_root: Path) -> list[Path]:
    sources: list[Path] = []
    for name in BACKUP_ROOTS:
        source = runtime_root / name
        # rglob does not inspect its root. Refuse linked roots and
        # intermediate components, including dangling links.
        for part in (source, *source.parents):
            if part == runtime_root:
                break
            if part.is_symlink():
                raise ValueError(f"backup: symlink interdit: {part}")
        if source.exists():
            if not source.is_dir():
                raise ValueError(f"backup: source non répertoire: {source}")
            sources.append(source)
    return sources


def _is_sqlite(path: Path) -> bool:
    if not path.is_file() or path.is_symlink():
        return False
    with path.open("rb") as stream:
        return stream.read(16) == b"SQLite format 3\0"


def _add_backup_file(tar: tarfile.TarFile, path: Path, name: str) -> str | None:
    # SQLite's backup API includes committed WAL rows in a consistent database.
    for suffix in ("-wal", "-shm", "-journal"):
        if path.name.endswith(suffix) and _is_sqlite(path.with_name(path.name[: -len(suffix)])):
            return None
    with tempfile.TemporaryDirectory(prefix="clawfedora-backup-") as directory:
        snapshot = Path(directory) / "file"
        if _is_sqlite(path):
            source = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=30)
            destination = sqlite3.connect(snapshot)
            try:
                source.backup(destination)
            finally:
                destination.close()
                source.close()
            snapshot.chmod(0o600)
        else:
            shutil.copyfile(path, snapshot)
            snapshot.chmod(path.stat().st_mode & 0o777)
        digest = _sha256(snapshot)
        tar.add(snapshot, arcname=name, recursive=False)
        return digest


def create_backup(runtime_root: Path, output_dir: Path | None = None) -> Path:
    runtime = runtime_root.resolve()
    sources = _backup_sources(runtime)
    marker = runtime / RUNTIME_MARKER
    if marker.is_symlink():
        raise ValueError("backup: marqueur runtime lié interdit")
    backup_dir = (output_dir or runtime / "backups").resolve()
    # A backup inside any input tree would read its own growing partial archive.
    if any(
        backup_dir == runtime / name or runtime / name in backup_dir.parents
        for name in BACKUP_ROOTS
    ):
        raise ValueError("backup: destination dans un arbre sauvegardé interdite")
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    archive = backup_dir / f"openclaw-local-fedora-{stamp}.tar.gz"
    manifest: dict[str, str] = {}
    pending = archive.with_suffix(archive.suffix + ".partial")
    pending.touch(mode=0o600, exist_ok=False)
    try:
        with tarfile.open(pending, "w:gz") as tar:
            if marker.is_file():
                manifest[RUNTIME_MARKER] = _sha256(marker)
                tar.add(marker, arcname=RUNTIME_MARKER, recursive=False)
            scratch = [runtime / name for name in BACKUP_SCRATCH]
            for source in sources:
                for path in sorted(source.rglob("*")):
                    if any(root == path or root in path.parents for root in scratch):
                        continue
                    if path.is_symlink():
                        raise ValueError(f"backup: symlink interdit: {path}")
                    if path.is_dir():
                        continue
                    if not path.is_file():
                        raise ValueError(f"backup: source non régulière: {path}")
                    relative = path.relative_to(runtime)
                    if _is_backup_secret(relative):
                        continue
                    digest = _add_backup_file(tar, path, relative.as_posix())
                    if digest is not None:
                        manifest[relative.as_posix()] = digest
            data = json.dumps(
                {
                    "schema_version": "1.0.0",
                    "created_at": datetime.now(UTC).isoformat(),
                    "files": manifest,
                },
                ensure_ascii=False,
                sort_keys=True,
                indent=2,
            ).encode("utf-8")
            info = tarfile.TarInfo("BACKUP_MANIFEST.json")
            info.size = len(data)
            info.mtime = int(datetime.now(UTC).timestamp())
            tar.addfile(info, io.BytesIO(data))
        pending.replace(archive)
    finally:
        pending.unlink(missing_ok=True)
    return archive


def _safe_member(name: str) -> Path:
    value = Path(name)
    if value.is_absolute() or ".." in value.parts:
        raise ValueError(f"restore: chemin archive interdit: {name}")
    return value


def _check_restore_scope(path: Path, *, directory: bool = False) -> None:
    """Only restore the data trees produced by create_backup, never old approvals."""
    if path.as_posix() in {RUNTIME_MARKER, "BACKUP_MANIFEST.json"} and not directory:
        return
    roots = tuple(Path(name) for name in BACKUP_ROOTS)
    if _is_backup_secret(path):
        raise ValueError(f"restore: secret ou approbation exclu: {path}")
    if any(root in path.parents for root in roots):
        return
    if directory and any(path == root or path in root.parents for root in roots):
        return
    raise ValueError(f"restore: chemin hors périmètre de sauvegarde: {path}")


def _manifest_from_archive(tar: tarfile.TarFile) -> dict[str, Any]:
    try:
        member = tar.getmember("BACKUP_MANIFEST.json")
    except KeyError as exc:
        raise ValueError("restore: manifest absent") from exc
    if not member.isfile():
        raise ValueError("restore: manifest invalide")
    stream = tar.extractfile(member)
    if stream is None:
        raise ValueError("restore: manifest illisible")
    value = json.loads(stream.read().decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("restore: manifest invalide")
    return value


def _extract_verified_backup(archive: Path, target: Path) -> None:
    with tarfile.open(archive.resolve(), "r:gz") as tar:
        members = tar.getmembers()
        names: set[str] = set()
        for member in members:
            name = _safe_member(member.name)
            if name.as_posix() != member.name or member.name in names:
                raise ValueError(f"restore: chemin non canonique ou dupliqué: {member.name}")
            names.add(member.name)
            if not (member.isfile() or member.isdir()):
                raise ValueError(f"restore: type archive interdit: {member.name}")
            _check_restore_scope(name, directory=member.isdir())
        manifest = _manifest_from_archive(tar)
        files = manifest.get("files", {})
        if manifest.get("schema_version") != "1.0.0" or not isinstance(files, dict):
            raise ValueError("restore: manifest invalide")
        for name, digest in files.items():
            if (
                not isinstance(name, str)
                or _safe_member(name).as_posix() != name
                or name == "BACKUP_MANIFEST.json"
                or not isinstance(digest, str)
                or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            ):
                raise ValueError("restore: entrée manifest invalide")
        expected_files = set(files) | {"BACKUP_MANIFEST.json"}
        archive_files = {member.name for member in members if member.isfile()}
        if archive_files != expected_files:
            extras = sorted(archive_files - expected_files)
            missing = sorted(expected_files - archive_files)
            raise ValueError(
                f"restore: contenu archive non déclaré extras={extras} missing={missing}"
            )
        tar.extractall(target, members=members, filter="data")
    # Backup stores regular files, not their parent directory permissions.
    # Restore all directories as private so chats, receipts and GPU reports
    # remain usable without exposing the restored data.
    for directory in target.rglob("*"):
        if directory.is_dir():
            directory.chmod(0o700)
        elif directory.is_file():
            directory.chmod(0o600 | (directory.stat().st_mode & 0o100))
    for relative, expected in files.items():
        path = target / _safe_member(str(relative))
        if not path.is_file() or _sha256(path) != str(expected):
            raise ValueError(f"restore: intégrité invalide: {relative}")


def restore_backup(archive: Path, destination: Path) -> Path:
    if archive.is_symlink() or not archive.is_file():
        raise ValueError("restore: archive absente ou liée")
    absolute = destination.absolute()
    if any(part.is_symlink() for part in (absolute, *absolute.parents)):
        raise ValueError("restore: destination liée ou parent lié")
    target = destination.resolve()
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise ValueError("restore: destination doit être vide")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Stage on the same filesystem; no partially verified tree becomes a restore.
    with tempfile.TemporaryDirectory(prefix=".clawfedora-restore-", dir=target.parent) as tmp:
        staging = Path(tmp) / "verified"
        staging.mkdir(mode=0o700)
        _extract_verified_backup(archive, staging)
        from clawfedora import change_dossier
        change_dossier.after_restore(staging)
        if target.is_symlink() or (
            target.exists() and (not target.is_dir() or any(target.iterdir()))
        ):
            raise ValueError("restore: destination doit être vide et non liée")
        # POSIX rename refuses a nonempty directory even if it appeared after the check.
        staging.rename(target)
    return target


PURGED_DATA = ("projects", "proofs", "state", "models")
# What a purge deliberately keeps, said exactly (A07): not a removal of the whole folder.
PURGE_KEEPS = (
    "sources (dépôt cloné), backups/, runtime/ hors venv, marqueur du runtime ; "
    "Ollama (binaire, service, compte ollama et complément openclaw-daily.conf) "
    "et paquets Fedora restent installés"
)


def _deletion_blockers(path: Path) -> list[str]:
    """Entries of ``path`` the current user could not remove; checked before any removal."""
    blockers: list[str] = []
    if path.is_symlink():
        return [f"{path} (lien)"]
    if not os.access(path.parent, os.W_OK | os.X_OK):
        blockers.append(str(path.parent))

    def unreadable(error: OSError) -> None:
        blockers.append(str(error.filename))

    for directory, subdirectories, _files in os.walk(path, onerror=unreadable):
        # Removing an entry needs write and search rights on the directory holding it,
        # and listing it needs read rights.
        if not os.access(directory, os.R_OK | os.W_OK | os.X_OK):
            blockers.append(directory)
            subdirectories.clear()
    return blockers


def cleanup_managed(
    runtime_root: Path,
    *,
    purge_data: bool = False,
    check_only: bool = False,
    models_by_root: bool = False,
) -> list[Path]:
    """Remove the managed parts, or with ``check_only`` only prove that it is possible.

    ``models_by_root`` (check only) leaves aside models/ollama, owned by the ollama service
    account and removed separately with sudo by 10_uninstall.sh after Ollama is stopped.
    """
    runtime = _require_managed_runtime(runtime_root)
    targets: list[Path] = []
    workspaces = runtime / "workspaces"
    if workspaces.is_dir():
        targets += [
            child for child in sorted(workspaces.iterdir())
            if child.is_dir() and not child.is_symlink() and (child / MANAGED_MARKER).is_file()
        ]
    venv = runtime / "runtime" / "venv"
    if venv.is_dir():
        targets.append(venv)
    if purge_data:
        targets += [runtime / name for name in PURGED_DATA if (runtime / name).is_dir()]
    # Every permission is verified before the first removal: a refusal on the models
    # (owned by the ollama account) no longer arrives after projects were deleted.
    blockers = [item for target in targets for item in _deletion_blockers(target)]
    if check_only and models_by_root:
        models = runtime / "models" / "ollama"
        blockers = [
            item for item in blockers
            if not (Path(item) == models or models in Path(item).parents)
        ]
    if blockers:
        hint = ""
        if any("/models" in item for item in blockers):
            hint = (
                " ; models/ollama appartient au compte ollama : passer par "
                "10_uninstall.sh --apply --purge-data (arrêt d'Ollama puis suppression bornée)"
            )
        raise ValueError(
            f"cleanup: rien n'a été supprimé, droits insuffisants sur {blockers[:5]}{hint}"
        )
    if check_only:
        return targets
    for target in targets:
        shutil.rmtree(target)
    return targets


def migrate_openclaw_state(runtime: Path, source: Path) -> Path:
    """Keep the legacy state intact and copy it into the backed-up managed root."""
    from clawfedora.project_common import assert_no_symlinks

    source = source.expanduser()
    assert_no_symlinks(source, label="état historique")
    if not (source / "openclaw.json").is_file():
        raise ValueError("état historique sans openclaw.json")
    target = runtime / "state/openclaw"
    if target.exists():
        raise ValueError("destination état déjà existante; aucun écrasement")
    if source.resolve() in target.resolve().parents:
        raise ValueError("migration récursive interdite")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name("openclaw-migration")
    if temporary.exists():
        raise ValueError("migration précédente incomplète: vérifier openclaw-migration")
    shutil.copytree(source, temporary)
    for path in temporary.rglob("*"):
        if path.is_file():
            relative = path.relative_to(temporary)
            if _sha256(path) != _sha256(source / relative):
                raise ValueError(f"migration: intégrité invalide: {relative}")
            path.chmod(0o600)
        elif path.is_dir():
            path.chmod(0o700)
    temporary.chmod(0o700)
    temporary.rename(target)
    create_backup(runtime)
    return target
