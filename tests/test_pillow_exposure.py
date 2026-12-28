"""CVE-2026-137940 lives in ``PIL.ImageMath`` only. The waiver holds while nobody uses it.

A failure here means that the reviewed reason is no longer true: remove the use, or the waiver.
"""
from __future__ import annotations

import importlib.metadata
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = (b"ImageMath", b"_imagingmath")

PROBE = """
import importlib, io, pkgutil, sys
from PIL import Image
import clawfedora

for module in pkgutil.walk_packages(clawfedora.__path__, "clawfedora."):
    if not module.name.endswith("__main__"):
        importlib.import_module(module.name)
Image.init()
stream = io.BytesIO()
Image.new("I", (4, 4), -2147483648).save(stream, "TIFF")
stream.seek(0)
crafted = Image.open(stream)
crafted.load()
assert (crafted.mode, crafted.getpixel((0, 0))) == ("I", -2147483648)
crafted.convert("RGB"), crafted.convert("L"), crafted.resize((2, 2)), crafted.thumbnail((2, 2))
assert not [name for name in sys.modules if name in ("PIL.ImageMath", "PIL._imagingmath")]
print("NOT_LOADED")
"""


def test_no_code_of_the_project_names_the_vulnerable_module() -> None:
    files = [path for folder in ("src", "scripts", "plugins", "tests", "agents")
             for path in (ROOT / folder).rglob("*.py") if path != Path(__file__).resolve()]
    assert len(files) > 200
    assert [path.relative_to(ROOT).as_posix() for path in files
            if any(name in path.read_bytes() for name in NAMES)] == []


def test_no_installed_dependency_names_it_either() -> None:
    seen, found = set(), []
    for package in importlib.metadata.distributions():
        name = package.metadata["Name"].lower()
        if name == "pillow":
            continue
        seen.add(name)
        for file in package.files or []:
            if file.suffix == ".py" and (path := Path(str(package.locate_file(file)))).is_file() \
                    and any(word in path.read_bytes() for word in NAMES):
                found.append(f"{name}: {file}")
    assert {"reportlab", "pypdf", "python-pptx"} <= seen  # the ones that use Pillow
    assert found == []


def test_the_whole_program_and_a_crafted_image_never_load_it() -> None:
    done = subprocess.run([sys.executable, "-c", PROBE], cwd=ROOT, capture_output=True,
                          text=True, timeout=120, check=False)
    assert done.returncode == 0 and done.stdout.strip() == "NOT_LOADED", done.stderr[-800:]
