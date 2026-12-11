"""Generic observation and approved navigation within a private offline HTML bundle."""
from __future__ import annotations

import argparse
import json
import re
import time
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from clawfedora import browser_rehearsal as rehearsal
from clawfedora import notion_inventory_diff as nd
from clawfedora.notion_write import _digest
from clawfedora.visual_capture import (
    CaptureError,
    _playwright_api,
    _private_destination,
    _shot,
    _validate_private_directory,
)

ORIGIN = "https://browser-session.invalid"
PATH = re.compile(r"/(?:[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*)?\Z")
SESSION = re.compile(r"browser-session-[a-f0-9]{32}\Z")
MAX_PAGES = 8
MAX_HTML = 128_000
MAX_LINKS = 40
TAGS = frozenset({
    "html", "head", "title", "body", "main", "article", "section", "header", "footer",
    "nav", "div", "span", "p", "h1", "h2", "h3", "h4", "ul", "ol", "li",
    "table", "thead", "tbody", "tr", "th", "td", "strong", "em", "code", "pre",
    "a", "details", "summary", "br", "hr",
})
VOID = {"br", "hr", "input"}
FORM_TAGS = {"label", "input", "select", "option", "fieldset", "legend"}
FIELD_NAME = re.compile(r"[a-zA-Z][a-zA-Z0-9_-]{0,39}\Z")
MAX_CONTROLS = 30
MAX_VALUE = 120
CSP = (
    "default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


class StaticHTML(HTMLParser):
    """Render only a small declarative subset; reject active markup before Chromium."""

    def __init__(self, paths: set[str], *, controls: bool = False) -> None:
        super().__init__(convert_charrefs=True)
        self.paths = paths
        self.tags = TAGS | FORM_TAGS if controls else TAGS
        self.controls = controls
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in self.tags or len(dict(attrs)) != len(attrs):
            raise CaptureError("balise ou attribut HTML hors contrat statique")
        accepted: list[str] = []
        attributes = dict(attrs)
        if tag == "input" and attributes.get("type") not in {"text", "checkbox"}:
            raise CaptureError("type de champ non autorisé")
        if tag in {"input", "select"} and not FIELD_NAME.fullmatch(attributes.get("id") or ""):
            raise CaptureError("identifiant de champ requis")
        for name, value in attrs:
            if tag == "a" and name == "href" and value in self.paths:
                accepted.append(f' href="{escape(str(value), quote=True)}"')
            elif tag == "details" and name == "open" and value in (None, ""):
                accepted.append(" open")
            elif self.controls and tag in {"input", "select"} and name == "id":
                accepted.append(f' id="{escape(str(value), quote=True)}"')
            elif self.controls and tag == "label" and name == "for" and value is not None:
                if not FIELD_NAME.fullmatch(value):
                    raise CaptureError("étiquette de champ invalide")
                accepted.append(f' for="{value}"')
            elif self.controls and tag == "input" and name == "type":
                accepted.append(f' type="{value}"')
            elif self.controls and tag == "option" and name == "value" and value is not None:
                if not FIELD_NAME.fullmatch(value):
                    raise CaptureError("valeur de choix invalide")
                accepted.append(f' value="{value}"')
            elif self.controls and (tag, name) in {
                ("input", "checked"), ("option", "selected"),
                ("input", "disabled"), ("select", "disabled"),
            }:
                if value not in (None, "", name):
                    raise CaptureError("attribut booléen invalide")
                accepted.append(f" {name}")
            elif name == "lang" and value is not None and re.fullmatch(r"[a-zA-Z-]{1,20}", value):
                accepted.append(f' lang="{value}"')
            else:
                raise CaptureError("attribut HTML ou destination hors contrat statique")
        self.parts.append("<" + tag + "".join(accepted) + ">")

    def handle_endtag(self, tag: str) -> None:
        if tag not in self.tags:
            raise CaptureError("balise HTML hors contrat statique")
        if tag not in VOID:
            self.parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        self.parts.append(escape(data))

    def handle_decl(self, decl: str) -> None:
        if decl.casefold() != "doctype html":
            raise CaptureError("déclaration HTML non autorisée")

    def handle_pi(self, data: str) -> None:
        raise CaptureError("instruction HTML non autorisée")

    def unknown_decl(self, data: str) -> None:
        raise CaptureError("déclaration HTML non autorisée")


def _bundle(value: object, *, controls: bool = False) -> dict[str, str]:
    if (
        not isinstance(value, dict) or set(value) != {"schema", "pages"}
        or type(value["schema"]) is not int or value["schema"] != 1
        or not isinstance(value["pages"], dict) or not 1 <= len(value["pages"]) <= MAX_PAGES
    ):
        raise CaptureError("paquet de pages statiques invalide")
    pages = value["pages"]
    if any(not isinstance(path, str) or PATH.fullmatch(path) is None for path in pages):
        raise CaptureError("chemin de page hors périmètre")
    result: dict[str, str] = {}
    for path, html in pages.items():
        if not isinstance(html, str) or len(html.encode()) > MAX_HTML:
            raise CaptureError("page HTML invalide ou trop volumineuse")
        parser = StaticHTML(set(pages), controls=controls)
        parser.feed(html)
        parser.close()
        sanitized = "<!doctype html>" + "".join(parser.parts)
        if len(sanitized.encode()) > MAX_HTML:
            raise CaptureError("page normalisée trop volumineuse")
        result[path] = sanitized
    return result


class Fence:
    def __init__(self, page: Any, pages: dict[str, str]) -> None:
        self.page = page
        self.pages = pages
        self.expected: str | None = None
        self.served: list[str] = []
        self.blocked = 0

    def allow(self, path: str) -> None:
        if self.expected is not None or path not in self.pages:
            raise CaptureError("navigation hors périmètre")
        self.expected = path

    def handle(self, route: Any) -> None:
        request = route.request
        path = self.expected
        if (
            path is None or request.url != ORIGIN + path or request.method != "GET"
            or request.resource_type != "document" or not request.is_navigation_request()
            or request.frame != self.page.main_frame
        ):
            self.blocked += 1
            route.abort()
            return
        self.expected = None
        self.served.append(path)
        route.fulfill(status=200, body=self.pages[path], headers={
            "Content-Type": "text/html; charset=utf-8",
            "Content-Security-Policy": CSP,
            "Referrer-Policy": "no-referrer",
        })


def _state(
    page: Any, context: Any, path: str, pages: dict[str, str], *, controls: bool = False,
) -> dict[str, Any]:
    if page.url != ORIGIN + path or len(context.pages) != 1 or len(page.frames) != 1:
        raise CaptureError("état du navigateur hors session")
    links = page.locator("a[href]")
    if links.count() > MAX_LINKS:
        raise CaptureError("trop de liens dans la page")
    link_rows = []
    for index in range(links.count()):
        link = links.nth(index)
        target = link.get_attribute("href", timeout=rehearsal.TIMEOUT_MS)
        if target not in pages:
            raise CaptureError("destination hors paquet")
        link_rows.append({
            "index": index, "target": target, "visible": bool(link.is_visible()),
            # text_content also describes links inside closed details; visibility stays separate.
            "label": (link.text_content(timeout=rehearsal.TIMEOUT_MS) or "")[:160],
        })
    state: dict[str, Any] = {
        "path": path, "title": page.title()[:160], "links": link_rows,
        "headings": [str(text)[:160] for text in
                     page.locator("h1,h2,h3").all_inner_texts()[:12]],
    }
    if controls:
        state["fields"] = _fields(page)
    return state


def _fields(page: Any) -> list[dict[str, Any]]:
    nodes = page.locator("input,select")
    if nodes.count() > MAX_CONTROLS:
        raise CaptureError("trop de champs dans la page")
    seen: set[str] = set()
    fields: list[dict[str, Any]] = []
    for index in range(nodes.count()):
        node = nodes.nth(index)
        ident = node.get_attribute("id")
        if not isinstance(ident, str) or not FIELD_NAME.fullmatch(ident) or ident in seen:
            raise CaptureError("identifiant de champ absent ou ambigu")
        seen.add(ident)
        kind = node.get_attribute("type") or "select"
        row: dict[str, Any] = {
            "id": ident, "kind": kind, "visible": bool(node.is_visible()),
            "enabled": bool(node.is_enabled()),
        }
        if kind == "checkbox":
            row["checked"] = bool(node.is_checked())
        else:
            row["value"] = node.input_value()
            if kind == "select":
                options = node.locator("option")
                if not 1 <= options.count() <= MAX_CONTROLS:
                    raise CaptureError("nombre de choix hors budget")
                values = [options.nth(i).get_attribute("value") for i in range(options.count())]
                if (any(not isinstance(v, str) or not FIELD_NAME.fullmatch(v) for v in values)
                        or len(set(values)) != len(values)):
                    raise CaptureError("choix absent ou ambigu")
                row["choices"] = values
        fields.append(row)
    return fields


def _require_fresh_plan(plan: dict[str, Any]) -> None:
    issued = plan["issued_at_unix"]
    if type(issued) is not int or not issued <= int(time.time()) < issued + rehearsal.TTL_SECONDS:
        raise CaptureError("action périmée ou date divergente")


def _exercise(
    directory: Path, pages: dict[str, str], start: str,
    *, plan: dict[str, Any] | None = None, controls: bool = False,
) -> dict[str, Any]:
    sync_playwright, playwright_error = _playwright_api()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                context = browser.new_context(
                    offline=True, java_script_enabled=False, service_workers="block",
                    accept_downloads=False, viewport={"width": 1000, "height": 640},
                )
                try:
                    context.route_web_socket("**/*", lambda route: route.close())
                    page = context.new_page()
                    fence = Fence(page, pages)
                    context.route("**/*", fence.handle)
                    fence.allow(start)
                    page.goto(ORIGIN + start, wait_until="load", timeout=rehearsal.TIMEOUT_MS)
                    before = _state(page, context, start, pages, controls=controls)
                    if fence.served != [start]:
                        raise CaptureError("chargement initial divergent")
                    if plan is None:
                        shot = rehearsal._screenshot(page, directory, "observation.png")
                        return {"state": before, "screenshot": shot}
                    if before != plan["before"]:
                        raise CaptureError("DOM initial divergent, action refusée")
                    shot = rehearsal._screenshot(page, directory, "before.png")
                    # Starting Chromium and obtaining the before-image can take
                    # time. Do not dispatch the approved action after expiration.
                    _require_fresh_plan(plan)
                    if "field_action" in plan:
                        _perform_field(page, plan["field_action"])
                        after = _state(page, context, start, pages, controls=True)
                        if after != plan["expected_after"] or fence.served != [start]:
                            raise CaptureError("état final du champ divergent")
                    else:
                        control = plan["control"]
                        target = control["target"]
                        fence.allow(target)
                        page.locator("a[href]").nth(control["index"]).click(
                            timeout=rehearsal.TIMEOUT_MS,
                        )
                        page.wait_for_url(ORIGIN + target, timeout=rehearsal.TIMEOUT_MS)
                        after = _state(page, context, target, pages, controls=controls)
                        if fence.served != [start, target]:
                            raise CaptureError("navigation finale divergente")
                    return {
                        "before": before, "after": after, "served": fence.served,
                        "blocked_requests": fence.blocked,
                        "screenshots": [shot, rehearsal._screenshot(page, directory, "after.png")],
                    }
                finally:
                    context.close()
            finally:
                browser.close()
    except playwright_error as exc:
        raise CaptureError("session Chromium interrompue ou indisponible") from exc


def _save(directory: Path, name: str, value: dict[str, Any]) -> None:
    rehearsal._write_exclusive(directory / name, rehearsal._encoded(value))


def observe(
    bundle: object, start: str, output_root: Path, *, controls: bool = False,
) -> dict[str, Any]:
    pages = _bundle(bundle, controls=controls)
    if start not in pages:
        raise CaptureError("page initiale absente")
    directory = _private_destination(output_root, prefix="browser-session-")
    _save(directory, "bundle.json", {"schema": 1, "pages": pages})
    state = _exercise(directory, pages, start, controls=controls)
    body = {
        "schema": 1, "scope": "STATIC_OFFLINE_BUNDLE", "session": str(directory),
        "bundle_sha256": _digest(pages), "controls": controls, **state,
        "classification": "private_local_only", "remote_write": False,
    }
    result = {**body, "observation_sha256": _digest(body)}
    _save(directory, "observation.json", result)
    return result


def _observation(directory: Path, digest: str) -> tuple[dict[str, Any], dict[str, str]]:
    _validate_private_directory(directory)
    if SESSION.fullmatch(directory.name) is None:
        raise CaptureError("dossier de session attendu")
    record = nd._load_snapshot(directory / "observation.json")
    controls = isinstance(record, dict) and record.get("controls") is True
    pages = _bundle(nd._load_snapshot(directory / "bundle.json"), controls=controls)
    if (
        not isinstance(record, dict) or record.get("observation_sha256") != digest
        or digest != _digest({key: value for key, value in record.items()
                              if key != "observation_sha256"})
        or record.get("session") != str(directory)
        or record.get("bundle_sha256") != _digest(pages)
        or record.get("screenshot") != _shot(directory / "observation.png")
    ):
        raise CaptureError("observation ou paquet divergent")
    return record, pages


def _plan(directory: Path, observation: dict[str, Any], index: int, issued: int) -> dict[str, Any]:
    before = observation["state"]
    controls = before["links"]
    if type(index) is not int or not 0 <= index < len(controls):
        raise CaptureError("contrôle hors observation")
    control = controls[index]
    if control["index"] != index or control["visible"] is not True:
        raise CaptureError("lien non visible ou ambigu")
    return {
        "schema": 1, "scope": "STATIC_OFFLINE_BUNDLE", "session": str(directory),
        "observation_sha256": observation["observation_sha256"],
        "bundle_sha256": observation["bundle_sha256"], "before": before,
        "control": control, "issued_at_unix": issued,
        "expires_at_unix": issued + rehearsal.TTL_SECONDS, "remote_write": False,
    }


def preview(directory: Path, observation_sha256: str, index: int) -> dict[str, Any]:
    record, _ = _observation(directory, observation_sha256)
    plan = _plan(directory, record, index, int(time.time()))
    _save(directory, "action.json", plan)
    return {**plan, "approval_sha256": _digest(plan)}


def _field_plan(
    directory: Path, record: dict[str, Any], ident: str, value: object, issued: int,
) -> dict[str, Any]:
    if record.get("controls") is not True:
        raise CaptureError("simulation de champs non autorisée")
    before = record["state"]
    rows = [row for row in before["fields"] if row["id"] == ident]
    if len(rows) != 1 or not rows[0]["visible"] or not rows[0]["enabled"]:
        raise CaptureError("champ masqué, désactivé ou ambigu")
    field = rows[0]
    kind = field["kind"]
    if kind == "checkbox":
        if type(value) is not bool:
            raise CaptureError("booléen attendu")
        key = "checked"
    elif kind == "select":
        if not isinstance(value, str) or value not in field["choices"]:
            raise CaptureError("choix non observé")
        key = "value"
    elif kind == "text":
        if (not isinstance(value, str) or len(value) > MAX_VALUE
                or any(not char.isprintable() for char in value)):
            raise CaptureError("texte synthétique hors contrat")
        key = "value"
    else:
        raise CaptureError("champ hors contrat")
    if field[key] == value:
        raise CaptureError("action sans changement")
    after = {**before, "fields": [
        {**row, key: value} if row["id"] == ident else row for row in before["fields"]
    ]}
    return {
        "schema": 1, "scope": "STATIC_OFFLINE_BUNDLE", "session": str(directory),
        "observation_sha256": record["observation_sha256"],
        "bundle_sha256": record["bundle_sha256"], "before": before,
        "field_action": {"id": ident, "kind": kind, "value": value},
        "expected_after": after, "issued_at_unix": issued,
        "expires_at_unix": issued + rehearsal.TTL_SECONDS, "remote_write": False,
    }


def preview_field(
    directory: Path, observation_sha256: str, ident: str, value: object,
) -> dict[str, Any]:
    record, _ = _observation(directory, observation_sha256)
    plan = _field_plan(directory, record, ident, value, int(time.time()))
    _save(directory, "action.json", plan)
    return {**plan, "approval_sha256": _digest(plan)}


def _perform_field(page: Any, action: dict[str, Any]) -> None:
    node = page.locator("#" + action["id"])
    if node.count() != 1 or not node.is_visible() or not node.is_enabled():
        raise CaptureError("champ devenu indisponible")
    kind, value = action["kind"], action["value"]
    if kind == "text":
        node.fill(value, timeout=rehearsal.TIMEOUT_MS)
    elif kind == "checkbox":
        node.set_checked(value, timeout=rehearsal.TIMEOUT_MS)
    elif kind == "select":
        node.select_option(value, timeout=rehearsal.TIMEOUT_MS)
    else:
        raise CaptureError("champ hors contrat")


def apply(directory: Path, approval: str) -> dict[str, Any]:
    _validate_private_directory(directory)
    plan = nd._load_snapshot(directory / "action.json")
    if not isinstance(plan, dict) or _digest(plan) != approval:
        raise CaptureError("action non approuvée")
    record, pages = _observation(directory, plan["observation_sha256"])
    issued = plan["issued_at_unix"]
    if type(issued) is not int:
        raise CaptureError("date de préparation invalide")
    if "field_action" in plan:
        action = plan["field_action"]
        expected = _field_plan(directory, record, action["id"], action["value"], issued)
    else:
        expected = _plan(directory, record, plan["control"]["index"], issued)
    _require_fresh_plan(plan)
    if plan != expected:
        raise CaptureError("action divergente")
    attempt = {"approval_sha256": approval, "observation_sha256": plan["observation_sha256"]}
    try:
        _save(directory, "attempt.json", attempt)
    except FileExistsError as exc:
        raise CaptureError("approbation déjà consommée") from exc
    try:
        result = _exercise(directory, pages, plan["before"]["path"], plan=plan,
                           controls=record.get("controls") is True)
    except (CaptureError, OSError):
        _save(directory, "receipt.json", {**attempt, "status": "FAILED"})
        raise
    body = {**attempt, **result, "status": "PASS", "remote_write": False,
            "scope": "STATIC_OFFLINE_BUNDLE"}
    receipt = {**body, "receipt_sha256": _digest(body)}
    _save(directory, "receipt.json", receipt)
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Navigation statique isolée sur paquet privé")
    commands = parser.add_subparsers(dest="command", required=True)
    obs = commands.add_parser("observe")
    obs.add_argument("--bundle", type=Path, required=True)
    obs.add_argument("--start", required=True)
    obs.add_argument("--output-dir", type=Path, required=True)
    obs.add_argument("--simulate-controls", action="store_true")
    prev = commands.add_parser("preview")
    prev.add_argument("--session", type=Path, required=True)
    prev.add_argument("--observation-sha256", required=True)
    prev.add_argument("--index", type=int, required=True)
    field = commands.add_parser("preview-field")
    field.add_argument("--session", type=Path, required=True)
    field.add_argument("--observation-sha256", required=True)
    field.add_argument("--id", required=True)
    field.add_argument("--value-json", type=Path, required=True)
    run = commands.add_parser("apply")
    run.add_argument("--session", type=Path, required=True)
    run.add_argument("--approve-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "observe":
            observed = observe(nd._load_snapshot(args.bundle), args.start, args.output_dir,
                               controls=args.simulate_controls)
            output = {key: observed[key] for key in ("session", "observation_sha256")}
        elif args.command == "preview":
            plan = preview(args.session, args.observation_sha256, args.index)
            output = {"approval_sha256": plan["approval_sha256"], "session": str(args.session)}
        elif args.command == "preview-field":
            value = nd._load_snapshot(args.value_json)
            plan = preview_field(args.session, args.observation_sha256, args.id, value)
            output = {"approval_sha256": plan["approval_sha256"], "session": str(args.session)}
        else:
            receipt = apply(args.session, args.approve_sha256)
            output = {"status": receipt["status"], "receipt_sha256": receipt["receipt_sha256"]}
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        print("BROWSER_SESSION=REFUSED_OR_INCOMPLETE")
        return 2
    print(json.dumps(output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
