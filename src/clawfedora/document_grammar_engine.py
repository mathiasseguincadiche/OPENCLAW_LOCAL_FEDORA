"""F03b: optional operator-only LanguageTool CLI in a local networkless container."""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any
from zipfile import BadZipFile, ZipFile

from clawfedora.document_grammar_review import (
    MAX_MATCHES,
    MAX_RESULT,
    MAX_SOURCE,
    _json,
    _private_read,
    _sha,
    _write,
    prepare,
    review,
)
from clawfedora.drawio_catalog_cache import _read, _unlinked
from clawfedora.editorial_acceptance import _private
from clawfedora.storage import REPO_ROOT
from clawfedora.structured_response import parse_response

VERSION = "6.6"
DIGEST = "53600506b399bb5ffe1e4c8dec794fd378212f14aaf38ccef9b6f89314d11631"
# F03e: exact public corpus observed in #514; no arbitrary prose while review is open.
SYNTHETIC_PLAN_SHA256 = "32560ef00226c4d26d41cfebf63c71b330251af0b922ec98b024faf33b7cd290"
DEPLOYMENT_STATUS = "BLOCKED_PENDING_SUPPLY_CHAIN_REVIEW"
IMAGE = re.compile(r"sha256:[a-f0-9]{64}")
MAX_ARCHIVE = 600_000_000
MAX_EXPANDED = 1_500_000_000
MAX_RAW = 500_000
SCRIPT = """
set -eu
mkdir -p /tmp/home /tmp/tool
cd /tmp/tool
jar xf /input/LanguageTool-6.6.zip
cd LanguageTool-6.6
java -version 2>/output/java-version.txt
for file in /input/p*.txt; do
    name=$(basename "$file")
    java -Xmx1024m -Dfile.encoding=UTF-8 -Duser.home=/tmp/home \
      -jar languagetool-commandline.jar --json -l fr -c UTF-8 "$file" \
      >"/output/$name.json" 2>/dev/null
done
"""


def stage_archive(source: Path, target: Path) -> int:
    """Copy, hash and validate the pinned archive before any execution."""
    _unlinked(source)
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= MAX_ARCHIVE:
            raise ValueError("archive LanguageTool hors budget")
        digest = hashlib.sha256()
        total = 0
        with target.open("xb") as output:
            while chunk := stream.read(1024 * 1024):
                total += len(chunk)
                if total > before.st_size:
                    raise ValueError("archive LanguageTool modifiée")
                digest.update(chunk)
                output.write(chunk)
        after = os.fstat(stream.fileno())
        if (total != before.st_size or digest.hexdigest() != DIGEST
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns):
            raise ValueError("empreinte LanguageTool divergente")
    with ZipFile(target) as archive:
        members = archive.infolist()
        names = {member.filename for member in members}
        if (
            not 1 <= len(members) <= 30_000 or len(names) != len(members)
            or sum(member.file_size for member in members) > MAX_EXPANDED
            or "LanguageTool-6.6/languagetool-commandline.jar" not in names
        ):
            raise ValueError("inventaire ZIP LanguageTool invalide")
        for member in members:
            name = member.filename.rstrip("/")
            if (not name or name.split("/")[0] != "LanguageTool-6.6"
                    or any(part in {"", ".", ".."} for part in name.split("/"))
                    or "\\" in name or ":" in name or stat.S_ISLNK(member.external_attr >> 16)
                    or member.flag_bits & 1):
                raise ValueError("entrée ZIP LanguageTool interdite")
    return total


def normalize(raw: bytes) -> tuple[list[dict[str, Any]], int]:
    """Project official JSON fields; count omitted replacement alternatives."""
    if not 0 < len(raw) <= MAX_RAW:
        raise ValueError("sortie LanguageTool hors budget")
    value = parse_response(raw.decode(), {"type": "object"})
    matches = value.get("matches")
    if not isinstance(matches, list) or len(matches) > MAX_MATCHES:
        raise ValueError("liste de suggestions LanguageTool invalide")
    rows: list[dict[str, Any]] = []
    omitted = 0
    for match in matches:
        if not isinstance(match, dict) or not isinstance(match.get("rule"), dict):
            raise ValueError("règle LanguageTool invalide")
        replacements = match.get("replacements")
        if not isinstance(replacements, list):
            raise ValueError("propositions LanguageTool invalides")
        values: list[str] = []
        for item in replacements:
            if not isinstance(item, dict) or not isinstance(item.get("value"), str):
                raise ValueError("proposition LanguageTool invalide")
            text = item["value"]
            if len(text) <= 160 and (not text or text.isprintable()) and len(values) < 5:
                values.append(text)
            else:
                omitted += 1
        rows.append({
            "offset": match["offset"], "length": match["length"],
            "rule": match["rule"]["id"], "replacements": values,
        })
    return rows, omitted


def command(
    podman: str, image: str, name: str, source: Path, output: Path,
) -> list[str]:
    if not IMAGE.fullmatch(image):
        raise ValueError("identité OCI locale exacte requise")
    return [
        podman, "--remote=false", "run", "--rm", "--name", name,
        "--pull=never", "--network=none", "--http-proxy=false",
        "--ipc=private", "--pid=private", "--userns=keep-id",
        "--user", f"{os.getuid()}:{os.getgid()}",
        "--cap-drop=ALL", "--security-opt=no-new-privileges", "--read-only",
        "--image-volume=ignore", "--systemd=false", "--log-driver=none",
        "--memory=3g", "--cpus=2", "--pids-limit=128",
        "--ulimit=fsize=600000000:600000000",
        "--tmpfs", "/tmp:rw,nosuid,nodev,size=2g,mode=1777",
        "--env", "HOME=/tmp/home", "--env", "JAVA_TOOL_OPTIONS=",
        "--env", "JDK_JAVA_OPTIONS=", "--env", "_JAVA_OPTIONS=",
        "-v", f"{source}:/input:ro,Z", "-v", f"{output}:/output:rw,Z",
        "--entrypoint", "/bin/sh", image, "-c", SCRIPT,
    ]


