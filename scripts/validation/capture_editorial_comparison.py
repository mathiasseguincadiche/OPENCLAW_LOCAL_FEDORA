"""Produce real local exports of fixed fictional Atlas sources; no agents or remote writes."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
from html import escape
from pathlib import Path
from typing import Any

from markdown_it import MarkdownIt
from playwright.sync_api import sync_playwright
from pypdf import PdfReader

from clawfedora.document_exports import export_structured
from clawfedora.document_reception import _render_pdf
from clawfedora.drawio_technology_gallery import VARIANTS, prepare, references

ROOT = Path(__file__).resolve().parents[2]
CSP = "default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'"
STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f3f6fa;color:#17283d;font:16px/1.6 sans-serif}
article{max-width:980px;background:white;margin:28px auto;padding:36px 44px;border:1px solid #d5dfe9}
header{background:#10243a;color:white;padding:22px;border-radius:8px;margin-bottom:24px}
header small{color:#c6e8ed;letter-spacing:1px}h1{font-size:30px;line-height:1.2}
h2{font-size:23px;border-bottom:1px solid #d5dfe9;padding-bottom:7px;margin-top:30px}
h3{font-size:19px}p{margin:12px 0}table{border-collapse:collapse;width:100%;margin:16px 0}
th,td{border:1px solid #ccd8e4;padding:9px;text-align:left;overflow-wrap:anywhere}
th{background:#e8f1f5}pre{background:#eef3f8;padding:15px;white-space:pre-wrap;overflow-wrap:anywhere}
aside,blockquote{margin:18px 0;background:#e8f3f7;border-left:4px solid #175a78;padding:15px}
nav{display:flex;flex-wrap:wrap;gap:8px}nav a{background:#edf3f7;padding:8px;color:#175a78}
a{color:#175a78}section{margin-top:24px}img{max-width:100%;height:auto;display:block}
@media(max-width:600px){article{margin:0;padding:16px}header{padding:16px}h1{font-size:25px}}
"""


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _html(label: str, body: str) -> str:
    return (
        '<!doctype html><html lang="fr"><head><meta charset="utf-8">'
        f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{escape(label)}</title><style>{STYLE}</style></head>'
        '<body><article><header><small>ATLAS · SIMULATION FICTIVE</small>'
        f'<h1>{escape(label)}</h1><p>Aperçu local, pas une capture du service distant.'
        f'</p></header>{body}</article></body></html>'
    )


def _markdown(text: str) -> str:
    # The GitHub renderer emits fixed HTML anchor declarations. Strip only those
    # declarations from this visual preview; preserve the real Markdown separately.
    text = re.sub(r'^<a name="doc-[a-z0-9_-]+"></a>\n', "", text, flags=re.M)
    return MarkdownIt("commonmark", {"html": False}).enable("table").render(text)


def _studio_block(block: dict[str, Any]) -> str:
    kind = block["type"]
    text = escape(block.get("text", ""))
    if kind in {"heading_1", "heading_2", "heading_3"}:
        level = int(kind[-1]) + 1
        return f"<h{level}>{text}</h{level}>"
    if kind in {"numbered_list_item", "bulleted_list_item"}:
        # Studio entries are individual native list blocks; use simple local list markers.
        return f"<p>• {text}</p>"
    if kind == "paragraph":
        return f"<p>{text}</p>"
    if kind == "callout":
        return f"<aside>{text}</aside>"
    if kind == "code":
        return f"<pre>{text}</pre>"
    if kind == "table":
        rows = []
        for i, row in enumerate(block["rows"]):
            tag = "th" if i == 0 else "td"
            rows.append("<tr>" + "".join(f"<{tag}>{escape(v)}</{tag}>" for v in row) + "</tr>")
        return "<table>" + "".join(rows) + "</table>"
    raise ValueError(f"type de bloc de démonstration non prévu : {kind}")


def _studio_preview(payload: bytes) -> dict[str, str]:
    studio = json.loads(payload)
    pages = [studio["home"], *studio["pages"]]
    nav = "<nav>" + "".join(
        f'<a href="notion-page-{i}.html">{escape(page["title"])}</a>' for i, page in enumerate(pages)
    ) + "</nav>"
    result = {}
    for i, page in enumerate(pages):
        body = f'<section id="page-{i}">' + "".join(
            _studio_block(block) for block in page["blocks"]
        ) + "</section>"
        if i == 0 and "curriculum" in studio:
            page_ids = {entry["title"]: index for index, entry in enumerate(pages)}
            modules = []
            for module in studio["curriculum"]["modules"]:
                target = page_ids[module["page"]]
                activities = "".join(
                    f"<li><strong>{escape(activity['title'])}</strong> — "
                    f"{escape(activity['objective'])}</li>"
                    for activity in module["activities"]
                )
                modules.append(
                    f'<section><h3><a href="notion-page-{target}.html">'
                    f'{escape(module["title"])}</a></h3>'
                    f'<p>{escape(module["objective"])}</p><ul>{activities}</ul></section>'
                )
            body += "<h2>Parcours proposé</h2>" + "".join(modules)
            body += "<p>Aucune progression personnelle évaluée.</p>"
        result[f"notion-page-{i}"] = _html("Notion · " + page["title"], nav + body)
    return result


