"""Print the exact OpenClaw version of config/runtime_versions.yaml (shell and CI use)."""
from __future__ import annotations

import runpy
from pathlib import Path

if __name__ == "__main__":
    print(runpy.run_path(str(
        Path(__file__).with_name("qualify_npm_tar8_closure.py")))["PINS"]["openclaw"])