def execute(
    folder: Path, archive: Path, image: str, *, approved_plan: str,
    synthetic_probe: bool = False,
) -> dict[str, Any]:
    """Explicit approval of exact selected prose; no implicit install or pull."""
    if os.geteuid() == 0:
        raise ValueError("opérateur non root requis")
    _private(folder, directory=True)
    if any((path / ".git").exists() for path in (folder, *folder.parents)):
        raise ValueError("dossier privé hors Git requis")
    if ":" in str(folder) or "," in str(folder) or not IMAGE.fullmatch(image):
        raise ValueError("montage ou identité OCI invalide")
    content = _private_read(folder / "source.md", MAX_SOURCE).decode()
    settings_raw = _private_read(folder / "settings.json", 10_000)
    settings = parse_response(settings_raw.decode(), {"type": "object"})
    if set(settings) != {"protected_terms"} or not isinstance(settings["protected_terms"], list):
        raise ValueError("glossaire invalide")
    plan = prepare(content, settings["protected_terms"])
    if (
        _private_read(folder / "plan.json", MAX_RESULT) != _json(plan)
        or approved_plan != _sha(_json(plan)) or not plan["segments"]
    ):
        raise ValueError("plan exact non approuvé ou sans prose admissible")
    if not synthetic_probe or approved_plan != SYNTHETIC_PLAN_SHA256:
        raise ValueError(DEPLOYMENT_STATUS)
    if (folder / "result.json").exists() or (folder / "execution.json").exists():
        raise ValueError("résultat existant : nouveau dossier requis")
    podman = shutil.which("podman")
    if podman is None:
        raise ValueError("Podman local requis")
    probe = subprocess.run(
        [podman, "--remote=false", "info", "--format", "{{.Host.Security.Rootless}}"],
        capture_output=True, timeout=15, check=False,
    )
    if probe.returncode or probe.stdout.strip() != b"true":
        raise ValueError("Podman rootless requis")
    with tempfile.TemporaryDirectory(prefix="grammar-", dir=folder) as temporary:
        root = Path(temporary)
        source, output = root / "input", root / "output"
        source.mkdir(mode=0o700)
        output.mkdir(mode=0o700)
        size = stage_archive(archive, source / "LanguageTool-6.6.zip")
        for segment in plan["segments"]:
            (source / f"{segment['id']}.txt").write_bytes(segment["text"].encode())
        name = "clawfedora-grammar-" + uuid.uuid4().hex
        start = time.monotonic()
        try:
            completed = subprocess.run(
                command(podman, image, name, source, output),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=360, check=False,
            )
            if completed.returncode:
                raise ValueError("exécution LanguageTool refusée")
        finally:
            subprocess.run(
                [podman, "--remote=false", "rm", "-f", "--ignore", name],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20, check=False,
            )
        elapsed = round((time.monotonic() - start) * 1000)
        java = _read(output / "java-version.txt", 4000)
        rows: list[dict[str, Any]] = []
        omitted = 0
        for segment in plan["segments"]:
            matches, count = normalize(_read(output / f"{segment['id']}.txt.json", MAX_RAW))
            rows.append({"id": segment["id"], "sha256": segment["sha256"], "matches": matches})
            omitted += count
        result: dict[str, Any] = {
            "schema": 1, "plan_sha256": approved_plan,
            "engine": "LanguageTool-6.6-fr", "segments": rows,
        }
        checked = review(content, plan, result)
        if (
            _private_read(folder / "source.md", MAX_SOURCE) != content.encode()
            or _private_read(folder / "settings.json", 10_000) != settings_raw
            or _private_read(folder / "plan.json", MAX_RESULT) != _json(plan)
        ):
            raise ValueError("source ou plan modifié pendant la relecture")
        receipt: dict[str, Any] = {
            "assessment": "LOCAL_CLI_EXECUTED_NOT_QUALIFIED", "plan_sha256": approved_plan,
            "execution_scope": "FIXED_PUBLIC_SYNTHETIC_CORPUS",
            "deployment_status": DEPLOYMENT_STATUS,
            "archive_sha256": DIGEST, "archive_bytes": size, "image_id": image,
            "java_version_sha256": _sha(java), "network": "none_requested",
            "elapsed_ms": elapsed, "segments": len(rows),
            "suggestion_count": checked["suggestion_count"], "replacements_omitted": omitted,
            "result_sha256": _sha(_json(result)), "automatic_rewrite": False,
            "image_provenance_attested": False, "editorial_score": None,
        }
        _write(folder / "result.json", result)
        _write(folder / "execution.json", receipt)
        return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--approve-plan", required=True)
    parser.parse_args()
    try:
        lock = parse_response(_read(REPO_ROOT / "config/editorial/languagetool-lock.json",
                                    16_000).decode(), {"type": "object"})
        if lock["version"] != VERSION or lock["sha256"] != DIGEST:
            raise ValueError("verrou de distribution divergent")
        if (lock.get("deployment_status") != DEPLOYMENT_STATUS
                or lock.get("synthetic_plan_sha256") != SYNTHETIC_PLAN_SHA256):
            raise ValueError("état de déploiement divergent")
        print(f"GRAMMAR_ENGINE_REFUSE: {DEPLOYMENT_STATUS}")
        return 2
    except (OSError, ValueError, KeyError, TypeError, RecursionError, BadZipFile,
            subprocess.SubprocessError) as exc:
        print(f"GRAMMAR_ENGINE_REFUSE: {type(exc).__name__}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
