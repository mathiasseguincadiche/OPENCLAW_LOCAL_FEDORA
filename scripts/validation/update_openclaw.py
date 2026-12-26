"""Move the whole repository to another OpenClaw version, in one command.

    python3 scripts/validation/update_openclaw.py --check      # is there a newer version?
    python3 scripts/validation/update_openclaw.py 2026.12.21   # prepare the update

It resolves the new dependency tree (metadata only, no package code runs), keeps the
reviewed security overrides and the reviewed npm archive, rewrites every version and
digest, and withdraws the deployment approval: approving stays a human decision.
Nothing is installed. Review ``git diff``, then let the CI rebuild and test the result.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import runpy
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REGISTRY = "https://registry.npmjs.org/"
VERSION = re.compile(r"20\d{2}\.\d{1,2}\.\d{1,3}")
NAMES = ("openclaw", "@openclaw/parallel-plugin")
closure = runpy.run_path(str(HERE / "qualify_npm_tar8_closure.py"))
NPM = closure["NPM"]
MAX_ARCHIVE = 64_000_000


def dump(data: Any) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def replace_version(text: str, old: str, new: str, expected: int) -> str:
    found = re.findall(rf"(?<![\d.]){re.escape(old)}(?![\d.])", text)
    if len(found) != expected:
        raise ValueError(f"{expected} occurrences attendues de {old}, {len(found)} trouvées")
    return re.sub(rf"(?<![\d.]){re.escape(old)}(?![\d.])", new, text)


def candidate_lock(resolved: dict[str, Any], current: dict[str, Any],
                   dependencies: dict[str, str]) -> dict[str, Any]:
    """The new application tree with the reviewed npm archive of the current candidate."""
    inside = {key: value for key, value in current["packages"].items()
              if key == NPM or key.startswith(NPM + "/")}
    packages = {**closure["outside_bundle"](resolved["packages"]), **inside}
    root = {**current["packages"][""], "dependencies": dependencies}
    # npm sorts with localeCompare; only node knows that order.
    order = json.loads(subprocess.run(
        ["node", "-e", "const k=JSON.parse(require('fs').readFileSync(0));"
         "console.log(JSON.stringify(k.sort((a,b)=>a.localeCompare(b,'en'))))"],
        input=json.dumps(list(packages)), capture_output=True, text=True, check=True).stdout)
    return {**current, "packages": {"": root, **{key: packages[key] for key in order}}}


def resolve(manifest: dict[str, Any], lock: dict[str, Any]) -> dict[str, Any]:
    """Ask npm for the new tree: metadata only, scripts disabled, public registry."""
    with tempfile.TemporaryDirectory(prefix="clawfedora-openclaw-update-") as directory:
        work = Path(directory)
        (work / "package.json").write_text(dump(manifest))
        (work / "package-lock.json").write_text(dump(lock))
        (work / "home").mkdir()
        env = {key: value for key, value in os.environ.items()
               if key in {"PATH", "HTTPS_PROXY", "NODE_EXTRA_CA_CERTS"}}
        subprocess.run(
            ["npm", "install", "--package-lock-only", "--ignore-scripts", "--no-audit",
             "--no-fund", f"--registry={REGISTRY}"],
            cwd=work, env={**env, "HOME": str(work / "home")}, check=True, timeout=600,
            stdout=subprocess.DEVNULL)
        return json.loads((work / "package-lock.json").read_text())


def fetch(url: str) -> bytes:
    if not url.startswith(REGISTRY):
        raise ValueError("adresse hors du registre npm")
    with urllib.request.urlopen(url, timeout=60) as response:
        data = response.read(MAX_ARCHIVE + 1)
    if len(data) > MAX_ARCHIVE:
        raise ValueError("archive trop volumineuse")
    return data


def plugin_manifest(entry: dict[str, Any]) -> dict[str, Any]:
    """The capabilities declared by the new Parallel plugin, from the locked bytes."""
    data = fetch(entry["resolved"])
    if "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode() != entry["integrity"]:
        raise ValueError("archive du plugin Parallel différente du verrou")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        stream = archive.extractfile("package/openclaw.plugin.json")
        if stream is None:
            raise ValueError("manifeste du plugin Parallel absent")
        return json.loads(stream.read(1_000_000))


def update(root: Path, new: str) -> dict[str, Any]:
    config = root / "config"
    base, candidate = config / "npm-runtime", config / "npm-tar8-candidate"
    old = closure["PINS"]["openclaw"]
    manifest = json.loads((base / "package.json").read_text())
    lock = json.loads((base / "package-lock.json").read_text())
    manifest["dependencies"] = {name: new for name in manifest["dependencies"]}
    resolved = resolve(manifest, lock)
    packages = resolved["packages"]
    for name in NAMES:
        if packages["node_modules/" + name]["version"] != new:
            raise ValueError(f"{name} {new} non résolu")
    plugin = plugin_manifest(packages["node_modules/@openclaw/parallel-plugin"])
    reviewed = json.loads((candidate / "parallel-manifest.json").read_text())

    own = json.loads((candidate / "package.json").read_text())
    own["dependencies"].update({name: new for name in NAMES})
    built = candidate_lock(
        resolved, json.loads((candidate / "package-lock.json").read_text()),
        own["dependencies"])
    digest = base64.b64decode(
        packages["node_modules/openclaw"]["integrity"].removeprefix("sha512-")).hex()

    texts = {
        config / "runtime_versions.yaml": 2, config / "core/openclaw_policy.yaml": 2,
    }
    output = {path: replace_version(path.read_text(), old, new, count)
              for path, count in texts.items()}
    integrity = json.loads((config / "install_artifact_integrity.json").read_text())
    integrity["openclaw"] = {
        "version": new, "url": f"{REGISTRY}openclaw/-/openclaw-{new}.tgz", "sha512": digest}
    output[config / "install_artifact_integrity.json"] = dump(integrity)
    output[base / "package.json"] = dump(manifest)
    output[base / "package-lock.json"] = dump(resolved)
    output[candidate / "package.json"] = dump(own)
    output[candidate / "package-lock.json"] = dump(built)
    output[candidate / "parallel-manifest.json"] = dump(plugin)
    policy = json.loads((candidate / "policy.json").read_text())
    policy["deployment_approved"] = False
    policy["candidate"].update(
        openclaw=new, parallel=new,
        manifest_sha256=hashlib.sha256(
            output[candidate / "package.json"].encode()).hexdigest(),
        lock_sha256=hashlib.sha256(
            output[candidate / "package-lock.json"].encode()).hexdigest())
    output[candidate / "policy.json"] = dump(policy)
    # Everything is computed: write only now, so a failure leaves the repository as it was.
    for path, text in output.items():
        path.write_text(text)
    before, after = lock["packages"], packages
    return {
        "from": old, "to": new,
        "added": sorted(after.keys() - before.keys()),
        "removed": sorted(before.keys() - after.keys()),
        "changed": sum(before[key].get("version") != after[key].get("version")
                       for key in before.keys() & after.keys() if key),
        "parallel_capabilities_changed": plugin != reviewed,
        "deployment_approved": False,
    }


def latest() -> str:
    data = json.loads(fetch(REGISTRY + "openclaw/latest"))
    if not VERSION.fullmatch(str(data.get("version"))):
        raise ValueError("version publiée inattendue")
    return data["version"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true", help="comparer à la version publiée")
    group.add_argument("version", nargs="?", help="version exacte, par exemple 2026.12.21")
    args = parser.parse_args()
    current = closure["PINS"]["openclaw"]
    if args.check:
        published = latest()
        state = "UP_TO_DATE" if published == current else "UPDATE_AVAILABLE"
        print(f"OPENCLAW_VERSION={state} current={current} published={published}")
        return 0
    if not VERSION.fullmatch(args.version):
        print("Version stable exacte attendue, par exemple 2026.12.21", file=sys.stderr)
        return 2
    if args.version == current:
        print(f"OPENCLAW_UPDATE=NOTHING_TO_DO version={current}")
        return 0
    print(json.dumps(update(ROOT, args.version), indent=1, ensure_ascii=False))
    print("OPENCLAW_UPDATE=PREPARED deployment_approved=false : relire git diff, puis CI")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
