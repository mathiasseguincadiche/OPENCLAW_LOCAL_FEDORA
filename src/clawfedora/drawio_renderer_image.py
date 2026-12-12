"""D05c: input-bound, offline operator build of the optional Draw.io image."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from clawfedora.drawio_catalog_cache import MAX_SELECTION, _object, _read, _sha, _unlinked
from clawfedora.drawio_desktop_release import verify_rpm
from clawfedora.drawio_native_export import IMAGE_ID, _image, _probe
from clawfedora.storage import REPO_ROOT, load_settings, require_storage

RPM_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+~-]{0,180}\.rpm")
SHA256 = re.compile(r"[0-9a-f]{64}")
MAX_FILES = 400
MAX_FILE = 300_000_000
MAX_TOTAL = 2_500_000_000
MAX_MANIFEST = 100_000


def _digest(path: Path, size: int) -> str:
    _unlinked(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size != size:
            raise ValueError("RPM non régulier ou taille divergente")
        digest = hashlib.sha256()
        remaining = size
        while remaining:
            chunk = stream.read(min(remaining, 1024 * 1024))
            if not chunk:
                raise ValueError("RPM tronqué")
            remaining -= len(chunk)
            digest.update(chunk)
        after = os.fstat(stream.fileno())
        if stream.read(1) or (before.st_mtime_ns, before.st_ctime_ns, before.st_size) != (
            after.st_mtime_ns, after.st_ctime_ns, after.st_size
        ):
            raise ValueError("RPM modifié pendant lecture")
    return digest.hexdigest()


def verify_payload(payload: Path, desktop: dict[str, Any]) -> dict[str, Any]:
    """Require a complete flat manifest, exact RPM and bounded local closure."""
    _unlinked(payload)
    if not payload.is_dir():
        raise ValueError("dossier RPM local requis")
    raw = _read(payload / "manifest.json", MAX_MANIFEST)
    manifest = _object(raw)
    if set(manifest) != {"schema", "files"} or manifest["schema"] != 1:
        raise ValueError("manifeste RPM invalide")
    records = manifest["files"]
    if not isinstance(records, dict) or not 1 <= len(records) <= MAX_FILES:
        raise ValueError("nombre de RPM hors budget")
    if set(p.name for p in payload.iterdir()) != {"manifest.json", *records}:
        raise ValueError("inventaire RPM divergent")
    total = 0
    for name, row in records.items():
        if (
            not RPM_NAME.fullmatch(name) or not isinstance(row, dict)
            or set(row) != {"bytes", "sha256"} or type(row["bytes"]) is not int
            or not 0 < row["bytes"] <= MAX_FILE or not isinstance(row["sha256"], str)
            or not SHA256.fullmatch(row["sha256"])
        ):
            raise ValueError("entrée RPM hors contrat")
        total += row["bytes"]
        if total > MAX_TOTAL or _digest(payload / name, row["bytes"]) != row["sha256"]:
            raise ValueError("budget ou empreinte RPM divergent")
    rpm_name = desktop["asset"]["name"]
    if rpm_name not in records:
        raise ValueError("RPM Draw.io verrouillé absent")
    verify_rpm(payload / rpm_name, desktop)
    return {"manifest_sha256": _sha(raw), "files": len(records), "bytes": total}


def build_image(
    runtime: Path, base: str, payload: Path, *, apply: bool = False,
) -> dict[str, Any]:
    """No network, no automatic approval, no installation on host."""
    base = _image(base)
    desktop = _object(_read(REPO_ROOT / "config/drawio/desktop-release-lock.json", MAX_SELECTION))
    inventory = verify_payload(payload, desktop)
    recipe = _read(REPO_ROOT / "containers/drawio/Containerfile", 16_000)
    report = {
        **inventory, "base_image_id": base, "recipe_sha256": _sha(recipe),
        "desktop_rpm_sha256": desktop["asset"]["sha256"], "network": "none",
        "status": "PLAN_ONLY", "approved": False,
    }
    if not apply:
        return report
    if os.geteuid() == 0:
        raise ValueError("opérateur non root requis")
    require_storage(runtime)
    marker = runtime / ".openclaw-fedora-runtime"
    _unlinked(marker)
    if not marker.is_file():
        raise ValueError("runtime géré requis")
    podman = shutil.which("podman")
    if podman is None:
        raise ValueError("Podman local rootless requis")
    _probe(podman, base)
    scratch = runtime / "runtime/drawio-catalog/image-build"
    _unlinked(scratch)
    scratch.mkdir(mode=0o700, parents=True, exist_ok=True)
    if scratch.stat().st_mode & 0o077 or scratch.stat().st_dev != runtime.stat().st_dev:
        raise ValueError("dossier de construction privé sur volume requis")
    with tempfile.TemporaryDirectory(prefix="build-", dir=scratch) as temporary:
        work = Path(temporary)
        context = work / "context"
        context.mkdir(mode=0o700)
        staged = context / "payload"
        shutil.copytree(payload, staged, symlinks=True)
        if verify_payload(staged, desktop) != inventory:
            raise ValueError("ressources modifiées pendant copie")
        (context / "Containerfile").write_bytes(recipe)
        iid = work / "image-id"
        result = subprocess.run(
            [podman, "--remote=false", "build", "--pull=never", "--network=none",
             "--http-proxy=false", "--no-cache", "--layers=false",
             "--build-arg", f"DRAWIO_BASE={base}", "--iidfile", str(iid),
             "--file", str(context / "Containerfile"), str(context)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=900, check=False,
        )
        if result.returncode:
            raise ValueError("construction OCI hors ligne refusée")
        identity = _read(iid, 100).decode().strip()
        if SHA256.fullmatch(identity):
            identity = "sha256:" + identity
        if not IMAGE_ID.fullmatch(identity):
            raise ValueError("identité OCI de sortie invalide")
        _probe(podman, identity)
    return {**report, "status": "BUILT_NOT_QUALIFIED", "image_id": identity}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--payload", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        report = build_image(load_settings().runtime_root, args.base, args.payload.absolute(),
                             apply=args.apply)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f"RENDERER_IMAGE_REFUSE: {type(exc).__name__}")
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
