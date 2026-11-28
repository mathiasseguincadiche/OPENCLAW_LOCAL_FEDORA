"""A synthetic authenticated browser session, entirely served by local route handlers."""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path
from secrets import token_hex
from typing import Any
from urllib.parse import parse_qs

from clawfedora import browser_rehearsal as rehearsal
from clawfedora import notion_inventory_diff as nd
from clawfedora.notion_write import _digest
from clawfedora.visual_capture import (
    CaptureError,
    _playwright_api,
    _private_destination,
    _validate_private_directory,
)

ORIGIN = "https://auth-rehearsal.invalid"
COOKIE = "atlas_session"
ACCOUNT = "atlas-test"
SESSION = re.compile(r"browser-auth-[a-f0-9]{32}\Z")
CSP = "default-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
PAGES = {
    "login": '<h1>Connexion de recette</h1><form method="post" action="/login">'
             '<label>Compte <input name="account" autocomplete="off"></label>'
             '<label>Code fictif <input name="code" type="password" autocomplete="off"></label>'
             '<button type="submit">Connexion</button></form>',
    "connected": '<h1>Connexion établie</h1><a href="/workspace">Espace de test</a>',
    "workspace": '<h1>Espace de test</h1><form method="post" action="/logout">'
                 '<button type="submit">Déconnexion</button></form>',
    "logged-out": '<h1>Session fermée</h1><a href="/workspace">Espace de test</a>',
    "denied": "<h1>Accès refusé</h1>",
}


def _plan(directory: Path, issued: int) -> dict[str, Any]:
    return {
        "schema": 1, "scope": "SYNTHETIC_AUTH_OFFLINE", "session": str(directory),
        "fixture_sha256": _digest({"pages": PAGES, "origin": ORIGIN, "csp": CSP}),
        "sequence": ["login", "workspace", "isolated_context_denied", "logout",
                     "revoked_session_denied"],
        "issued_at_unix": issued, "expires_at_unix": issued + rehearsal.TTL_SECONDS,
        "remote_write": False, "real_credentials": False,
    }


def _save(directory: Path, name: str, value: dict[str, Any]) -> None:
    rehearsal._write_exclusive(directory / name, rehearsal._encoded(value))


def preview(root: Path) -> dict[str, Any]:
    directory = _private_destination(root, prefix="browser-auth-")
    plan = _plan(directory, int(time.time()))
    _save(directory, "plan.json", plan)
    return {**plan, "approval_sha256": _digest(plan)}


class AuthFixture:
    """Only this in-memory fixture knows its disposable credentials and cookie."""

    def __init__(self, page: Any, code: str, token: str) -> None:
        self.page = page
        self.code = code
        self.token = token
        self.active = False
        self.expected: tuple[str, str] | None = None
        self.events: list[dict[str, Any]] = []
        self.blocked = 0

    def allow(self, method: str, path: str) -> None:
        if self.expected is not None or (method, path) not in {
            ("GET", "/"), ("POST", "/login"), ("GET", "/workspace"), ("POST", "/logout"),
        }:
            raise CaptureError("transition de session hors contrat")
        self.expected = (method, path)

    def _respond(self, route: Any, name: str, status: int = 200, *, cookie: str = "") -> None:
        headers = {
            "Content-Type": "text/html; charset=utf-8",
            "Content-Security-Policy": CSP,
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
        }
        if cookie:
            headers["Set-Cookie"] = cookie
        route.fulfill(status=status, headers=headers, body=(
            '<!doctype html><html lang="fr"><meta charset="utf-8"><title>Recette</title>'
            f"<main>{PAGES[name]}</main></html>"
        ))
        self.events.append({"state": name, "status": status})

    def handle(self, route: Any) -> None:
        request = route.request
        expected = self.expected
        if (
            expected is None or request.method != expected[0]
            or request.url != ORIGIN + expected[1] or request.frame != self.page.main_frame
            or request.resource_type != "document" or not request.is_navigation_request()
        ):
            self.blocked += 1
            route.abort()
            return
        self.expected = None
        method, path = expected
        headers = request.all_headers()
        authenticated = self.active and f"{COOKIE}={self.token}" in {
            part.strip() for part in headers.get("cookie", "").split(";")
        }
        if method == "GET" and path == "/":
            self._respond(route, "login")
        elif method == "POST" and path == "/login":
            data = request.post_data or ""
            try:
                fields = parse_qs(data, max_num_fields=2) if len(data) <= 512 else {}
            except ValueError:
                fields = {}
            if self.active or fields != {"account": [ACCOUNT], "code": [self.code]}:
                self._respond(route, "denied", 403)
                return
            self.active = True
            self._respond(route, "connected", cookie=(
                f"{COOKIE}={self.token}; Path=/; Secure; HttpOnly; SameSite=Strict"
            ))
        elif method == "GET" and path == "/workspace":
            if authenticated:
                self._respond(route, "workspace")
            else:
                self._respond(route, "denied", 403)
        elif authenticated:
            self.active = False
            self._respond(route, "logged-out", cookie=(
                f"{COOKIE}=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Strict"
            ))
        else:
            self._respond(route, "denied", 403)


