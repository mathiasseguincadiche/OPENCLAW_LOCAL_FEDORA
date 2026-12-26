"""Install the qualified candidate into the managed versioned layout.

The caller supplies a freshly staged private tree. This module is exercised
in an isolated CI prefix; the production caller must pass the quarantine
gate and stop the managed Gateway before invoking it.
"""
from __future__ import annotations

import argparse
import os
import runpy
import shutil
import socket
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
pointer = runpy.run_path(str(HERE / "npm_tar8_release_pointer.py"))
delivery = runpy.run_path(str(HERE / "prepare_npm_tar8_delivery.py"))
closure = runpy.run_path(str(HERE / "qualify_npm_tar8_closure.py"))
LINKS = {
    Path("bin/openclaw"): "../current/node_modules/.bin/openclaw",
    Path("lib/node_modules"): "../current/node_modules",
}


def layout(prefix: Path, *, create: bool = True) -> None:
    for root in (prefix, prefix / "bin", prefix / "lib", prefix / "releases"):
        if not root.exists() and not root.is_symlink():
            if not create:
                continue
            root.mkdir(mode=0o700)
        pointer["private_dir"](root)
    for rel, target in LINKS.items():
        path = prefix / rel
        if path.is_symlink():
            if os.readlink(path) != target:
                raise ValueError(f"foreign link: {rel}")
        elif path.exists():
            raise ValueError(f"legacy or foreign installation: {rel}; no automatic migration")


def validate(root: Path) -> None:
    """Reconstruct evidence from pinned bytes; never trust a stored PASS receipt."""
    pointer["private_dir"](root)
    with tempfile.TemporaryDirectory(prefix="clawfedora-release-verify-") as directory:
        work = Path(directory)
        delivery["export"](root, work / "inputs")
        delivery["verify"](work / "inputs", work / "reviewed", work / "evidence")
        closure["verify_installed"](root, work / "reviewed", work / "evidence")


def verify_active(prefix: Path) -> None:
    """Check managed links and pinned installed closure without executing it."""
    for directory in (prefix, prefix / "bin", prefix / "lib", prefix / "releases"):
        pointer["private_dir"](directory)
    for rel, target in LINKS.items():
        path = prefix / rel
        if not path.is_symlink() or os.readlink(path) != target:
            raise ValueError(f"unapproved active link: {rel}")
    name = pointer["current"](prefix)
    if name is None:
        raise ValueError("candidate is not active")
    release = pointer["release_path"](prefix, name)
    cli = prefix / "bin/openclaw"
    expected = release / "node_modules/openclaw/openclaw.mjs"
    if cli.resolve() != expected or not os.access(cli, os.X_OK):
        raise ValueError("unapproved active CLI")
    validate(release)
    print("NPM_CANDIDATE_ACTIVE_VERIFICATION=PASS")


def health(root: Path) -> None:
    """Use the verified CLI in a disposable HOME, inside the caller's offline namespace."""
    cli = root / "node_modules/.bin/openclaw"
    expected = root.resolve() / "node_modules/openclaw/openclaw.mjs"
    if not cli.is_symlink() or cli.resolve() != expected:
        raise ValueError("unexpected CLI link")
    if not os.access(cli, os.X_OK):
        raise ValueError("candidate CLI not executable")
    with tempfile.TemporaryDirectory(prefix="clawfedora-release-health-") as directory:
        result = subprocess.run(
            [str(cli), "--version"], env={
                "HOME": directory, "PATH": "/usr/bin:/bin", "CI": "true", "NO_COLOR": "1",
            }, capture_output=True, text=True, timeout=60, check=True,
        )
        if closure["PINS"]["openclaw"] not in result.stdout.split():
            raise ValueError("unexpected candidate CLI version")


def install(staged: Path, prefix: Path) -> str:
    """Keep the original candidate unchanged; copy onto the target filesystem."""
    layout(prefix)
    validate(staged)
    name = "candidate-" + uuid.uuid4().hex
    target = prefix / "releases" / name
    # Copy only the fresh staged closure; preserve npm's relative bin links.
    shutil.copytree(staged, target, symlinks=True)
    target.chmod(0o700)
    created = []
    try:
        # Compatible stable entrypoints are never overwritten if foreign.
        for rel, link in LINKS.items():
            path = prefix / rel
            if not path.is_symlink():
                path.symlink_to(link)
                created.append(path)
        pointer["activate"](prefix, name, validate, health)
    except BaseException:
        for path in created:
            path.unlink()
        if pointer["current"](prefix) != name:
            shutil.rmtree(target)
        raise
    print(f"NPM_CANDIDATE_ACTIVATION=PASS release={name}")
    return name


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--prefix", type=Path, required=True)
    args = parser.parse_args()
    if os.getuid() == 0:
        raise SystemExit("root refused")
    # Network isolation is required for all package code execution.
    if {name for _, name in socket.if_nameindex()} - {"lo"}:
        raise SystemExit("network namespace required")
    # Managed use requires the unchanged production gate. CI imports install directly.
    if args.prefix.absolute() == Path.home() / ".openclaw":
        subprocess.run(
            [sys.executable, "-I", str(HERE / "check_runtime_quarantine.py")],
            check=True,
        )
    else:
        raise SystemExit("managed prefix required")
    install(args.staged.absolute(), args.prefix.absolute())


if __name__ == "__main__":
    main()
