"""D05b/c: explicit operator-only, rootless offline native export."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from PIL import Image

from clawfedora.drawio import _document
from clawfedora.drawio_catalog_cache import MAX_SELECTION, _object, _read, _unlinked
from clawfedora.drawio_desktop_release import verify_rpm
from clawfedora.drawio_native_candidate import prepare_candidate
from clawfedora.drawio_selection_plan import MAX_APPROVAL
from clawfedora.drawio_vector_validation import MAX_VECTOR, validate_pdf, validate_svg
from clawfedora.storage import REPO_ROOT, load_settings, require_storage

IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
MAX_PNG = 16_000_000
MAX_PIXELS = 24_000_000
TIMEOUT = 90
# Static program, not interpolated with user or agent values. The package metadata
# comparison is supplemented by rpm -V; it is not an independent image attestation.
EXPORT_SCRIPT = """set -eu
pkg=$(/usr/bin/rpm -qp --qf '%{NAME}' /input/desktop.rpm)
test "$pkg" = drawio
/usr/bin/rpm -qp --qf '%{NAME} %{VERSION} %{RELEASE} %{ARCH}\\n' /input/desktop.rpm > /tmp/expected
/usr/bin/rpm -q --qf '%{NAME} %{VERSION} %{RELEASE} %{ARCH}\\n' drawio > /tmp/installed
cmp /tmp/expected /tmp/installed
/usr/bin/rpm -qp --dump /input/desktop.rpm > /tmp/expected-files
/usr/bin/rpm -q --dump drawio > /tmp/installed-files
cmp /tmp/expected-files /tmp/installed-files
/usr/bin/rpm -V drawio
mkdir -m 700 /tmp/home
exec /usr/bin/xvfb-run -a /usr/bin/drawio --disable-update -x -f png \
-p "$1" -o /output/view.png /input/candidate.drawio
"""


EXPORT_SCRIPTS = {
    "png": EXPORT_SCRIPT,
    "svg": EXPORT_SCRIPT.replace("-f png", "-f svg --embed-svg-fonts false --svg-theme light")
    .replace("/output/view.png", "/output/view.svg"),
    "pdf": EXPORT_SCRIPT.replace("-f png", "-f pdf")
    .replace('-p "$1"', '-g "$1..$1"').replace("/output/view.png", "/output/view.pdf"),
}


def _format(value: str) -> str:
    if value not in EXPORT_SCRIPTS:
        raise ValueError("format natif png, svg ou pdf requis")
    return value


def _image(value: Any) -> str:
    if not isinstance(value, str) or not IMAGE_ID.fullmatch(value):
        raise ValueError("ID local immuable sha256 requis")
    return value


def _probe(podman: str, image: str) -> None:
    for args, expected in (
        (["info", "--format", "{{.Host.Security.Rootless}}"], "true"),
        (["image", "inspect", "--format", "{{.Id}}", image], image),
    ):
        result = subprocess.run(
            [podman, "--remote=false", *args], capture_output=True, text=True,
            timeout=20, check=False,
        )
        if result.returncode or result.stdout.strip() != expected:
            raise ValueError("Podman rootless ou image locale immuable non vérifiés")


def _command(
    podman: str, image: str, name: str, source: Path, output: Path, page: int, *, kind: str = "png",
) -> list[str]:
    _image(image)
    script = EXPORT_SCRIPTS[_format(kind)]
    for path in (source, output):
        _unlinked(path)
        if not path.is_absolute() or ":" in str(path) or "," in str(path):
            raise ValueError("chemin de montage non admissible")
    if type(page) is not int or not 1 <= page <= 8:
        raise ValueError("page native invalide")
    return [
        podman, "--remote=false", "run", "--rm", "--name", name,
        "--pull=never", "--network=none",
        "--ipc=private", "--pid=private", "--userns=keep-id",
        "--http-proxy=false", "--image-volume=ignore", "--systemd=false",
        "--user", f"{os.geteuid()}:{os.getegid()}", "--cap-drop=ALL",
        "--security-opt=no-new-privileges", "--read-only", "--log-driver=none",
        "--memory=2g", "--cpus=2", "--pids-limit=256",
        "--ulimit", f"fsize={MAX_PNG}:{MAX_PNG}", "--timeout", str(TIMEOUT),
        "--tmpfs", "/tmp:rw,nosuid,nodev,size=256m",
        "--tmpfs", "/run:rw,nosuid,nodev,size=32m",
        "--env", "HOME=/tmp/home", "--env", "DRAWIO_DISABLE_UPDATE=true",
        "--volume", f"{source}:/input:ro,Z", "--volume", f"{output}:/output:rw,Z",
        "--entrypoint", "/bin/sh", image, "-ec", script, "export", str(page),
    ]


def _png(path: Path) -> tuple[bytes, dict[str, int]]:
    raw = _read(path, MAX_PNG)
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("export PNG absent ou invalide")
    with Image.open(io.BytesIO(raw)) as image:
        width, height = image.size
        if (
            image.format != "PNG" or not 1 <= width <= 8192 or not 1 <= height <= 8192
            or width * height > MAX_PIXELS or getattr(image, "n_frames", 1) != 1
        ):
            raise ValueError("dimensions ou format PNG hors contrat")
        image.verify()
    with Image.open(io.BytesIO(raw)) as image:
        image.load()
    return raw, {"width": width, "height": height}


def export_native(
    runtime: Path, graph: dict[str, Any], requests: Any, core: Path,
    rpm: Path, image: str, page: int, *, kind: str = "png",
) -> dict[str, Any]:
    """Only explicit local operator calls; no agent tool or arbitrary XML/commands."""
    kind = _format(kind)
    if os.geteuid() == 0:
        raise ValueError("opérateur non root requis")
    require_storage(runtime)
    marker = runtime / ".openclaw-fedora-runtime"
    _unlinked(marker)
    if not marker.is_file():
        raise ValueError("runtime géré requis")
    image = _image(image)
    podman = shutil.which("podman")
    if podman is None:
        raise ValueError("Podman rootless requis")
    _probe(podman, image)
    lock = _object(_read(REPO_ROOT / "config/drawio/desktop-release-lock.json", MAX_SELECTION))
    rpm_report = verify_rpm(rpm, lock)
    candidate = prepare_candidate(runtime, graph, requests, core)
    pages = _document(candidate["drawio"]).findall("diagram")
    if (
        type(page) is not int or not 1 <= page <= len(pages)
        or pages[page - 1].get("clawfedoraNativeCandidate") != "1"
    ):
        raise ValueError("sélectionner une page candidate native")
    root = runtime / "runtime/drawio-catalog/native-exports"
    _unlinked(root)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.stat().st_mode & 0o077 or root.stat().st_dev != runtime.stat().st_dev:
        raise ValueError("sortie native privée sur le volume requis")
    with tempfile.TemporaryDirectory(prefix="render-", dir=root) as temporary:
        work = Path(temporary)
        source, output = work / "input", work / "output"
        source.mkdir(mode=0o700)
        output.mkdir(mode=0o700)
        # Copy to a private input directory: the container sees no host source paths.
        copied = source / rpm.name
        shutil.copyfile(rpm, copied)
        verify_rpm(copied, lock)
        copied.rename(source / "desktop.rpm")
        (source / "candidate.drawio").write_text(candidate["drawio"], encoding="utf-8")
        name = f"clawfedora-drawio-{uuid.uuid4().hex}"
        command = _command(podman, image, name, source, output, page, kind=kind)
        started = time.monotonic_ns()
        try:
            result = subprocess.run(
                command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=TIMEOUT + 15, check=False,
            )
            elapsed_ms = (time.monotonic_ns() - started) // 1_000_000
        finally:
            cleanup = subprocess.run(
                [podman, "--remote=false", "rm", "-f", "--ignore", name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=20, check=False,
            )
            if cleanup.returncode:
                raise ValueError("nettoyage du conteneur natif non confirmé")
        if result.returncode:
            raise ValueError("export ou contrôle RPM natif refusé")
        filename = f"view.{kind}"
        if sorted(p.name for p in output.iterdir()) != [filename]:
            raise ValueError("sortie native inattendue")
        if kind == "png":
            raw, png_dimensions = _png(output / filename)
            validation: dict[str, Any] = {"validation": "PNG_DECODED", **png_dimensions}
        else:
            raw = _read(output / filename, MAX_VECTOR)
            validation = validate_svg(raw) if kind == "svg" else validate_pdf(raw)
        dimensions = {key: validation[key] for key in ("width", "height")}
        if prepare_candidate(runtime, graph, requests, core) != candidate:
            raise ValueError("source ou accord modifié pendant le rendu")
        report = {key: value for key, value in candidate.items() if key != "drawio"}
        report.update({
            "state": f"NATIVE_{kind.upper()}_PRODUCED_VISUAL_REVIEW_REQUIRED",
            "native_rendering": f"{kind.upper()}_PRODUCED_NOT_VISUALLY_QUALIFIED",
            "image_id": image, "rpm_sha256": rpm_report["sha256"],
            "rpm_package_check": "MATCHED_METADATA_AND_RPM_VERIFY",
            "image_provenance": "OPERATOR_SELECTED_NOT_ATTESTED",
            "page": page, "format": kind, f"{kind}_sha256": hashlib.sha256(raw).hexdigest(),
            f"{kind}_bytes": len(raw), "dimensions": dimensions, "network": "none",
            "intake": validation, "container_elapsed_ms": elapsed_ms,
            "publication": "NOT_AUTHORIZED",
        })
        destination = root / uuid.uuid4().hex
        destination.mkdir(mode=0o700)
        try:
            for artifact_name, payload in (
                ("candidate.drawio", candidate["drawio"].encode()),
                (filename, raw),
                ("receipt.json", (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode()),
            ):
                target = destination / artifact_name
                target.write_bytes(payload)
                target.chmod(0o400)
        except OSError:
            shutil.rmtree(destination)
            raise
        return {**report, "output": str(destination.relative_to(runtime))}


def export_png(
    runtime: Path, graph: dict[str, Any], requests: Any, core: Path,
    rpm: Path, image: str, page: int,
) -> dict[str, Any]:
    """Preserve the existing PNG contract."""
    return export_native(runtime, graph, requests, core, rpm, image, page)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--graph", type=Path, required=True)
    parser.add_argument("--requests", type=Path, required=True)
    parser.add_argument("--rpm", type=Path, required=True)
    parser.add_argument("--image", required=True, help="ID immuable de l'image revue par l'opérateur")
    parser.add_argument("--page", type=int, required=True)
    parser.add_argument("--format", choices=tuple(EXPORT_SCRIPTS), default="png")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not args.apply:
        print("NATIVE_EXPORT_REFUSE: accord explicite --apply requis")
        return 2
    try:
        runtime = load_settings().runtime_root
        graph = _object(_read(args.graph.absolute(), MAX_APPROVAL))
        requests = _object(_read(args.requests.absolute(), MAX_APPROVAL))["selections"]
        report = export_native(runtime, graph, requests, args.source.absolute(),
                               args.rpm.absolute(), args.image, args.page, kind=args.format)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError,
            Image.DecompressionBombError, SyntaxError) as exc:
        print(f"NATIVE_EXPORT_REFUSE: {type(exc).__name__}")
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
