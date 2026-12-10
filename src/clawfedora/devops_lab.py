"""Opt-in, offline and rootless DevOps validation in a disposable container.

The CLI requires a manually chosen immutable, pre-installed validator image.
A separate DevOps-only tool may reuse this runner after operator approval;
it can validate proposed contents only in an isolated, disposable copy.
Nothing from the original project is mounted writable.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import stat
import subprocess
import tempfile
import uuid
from pathlib import Path

IMAGE_RE = re.compile(
    r"^[a-z0-9][a-z0-9.:-]*/[a-z0-9][a-z0-9./_-]*@sha256:[0-9a-f]{64}$"
)
TOOLS = {
    "terraform-fmt",
    "terraform-validate",
    "ansible-lint",
    "actionlint",
    "shellcheck",
    "hadolint",
    "kubeconform",
    "pytest",
    "helm-lint",
    "promtool-rules",
    "k6-inspect",
}
LOAD_DIRS = {"k6", "load", "charge"}
RULE_DIRS = {"rules", "alerts", "alertes"}
IGNORED_DIRS = {
    ".git", ".terraform", ".venv", "venv", "node_modules", "__pycache__",
    ".mypy_cache", ".pytest_cache", "dist", "build",
}
SAFE_SUFFIXES = {
    ".tf", ".yaml", ".yml", ".json", ".sh", ".py", ".md", ".ini", ".j2", ".toml", ".cfg",
    ".js", ".tpl",
}
SENSITIVE_NAMES = {".env", ".env.local", ".npmrc", ".pypirc", "credentials", "id_rsa", "id_ed25519"}
SENSITIVE_SUFFIXES = {".tfvars", ".tfstate", ".key", ".pem", ".p12", ".pfx"}
MAX_FILES = 300
MAX_BYTES = 12 * 1024 * 1024


class LabRefusal(ValueError):
    """Fail-closed refusal before any container starts."""


def image_is_pinned(image: str) -> bool:
    # A complete local image ID is immutable without publishing to a registry.
    return bool(
        re.fullmatch(r"sha256:[0-9a-f]{64}", image)
        or (IMAGE_RE.fullmatch(image) and ".." not in image)
    )


def snapshot_manifest(source: Path) -> tuple[Path, ...]:
    """Find a bounded, non-sensitive snapshot; refuse symlinks anywhere in scope."""
    if not source.is_dir() or source.is_symlink():
        raise LabRefusal("Le projet doit être un vrai répertoire, pas un lien symbolique")
    files: list[Path] = []
    total_bytes = 0
    for current, dirs, names in os.walk(source, followlinks=False):
        root = Path(current)
        for name in list(dirs):
            if name in IGNORED_DIRS:
                dirs.remove(name)
            elif (root / name).is_symlink():
                raise LabRefusal(f"Répertoire lié refusé: {(root / name).relative_to(source)}")
        dirs.sort()
        for name in sorted(names):
            path = root / name
            relative = path.relative_to(source)
            if path.is_symlink():
                raise LabRefusal(f"Fichier lié refusé: {relative}")
            if (
                name in SENSITIVE_NAMES
                or path.suffix in SENSITIVE_SUFFIXES
                or name.endswith(".tfstate.backup")
            ):
                raise LabRefusal(f"Fichier sensible détecté, copie refusée: {relative}")
            # Hidden files other than the tracked GitHub workflows are not needed.
            if any(part.startswith(".") and part != ".github" for part in relative.parts[:-1]):
                continue
            if name.startswith(".") and name != ".terraform.lock.hcl":
                continue
            if path.suffix not in SAFE_SUFFIXES and name not in {"Dockerfile", ".terraform.lock.hcl"}:
                continue
            mode = path.stat(follow_symlinks=False)
            if not stat.S_ISREG(mode.st_mode):
                raise LabRefusal(f"Fichier non régulier refusé: {relative}")
            total_bytes += mode.st_size
            files.append(relative)
            if len(files) > MAX_FILES or total_bytes > MAX_BYTES:
                raise LabRefusal("Instantané trop volumineux : réduire le projet")
    if not files:
        raise LabRefusal("Aucun fichier de configuration ou de code compatible")
    return tuple(files)


def terraform_root(manifest: tuple[Path, ...]) -> str:
    """Select the unique Terraform root; never silently validate an empty directory."""
    roots = {
        path.parent for path in manifest
        if path.name.endswith((".tf", ".tf.json"))
    }
    candidates = [
        root for root in roots
        if all(root == other or root in other.parents for other in roots)
    ]
    if len(candidates) != 1:
        raise LabRefusal("Racine Terraform absente ou ambiguë : isoler un seul module racine")
    return "/workspace/" + candidates[0].as_posix() if candidates[0] != Path(".") else "/workspace"


def helm_chart_root(manifest: tuple[Path, ...]) -> str:
    """Select the unique chart; a sub-chart under charts/ belongs to its parent."""
    charts = {path.parent for path in manifest if path.name == "Chart.yaml"}
    tops = [c for c in charts if not any(o != c and o in c.parents for o in charts)]
    if len(tops) != 1:
        raise LabRefusal("Chart Helm absent ou ambigu : isoler un seul Chart.yaml racine")
    return "/workspace/" + tops[0].as_posix() if tops[0] != Path(".") else "/workspace"


def rule_files(manifest: tuple[Path, ...]) -> list[str]:
    """Prometheus rule files only: never a scrape configuration or another YAML."""
    return [
        "/workspace/" + p.as_posix() for p in manifest
        if p.suffix in {".yaml", ".yml"}
        and (p.name.endswith((".rules.yml", ".rules.yaml"))
             or any(part in RULE_DIRS for part in p.parts[:-1]))
    ]


def load_scripts(manifest: tuple[Path, ...]) -> list[str]:
    return [
        "/workspace/" + p.as_posix() for p in manifest
        if p.suffix == ".js" and any(part in LOAD_DIRS for part in p.parts[:-1])
    ]


def command_for(tool: str, snapshot: Path, manifest: tuple[Path, ...]) -> list[str]:
    """Fixed argv only; no project-supplied shell command or executable script."""
    if tool == "pytest":
        tests = [
            "/workspace/" + p.as_posix() for p in manifest
            if len(p.parts) >= 2 and p.parts[0] == "tests"
            and p.suffix == ".py" and p.name.startswith("test_")
        ]
        if not tests:
            raise LabRefusal("Aucun test Python sous tests/test_*.py")
        return [
            "python3", "-B", "-m", "pytest", "-q", "--disable-warnings",
            "--maxfail=1", "-p", "no:cacheprovider", *tests,
        ]
    if tool == "terraform-fmt":
        if not any(p.suffix == ".tf" for p in manifest):
            raise LabRefusal("Aucun fichier Terraform .tf à formater")
        return ["terraform", "-chdir=/workspace", "fmt", "-check", "-recursive", "-no-color"]
    if tool == "terraform-validate":
        root = terraform_root(manifest)
        # Fixed script, path passed as a positional argument, never interpolated.
        # Providers are installed exclusively from the approved OCI image.
        return [
            "sh", "-eu", "-c",
            'printf "LAB_STAGE=fmt\\n"; terraform -chdir="$1" fmt -check -recursive -no-color; '
            'printf "LAB_STAGE=init\\n"; terraform -chdir="$1" init -backend=false '
            '-input=false -lockfile=readonly -no-color '
            '-plugin-dir=/opt/clawfedora/terraform-providers; '
            'printf "LAB_STAGE=validate\\n"; terraform -chdir="$1" validate -no-color',
            "clawfedora-terraform", root,
        ]
    if tool == "ansible-lint":
        return ["ansible-lint", "--offline", "/workspace"]
    if tool == "actionlint":
        workflows = [
            "/workspace/" + p.as_posix() for p in manifest
            if p.parts[:2] == (".github", "workflows") and p.suffix in {".yml", ".yaml"}
        ]
        if not workflows:
            raise LabRefusal("Aucun workflow GitHub dans le projet")
        # The sealed copy intentionally excludes .git; do not rely on repo discovery.
        return ["actionlint", "-no-color", *workflows]
    if tool == "shellcheck":
        scripts = ["/workspace/" + str(p) for p in manifest if p.suffix == ".sh"]
        if not scripts:
            raise LabRefusal("Aucun script .sh dans le projet")
        return ["shellcheck", "--", *scripts]
    if tool == "kubeconform":
        # Only Kubernetes manifests, never arbitrary YAML such as GitHub Actions.
        manifests = [
            "/workspace/" + p.as_posix() for p in manifest
            if p.suffix in {".yaml", ".yml"}
            and any(part in {"k8s", "kubernetes", "manifests"} for part in p.parts[:-1])
        ]
        if not manifests:
            raise LabRefusal("Aucun manifeste sous k8s/, kubernetes/ ou manifests/")
        # /schemas must be packaged INSIDE the pre-installed immutable validator image.
        # Never use the default Kubeconform remote schema URL.
        return ["kubeconform", "-strict", "-summary", "-schema-location", "/schemas", *manifests]
    if tool == "helm-lint":
        # Lint and render offline: dependencies must already sit under charts/.
        return ["helm", "lint", "--strict", helm_chart_root(manifest)]
    if tool == "promtool-rules":
        rules = rule_files(manifest)
        if not rules:
            raise LabRefusal("Aucune règle Prometheus (*.rules.yml ou sous rules/, alerts/)")
        return ["promtool", "check", "rules", *rules]
    if tool == "k6-inspect":
        scripts = load_scripts(manifest)
        if not scripts:
            raise LabRefusal("Aucun script k6 .js sous k6/, load/ ou charge/")
        # Parses each script and its options (thresholds, scenarios); no load is sent.
        return [
            "sh", "-eu", "-c",
            'for script; do printf "LAB_SCRIPT=%s\\n" "$script"; '
            'k6 inspect --execution-requirements "$script" >/dev/null; done',
            "clawfedora-k6", *scripts,
        ]
    if tool == "hadolint":
        dockerfiles = ["/workspace/" + str(p) for p in manifest if p.name == "Dockerfile"]
        if not dockerfiles:
            raise LabRefusal("Aucun Dockerfile dans le projet")
        return ["hadolint", *dockerfiles]
    raise LabRefusal(f"Outil non autorisé: {tool}")


def isolated_argv(image: str, snapshot: Path, tool_argv: list[str], name: str) -> list[str]:
    return [
        "podman", "run", "--rm", "--name", name, "--pull=never",
        "--network=none", "--http-proxy=false", "--read-only",
        "--userns=keep-id", "--cap-drop=ALL", "--security-opt=no-new-privileges",
        "--pids-limit=128", "--memory=2g", "--cpus=2",
        "--tmpfs=/tmp:rw,nosuid,nodev,size=256m",
        "--env=HOME=/tmp", "--env=TF_DATA_DIR=/tmp/terraform",
        "--volume", f"{snapshot}:/workspace:ro,Z", "--workdir=/workspace",
        image, *tool_argv,
    ]


def run_lab(
    source: Path, tool: str, image: str | None, apply: bool, *, timeout: int = 180
) -> int:
    if not 1 <= timeout <= 180:
        raise LabRefusal("Budget de temps invalide")
    housekeeping = 20 if timeout == 180 else 10
    if tool not in TOOLS:
        raise LabRefusal("Outil inconnu")
    if os.geteuid() == 0 and apply:
        raise LabRefusal("Exécution root interdite")
    source = source.absolute()
    manifest = snapshot_manifest(source)
    command = command_for(tool, source, manifest)
    if not apply:
        print(f"DRY_RUN=PASS tool={tool} files={len(manifest)} network=none readonly=true")
        print("Aucune image ni commande lancée. --apply + --image avec digest sont requis.")
        return 0
    if not image or not image_is_pinned(image):
        raise LabRefusal("Image locale épinglée par digest SHA-256 ou ID complet obligatoire")
    if not shutil.which("podman"):
        raise LabRefusal("Podman introuvable")
    present = subprocess.run(
        ["podman", "image", "exists", image], check=False, capture_output=True, timeout=housekeeping
    )
    if present.returncode:
        raise LabRefusal("Image immuable absente localement : aucun téléchargement automatique")
    with tempfile.TemporaryDirectory(prefix="clawfedora-lab-") as staging:
        work = Path(staging) / "workspace"
        work.mkdir(mode=0o700)
        for relative in manifest:
            src = source / relative
            # Recheck at copy time: do not follow links introduced after the manifest.
            if src.is_symlink() or not src.is_file():
                raise LabRefusal(f"Source modifiée pendant la copie: {relative}")
            dest = work / relative
            dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with src.open("rb") as reader, dest.open("xb") as writer:
                shutil.copyfileobj(reader, writer)
            dest.chmod(0o600)
        name = "clawfedora-lab-" + uuid.uuid4().hex[:16]
        argv = isolated_argv(image, work, command, name)
        print(f"LAB tool={tool} files={len(manifest)} network=none image={image}")
        try:
            result = subprocess.run(
                argv, check=False, timeout=timeout, capture_output=True, text=True
            )
            # Bounded evidence: no uncontrolled container output on the plugin JSON channel.
            output = (result.stdout or "") + (result.stderr or "")
            if output:
                print("LAB_OUTPUT=" + output[-6000:])
            verdict = "PASS" if result.returncode == 0 else "FAIL"
            print(f"LAB_RESULT={verdict} exit={result.returncode}")
            return result.returncode
        except subprocess.TimeoutExpired:
            print(f"LAB_RESULT=FAIL timeout={timeout}s")
            return 124
        finally:
            # A timed-out Podman client may have left a container behind.
            subprocess.run(
                ["podman", "rm", "-f", "--ignore", name],
                check=False, capture_output=True, timeout=housekeeping,
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Laboratoire DevOps isolé, hors des agents IA")
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--tool", required=True, choices=sorted(TOOLS))
    parser.add_argument("--image", help="image OCI déjà installée, référencée par @sha256")
    parser.add_argument("--apply", action="store_true", help="autorise l'exécution offline")
    args = parser.parse_args(argv)
    try:
        return run_lab(args.project, args.tool, args.image, args.apply)
    except (LabRefusal, OSError, subprocess.SubprocessError) as exc:
        print(f"LAB_RESULT=REFUSED reason={exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