def _context(browser: Any) -> Any:
    context = browser.new_context(
        offline=True, java_script_enabled=False, service_workers="block",
        accept_downloads=False, viewport={"width": 1000, "height": 640},
    )
    context.route_web_socket("**/*", lambda route: route.close())
    return context


def _heading(page: Any, text: str) -> None:
    node = page.locator("main h1")
    if node.count() != 1 or node.inner_text(timeout=rehearsal.TIMEOUT_MS) != text:
        raise CaptureError("état DOM de connexion divergent")


def _isolated(browser: Any, token: str) -> bool:
    context = _context(browser)
    try:
        page = context.new_page()
        fixture = AuthFixture(page, token_hex(16), token)
        fixture.active = True
        fixture.allow("GET", "/workspace")
        context.route("**/*", fixture.handle)
        page.goto(ORIGIN + "/workspace", timeout=rehearsal.TIMEOUT_MS)
        _heading(page, "Accès refusé")
        return not context.cookies() and fixture.events == [{"state": "denied", "status": 403}]
    finally:
        context.close()


def _run(directory: Path) -> dict[str, Any]:
    sync_playwright, playwright_error = _playwright_api()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                context = _context(browser)
                try:
                    return _exercise(browser, context, directory)
                finally:
                    context.close()
            finally:
                browser.close()
    except playwright_error as exc:
        raise CaptureError("recette de connexion Chromium interrompue") from exc