def generate(repo: Path, output: Path, commit: str) -> dict[str, Any]:
    """Use the atelier's current renderers for both old and revised sources."""
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("commit exact requis")
    output.mkdir(parents=True, exist_ok=False)
    fixtures = repo / "docs/editorial-demo"
    old = {
        "guide": fixtures / "atlas-document-spec.json",
        "deck": fixtures / "atlas-deck.json",
        "workbook": fixtures / "atlas-workbook.json",
    }
    new = {name: fixtures / "after-d08" / f"{name}.json" for name in (*old, "wiki")}
    renders = {"guide": ("md", "pdf", "docx", "odt"), "deck": ("pptx",),
               "workbook": ("xlsx",), "wiki": ("notion",)}
    versions: dict[str, Any] = {}
    for version, sources in (("reference", old), ("revised", new)):
        folder = output / version
        folder.mkdir()
        entries = {}
        for name, path in sources.items():
            raw = path.read_bytes()
            (folder / f"{name}.source.json").write_bytes(raw)
            exports = {}
            for kind in renders[name]:
                data = export_structured(raw.decode(), kind)
                target = folder / f"{name}.{kind if kind != 'notion' else 'notion.json'}"
                target.write_bytes(data)
                exports[target.name] = _digest(data)
                if kind == "md":
                    (folder / "github.html").write_text(
                        _html("GitHub · " + version, _markdown(data.decode())), encoding="utf-8",
                    )
                elif kind == "notion":
                    for key, html in _studio_preview(data).items():
                        (folder / f"{key}.html").write_text(html, encoding="utf-8")
            entries[name] = {"source_sha256": _digest(raw), "exports": exports}
        pdf = folder / "guide.pdf"
        pages = len(PdfReader(pdf, strict=True).pages)
        versions[version] = {"entries": entries, "pdf_pages": pages,
                             "pdf_preview": _render_pdf(folder, pages, pdf=pdf)}
    diagram_dir = output / "diagrams"
    diagram_dir.mkdir()
    for case in references(repo):
        for variant in VARIANTS:
            artifacts = prepare(repo, output, case, variant)
            for filename in ("generic.drawio", "generic.svg", "manifest.json"):
                (diagram_dir / f"{case}-{variant}-{filename}").write_bytes(artifacts[filename])
    return {
        "assessment": "SYNTHETIC_SOURCE_COMPARISON_CURRENT_RENDERERS_ONLY",
        "commit": commit, "versions": versions, "diagram_variants": 27,
        "actual_agent_outputs": False, "native_drawio": "NOT_RUN",
        "native_office": "NOT_RUN", "remote_notion": "NOT_RUN",
        "human_review": "NOT_RUN", "editorial_score": None, "publication_approved": False,
    }


def capture(output: Path, report: dict[str, Any]) -> None:
    """Capture only local generated HTML and SVG, with every network request aborted."""
    with sync_playwright() as engine:
        browser = engine.chromium.launch(headless=True)
        try:
            context = browser.new_context(
                viewport={"width": 1100, "height": 900}, device_scale_factor=1,
                service_workers="block",
            )
            try:
                context.route("**/*", lambda route: route.abort())
                page = context.new_page()
                for path in sorted(output.glob("*/*.html")):
                    page.set_content(path.read_text(encoding="utf-8"))
                    page.screenshot(path=str(path.with_suffix(".png")), full_page=True)
                for path in sorted((output / "diagrams").glob("*.svg")):
                    width = 375 if "-mobile-" in path.name else 1100
                    page.set_viewport_size({"width": width, "height": 900})
                    encoded = base64.b64encode(path.read_bytes()).decode()
                    page.set_content(
                        f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
                        '<style>body{margin:0}img{display:block;width:100%;height:auto}</style>'
                        '<img alt="Schéma générique fictif" '
                        f'src="data:image/svg+xml;base64,{encoded}">'
                    )
                    image = page.locator("img")
                    image.evaluate("(img) => img.decode()")
                    image.screenshot(path=str(path.with_suffix(".png")))
                report["browser_version"] = browser.version
            finally:
                context.close()
        finally:
            browser.close()
    report["browser_capture"] = "LOCAL_HTML_AND_GENERIC_SVG_ONLY"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    report = generate(ROOT, args.output, args.commit)
    capture(args.output, report)
    report["files"] = {
        str(path.relative_to(args.output)): _digest(path.read_bytes())
        for path in sorted(args.output.rglob("*")) if path.is_file()
    }
    (args.output / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    print(f"ATLAS_COMPARISON files={len(report['files'])} diagrams={report['diagram_variants']}")


if __name__ == "__main__":
    main()
