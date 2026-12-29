from __future__ import annotations

import copy
import runpy
from pathlib import Path
from typing import Any

import pytest

probe = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/validation/regenerate_npm_tar8_lock.py")
)


def fixture() -> tuple[dict[str, Any], dict[str, Any]]:
    packages: dict[str, Any] = {
        "": {"name": "npm", "version": "12.2.3", "dependencies": {"tar": "8.1.12"}},
        "workspaces/libnpmdiff": {"dependencies": {"tar": "8.1.12"}},
        "node_modules/tar": {
            "version": "8.1.12",
            "integrity": probe["TAR_INTEGRITY"],
            "resolved": "https://registry.npmjs.org/tar/-/tar-8.1.12.tgz",
        },
    }
    for name, version in probe["FIXED"].items():
        packages.setdefault(f"node_modules/{name}", {"version": version})
    inputs = {}
    for name, (version, _) in probe["CONSUMERS"].items():
        spec = probe["local_spec"](name, version)
        inputs[name] = {"spec": spec, "derived_integrity": f"derived-{name}"}
        packages[""]["dependencies"][name] = spec
        packages[f"node_modules/{name}"] = {
            "version": version,
            "resolved": spec,
            "integrity": f"derived-{name}",
            "dependencies": {"tar": "8.1.12"},
        }
    return {"lockfileVersion": 3, "packages": packages}, inputs


def test_valid_experimental_lock() -> None:
    lock, inputs = fixture()
    probe["validate"](lock, inputs)


@pytest.mark.parametrize("defect", [
    "integrity", "nested", "old-tar", "edge", "registry",
    "promzard", "nested-promzard", "init-package-json",
    "old-minimatch", "nested-minimatch", "nested-glob", "missing-selector-parser",
])
def test_invalid_experimental_lock(defect: str) -> None:
    lock, inputs = fixture()
    packages = lock["packages"]
    if defect == "integrity":
        packages["node_modules/pacote"]["integrity"] = "original-registry"
    elif defect == "nested":
        packages["node_modules/other/node_modules/pacote"] = copy.deepcopy(
            packages["node_modules/pacote"]
        )
    elif defect == "old-tar":
        packages["node_modules/tar"]["version"] = "7.5.22"
    elif defect == "edge":
        packages["node_modules/other"] = {"dependencies": {"tar": "^7.0.0"}}
    elif defect == "old-minimatch":
        packages["node_modules/minimatch"]["version"] = "10.2.6"
    elif defect == "nested-minimatch":
        packages["node_modules/other/node_modules/minimatch"] = {"version": "11.0.11"}
    elif defect == "nested-glob":
        packages["workspaces/x/node_modules/glob"] = {"version": "13.0.7"}
    elif defect == "missing-selector-parser":
        del packages["node_modules/postcss-selector-parser"]
    elif defect == "promzard":
        packages["node_modules/promzard"] = {"version": "4.0.0"}
    elif defect == "nested-promzard":
        packages["node_modules/other/node_modules/promzard"] = {"version": "4.0.0"}
    elif defect == "init-package-json":
        packages[""]["dependencies"]["init-package-json"] = "^9.0.0"
    else:
        packages["node_modules/node-gyp"]["resolved"] = "https://registry.npmjs.org/node-gyp"
    with pytest.raises(ValueError):
        probe["validate"](lock, inputs)


def test_development_only_copies_are_not_bundled_and_do_not_count() -> None:
    lock, inputs = fixture()
    lock["packages"]["node_modules/lint/node_modules/minimatch"] = {"version": "3.1.5", "dev": True}
    probe["validate"](lock, inputs)


def test_archive_reproducibility(tmp_path: Path) -> None:
    tree = tmp_path / "source"
    tree.mkdir()
    (tree / "package.json").write_text("{}\n")
    modes = {"package/package.json": 0o644}
    first, second = tmp_path / "a.tgz", tmp_path / "b.tgz"
    probe["pack"](tree, first, modes)
    probe["pack"](tree, second, modes)
    assert first.read_bytes() == second.read_bytes()
