"""Render only synthetic Atlas diagrams in the existing pinned Chromium CI job."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
from pathlib import Path
from typing import Any

from PIL import Image
from playwright.sync_api import sync_playwright

from clawfedora.diagram_acceptance import verify_gallery
from clawfedora.diagram_gallery import render_gallery

ROOT = Path(__file__).resolve().parents[2]
CSP = "default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'"


def capture(repo: Path, output: Path, commit: str) -> dict[str, Any]:
    artifacts = render_gallery(repo)
    report = verify_gallery(artifacts, commit)
    output.mkdir(parents=True, exist_ok=False)
    captures = []
    with sync_playwright() as engine:
        browser = engine.chromium.launch(headless=True)
        try:
            for name, pair in report["pairs"].items():
                target = pair["target_readability"]
                native = pair["readability"]["viewbox_width"]
                width = math.ceil(min(target["width_px"], native))
                theme = "dark" if name.endswith("-dark") else "light"
                widths = [width]
                if name in ("architecture-globale", "architecture-globale-dark"):
                    widths.extend(w for w in (950, 760, 375) if w < width)
                for viewport in widths:
                    context = browser.new_context(
                        viewport={"width": viewport, "height": 900}, device_scale_factor=1,
                        color_scheme=theme, service_workers="block",
                    )
                    try:
                        context.route("**/*", lambda route: route.abort())
                        page = context.new_page()
                        encoded = base64.b64encode(artifacts[f"{name}.svg"].encode()).decode()
                        page.set_content(
                            f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
                            '<style>html,body{margin:0}img{display:block;width:100%;height:auto}'
                            '</style>'
                            '<img alt="Atlas, exemple fictif" '
                            f'src="data:image/svg+xml;base64,{encoded}">'
                        )
                        image = page.locator("img")
                        image.evaluate("(img) => img.decode()")
                        box = image.bounding_box()
                        overflow = page.evaluate("document.documentElement.scrollWidth > innerWidth")
                        if (box is None or abs(box["width"] - viewport) > 1
                                or not 1 <= box["height"] <= 10000 or overflow):
                            raise ValueError(f"G08: rendu navigateur inexploitable : {name}")
                        filename = f"{name}-{viewport}px.png"
                        path = output / filename
                        image.screenshot(path=str(path), animations="disabled")
                        with Image.open(path) as png:
                            if png.format != "PNG" or png.width != viewport or png.height <= 0:
                                raise ValueError("G08: dimensions PNG invalides")
                            dimensions = list(png.size)
                        captures.append({
                            "example": name, "file": filename, "viewport_width": viewport,
                            "image_dimensions": dimensions, "theme": theme,
                            "svg_sha256": pair["svg_sha256"],
                            "png_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                        })
                    finally:
                        context.close()
            report["browser_version"] = browser.version
        finally:
            browser.close()
    report["browser_capture"] = "SYNTHETIC_CHROMIUM_IMAGE_LOAD_AND_LAYOUT_ONLY"
    report["captures"] = captures
    (output / "gallery-manifest.json").write_text(artifacts["manifest.json"], encoding="utf-8")
    (output / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    report = capture(ROOT, args.output, args.commit)
    print(f"G08_SYNTHETIC pairs={report['pair_count']} captures={len(report['captures'])}")


if __name__ == "__main__":
    main()