def _exercise(browser: Any, context: Any, directory: Path) -> dict[str, Any]:
    page = context.new_page()
    code, token = token_hex(16), token_hex(32)
    fixture = AuthFixture(page, code, token)
    context.route("**/*", fixture.handle)
    fixture.allow("GET", "/")
    page.goto(ORIGIN + "/", timeout=rehearsal.TIMEOUT_MS)
    _heading(page, "Connexion de recette")
    shots = [rehearsal._screenshot(page, directory, "login.png")]
    page.locator('input[name="account"]').fill(ACCOUNT, timeout=rehearsal.TIMEOUT_MS)
    page.locator('input[name="code"]').fill(code, timeout=rehearsal.TIMEOUT_MS)
    fixture.allow("POST", "/login")
    page.get_by_role("button", name="Connexion", exact=True).click(
        timeout=rehearsal.TIMEOUT_MS,
    )
    page.wait_for_url(ORIGIN + "/login", timeout=rehearsal.TIMEOUT_MS)
    _heading(page, "Connexion établie")
    cookies = context.cookies(ORIGIN)
    if len(cookies) != 1 or not all((
        cookies[0]["name"] == COOKIE, cookies[0]["value"] == token,
        cookies[0]["secure"], cookies[0]["httpOnly"], cookies[0]["sameSite"] == "Strict",
        cookies[0]["domain"] == "auth-rehearsal.invalid", cookies[0]["path"] == "/",
    )):
        raise CaptureError("cookie de recette hors contrat")
    fixture.allow("GET", "/workspace")
    page.get_by_role("link", name="Espace de test").click(timeout=rehearsal.TIMEOUT_MS)
    page.wait_for_url(ORIGIN + "/workspace", timeout=rehearsal.TIMEOUT_MS)
    _heading(page, "Espace de test")
    shots.append(rehearsal._screenshot(page, directory, "workspace.png"))
    if not _isolated(browser, token):
        raise CaptureError("isolation des contextes non démontrée")
    fixture.allow("POST", "/logout")
    page.get_by_role("button", name="Déconnexion").click(timeout=rehearsal.TIMEOUT_MS)
    page.wait_for_url(ORIGIN + "/logout", timeout=rehearsal.TIMEOUT_MS)
    _heading(page, "Session fermée")
    if fixture.active or context.cookies():
        raise CaptureError("révocation du cookie non démontrée")
    # Even replaying the old synthetic token cannot restore a revoked session.
    context.add_cookies([{"name": COOKIE, "value": token, "url": ORIGIN,
                          "secure": True, "httpOnly": True, "sameSite": "Strict"}])
    fixture.allow("GET", "/workspace")
    page.get_by_role("link", name="Espace de test").click(timeout=rehearsal.TIMEOUT_MS)
    page.wait_for_url(ORIGIN + "/workspace", timeout=rehearsal.TIMEOUT_MS)
    _heading(page, "Accès refusé")
    shots.append(rehearsal._screenshot(page, directory, "revoked.png"))
    if fixture.events != [
        {"state": "login", "status": 200}, {"state": "connected", "status": 200},
        {"state": "workspace", "status": 200}, {"state": "logged-out", "status": 200},
        {"state": "denied", "status": 403},
    ] or len(context.pages) != 1 or len(page.frames) != 1:
        raise CaptureError("séquence de connexion divergente")
    return {
        "events": fixture.events, "isolated_context_denied": True,
        "cookie_flags_verified": True, "cookie_cleared": True,
        "revoked_token_denied": True, "screenshots": shots, "blocked_requests": fixture.blocked,
    }


def apply(directory: Path, approval: str) -> dict[str, Any]:
    _validate_private_directory(directory)
    if SESSION.fullmatch(directory.name) is None:
        raise CaptureError("dossier de recette de connexion requis")
    record = nd._load_snapshot(directory / "plan.json")
    if not isinstance(record, dict) or _digest(record) != approval:
        raise CaptureError("approbation divergente")
    issued = record.get("issued_at_unix")
    if (
        type(issued) is not int or not issued <= int(time.time()) < issued + rehearsal.TTL_SECONDS
        or record != _plan(directory, issued)
    ):
        raise CaptureError("plan périmé ou divergent")
    attempt = {"approval_sha256": approval, "scope": record["scope"], "remote_write": False}
    try:
        _save(directory, "attempt.json", attempt)
    except FileExistsError as exc:
        raise CaptureError("approbation déjà consommée") from exc
    try:
        observed = _run(directory)
    except (CaptureError, OSError, ValueError):
        _save(directory, "receipt.json", {**attempt, "status": "FAILED"})
        raise
    body = {**attempt, **observed, "status": "PASS", "real_credentials": False}
    receipt = {**body, "receipt_sha256": _digest(body)}
    _save(directory, "receipt.json", receipt)
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Recette de connexion synthétique hors réseau")
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("preview")
    prepare.add_argument("--output-dir", type=Path, required=True)
    run = sub.add_parser("apply")
    run.add_argument("--session", type=Path, required=True)
    run.add_argument("--approve-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "preview":
            result = preview(args.output_dir)
        else:
            result = apply(args.session, args.approve_sha256)
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        print("BROWSER_AUTH=REFUSED_OR_INCOMPLETE")
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
