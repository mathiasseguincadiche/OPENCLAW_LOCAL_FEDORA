"""The operator can approve only one exact, private browser rehearsal."""

from __future__ import annotations

import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from clawfedora import browser_auth_rehearsal as auth
from clawfedora import browser_rehearsal as rehearsal
from clawfedora import browser_session as generic
from clawfedora.cli import main


def _no_browser(*_args: Any) -> Any:
    pytest.fail("Chromium ne doit pas démarrer")


@pytest.fixture
def output(tmp_path: Path) -> Path:
    directory = tmp_path / "proofs"
    directory.mkdir(mode=0o700)
    return directory


def test_preview_cli_records_private_plan_without_opening_browser(
    output: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(rehearsal, "_playwright_api", _no_browser)
    assert main(["browser-rehearsal", "preview", "--output-dir", str(output)]) == 0
    plan = json.loads(capsys.readouterr().out)
    directory = Path(plan["session"])
    raw = (directory / "plan.json").read_bytes()
    assert directory.parent == output
    assert plan["status"] == "PREVIEW"
    assert plan["approval_sha256"] == hashlib.sha256(raw).hexdigest()
    assert plan["expires_at_unix"] - plan["issued_at_unix"] == 900
    assert json.loads(raw)["action"] == "open-details"
    assert {path.name for path in directory.iterdir()} == {"plan.json"}
    assert directory.stat().st_mode & 0o777 == 0o700
    assert (directory / "plan.json").stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("variant", ["incorrect", "modified", "expired", "moved", "link"])
def test_apply_refuses_an_unapproved_or_stale_plan(
    variant: str, output: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(rehearsal, "_playwright_api", _no_browser)
    monkeypatch.setattr(rehearsal.time, "time", lambda: 10000.0)
    preview = rehearsal.preview(output)
    directory = Path(preview["session"])
    approval = preview["approval_sha256"]
    path = directory / "plan.json"
    if variant == "incorrect":
        approval = "a" * 64
    elif variant == "modified":
        raw = path.read_bytes().replace(b"open-details", b"change-site")
        path.write_bytes(raw)
        approval = hashlib.sha256(raw).hexdigest()
    elif variant == "expired":
        monkeypatch.setattr(rehearsal.time, "time", lambda: 10900.0)
    elif variant == "moved":
        parent = output / "moved"
        parent.mkdir(mode=0o700)
        directory = directory.rename(parent / directory.name)
    else:
        current = path.rename(directory / "reference.json")
        path.symlink_to(current)

    with pytest.raises((OSError, rehearsal.CaptureError)):
        rehearsal.apply(directory, approval)
    assert not (directory / "attempt.json").exists()


def test_approval_is_used_only_once_even_with_concurrent_calls(
    output: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = rehearsal.preview(output)
    directory = Path(plan["session"])
    calls: list[Path] = []

    def fake_browser(session: Path, approved: dict[str, Any]) -> dict[str, Any]:
        assert (session / "attempt.json").is_file()
        calls.append(session)
        return {"before": approved["before"], "after": approved["after"], "screenshots": []}

    monkeypatch.setattr(rehearsal, "_exercise", fake_browser)

    def run() -> str:
        try:
            return str(rehearsal.apply(directory, plan["approval_sha256"])["status"])
        except rehearsal.CaptureError as exc:
            assert "déjà utilisée" in str(exc)
            return "SPENT"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: run(), range(2)))
    assert sorted(results) == ["PASS", "SPENT"]
    assert calls == [directory]
    receipt = directory / "receipt.json"
    assert json.loads(receipt.read_bytes())["approval_sha256"] == plan["approval_sha256"]
    assert receipt.stat().st_mode & 0o777 == 0o600


def test_interrupted_attempt_cannot_reuse_approval(
    output: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = rehearsal.preview(output)
    directory = Path(plan["session"])

    def interrupted(_session: Path, _plan: dict[str, Any]) -> dict[str, Any]:
        raise rehearsal.CaptureError("capture interrompue")

    monkeypatch.setattr(rehearsal, "_exercise", interrupted)
    with pytest.raises(rehearsal.CaptureError, match="refaire la préparation"):
        rehearsal.apply(directory, plan["approval_sha256"])
    assert json.loads((directory / "receipt.json").read_bytes())["status"] == "FAILED"
    monkeypatch.setattr(rehearsal, "_exercise", _no_browser)
    with pytest.raises(rehearsal.CaptureError, match="déjà utilisée"):
        rehearsal.apply(directory, plan["approval_sha256"])


@pytest.mark.parametrize("scenario", ["details", "navigation"])
def test_real_chromium_applies_one_rehearsal_and_records_dom_and_screenshots(
    output: Path, capsys: pytest.CaptureFixture[str], scenario: str,
) -> None:
    if os.getenv("CLAWFEDORA_REQUIRE_BROWSER_REHEARSAL") != "1":
        pytest.skip("Exécuté dans le job Chromium de la CI")
    proposal = rehearsal.propose(scenario)
    assert main([
        "browser-rehearsal", "preview", "--output-dir", str(output), "--scenario", scenario,
        "--proposal-sha256", proposal["proposal_sha256"],
    ]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["proposal_sha256"] == proposal["proposal_sha256"]
    assert plan["approval_sha256"] != proposal["proposal_sha256"]
    args = [
        "browser-rehearsal", "apply", "--session", plan["session"],
        "--approve-sha256", plan["approval_sha256"],
    ]
    assert main(args) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["status"] == "PASS" and receipt["scope"] == "SYNTHETIC_OFFLINE"
    assert receipt["before"] == plan["before"] and receipt["after"] == plan["after"]
    if scenario == "details":
        assert receipt["before"] == {"details_open": False, "result_visible": False}
        assert receipt["after"] == {"details_open": True, "result_visible": True}
    else:
        assert receipt["before"]["url"] == rehearsal.NAV_HOME
        assert receipt["after"]["url"] == rehearsal.NAV_REPORT
        assert receipt["navigation"]["served"] == [rehearsal.NAV_HOME, rehearsal.NAV_REPORT]
    assert receipt["fixture_sha256"] == plan["fixture_sha256"]
    assert [row["filename"] for row in receipt["screenshots"]] == ["before.png", "after.png"]
    session = Path(plan["session"])
    for image in receipt["screenshots"]:
        path = session / image["filename"]
        assert image["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        assert path.stat().st_mode & 0o777 == 0o600
    assert receipt["screenshots"][0]["sha256"] != receipt["screenshots"][1]["sha256"]
    assert main(args) == 2
    assert "déjà utilisée" in json.loads(capsys.readouterr().out)["reason"]


def test_navigation_approval_cannot_bind_a_modified_destination(
    output: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(rehearsal, "_playwright_api", _no_browser)
    plan = rehearsal.preview(output, scenario="navigation")
    session = Path(plan["session"])
    path = session / "plan.json"
    raw = path.read_bytes().replace(b".invalid/rapport", b".invalid/autre")
    path.write_bytes(raw)
    with pytest.raises(rehearsal.CaptureError, match="plan différent"):
        rehearsal.apply(session, hashlib.sha256(raw).hexdigest())
    assert not (session / "attempt.json").exists()


@pytest.mark.parametrize("modified", [
    {"href": "/autre"},
    {"href": "https://hors-perimetre.invalid/"},
    {"target": "_blank"},
    {"download": ""},
    {"ping": "https://hors-perimetre.invalid/"},
])
def test_navigation_refuses_a_different_link_before_click(modified: dict[str, str]) -> None:
    attrs = {"href": "/rapport", **modified}
    link = SimpleNamespace(
        count=lambda: 1, is_visible=lambda: True,
        get_attribute=lambda attr, **_kwargs: attrs.get(attr),
    )
    with pytest.raises(rehearsal.CaptureError, match="clic refusé"):
        rehearsal._report_link(SimpleNamespace(locator=lambda _selector: link))


def test_navigation_fence_consumes_only_the_expected_main_frame_gets() -> None:
    primary = object()
    foreign = object()
    fence = rehearsal._NavigationFence(SimpleNamespace(main_frame=primary), RuntimeError)
    seen: list[str] = []

    def request(
        url: str, *, frame: object = primary, method: str = "GET",
        resource: str = "document", navigation: bool = True,
    ) -> None:
        fence.handle(SimpleNamespace(
            request=SimpleNamespace(
                url=url, frame=frame, method=method, resource_type=resource,
                is_navigation_request=lambda: navigation,
            ),
            abort=lambda: seen.append("refus"),
            fulfill=lambda **_response: seen.append(url),
        ))

    request(rehearsal.NAV_REPORT)
    request(rehearsal.NAV_HOME)
    request(rehearsal.NAV_HOME)
    fence.authorize_report()
    request(rehearsal.NAV_REPORT, method="POST")
    request(rehearsal.NAV_REPORT, resource="fetch", navigation=False)
    request(rehearsal.NAV_REPORT, frame=foreign)
    request(rehearsal.NAV_REPORT + "?parametre=1")
    request("https://hors-perimetre.invalid/")
    request(rehearsal.NAV_REPORT)
    request(rehearsal.NAV_REPORT)
    assert fence.served == [rehearsal.NAV_HOME, rehearsal.NAV_REPORT]
    assert fence.blocked_requests == 8 and seen.count("refus") == 8
    assert fence.expected is None
    with pytest.raises(rehearsal.CaptureError, match="déjà utilisée"):
        fence.authorize_report()


def test_real_chromium_refuses_another_destination_and_another_tab() -> None:
    if os.getenv("CLAWFEDORA_REQUIRE_BROWSER_REHEARSAL") != "1":
        pytest.skip("Exécuté dans le job Chromium de la CI")
    sync_playwright, playwright_error = rehearsal._playwright_api()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            context = browser.new_context(offline=True, service_workers="block")
            try:
                page = context.new_page()
                fence = rehearsal._NavigationFence(page, playwright_error)
                context.route("**/*", fence.handle)
                page.goto(rehearsal.NAV_HOME, timeout=5000)
                fence.authorize_report()
                other = context.new_page()
                with pytest.raises(playwright_error):
                    other.goto(rehearsal.NAV_REPORT, timeout=5000)
                with pytest.raises(playwright_error):
                    other.goto(rehearsal.NAV_HOME + "hors-perimetre", timeout=5000)
                other.close()
                assert fence.served == [rehearsal.NAV_HOME]
                assert fence.blocked_requests >= 2
                assert page.url == rehearsal.NAV_HOME
                rehearsal._report_link(page).click(timeout=5000)
                assert page.url == rehearsal.NAV_REPORT
                assert fence.served == [rehearsal.NAV_HOME, rehearsal.NAV_REPORT]
                with pytest.raises(playwright_error):
                    page.reload(timeout=5000)
            finally:
                context.close()
        finally:
            browser.close()


def test_role_proposal_fingerprint_binds_the_scenario_but_cannot_approve_it(
    output: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(rehearsal, "_playwright_api", _no_browser)
    proposal = rehearsal.propose("navigation")
    digest = proposal["proposal_sha256"]
    assert main([
        "browser-rehearsal", "preview", "--output-dir", str(output),
        "--scenario", "details", "--proposal-sha256", digest,
    ]) == 2
    assert "proposition divergente" in json.loads(capsys.readouterr().out)["reason"]
    assert list(output.iterdir()) == []

    prepared = rehearsal.preview(output, scenario="navigation", proposal_sha256=digest)
    session = Path(prepared["session"])
    assert prepared["fixture_sha256"] == proposal["fixture_sha256"]
    assert prepared["after"] == proposal["after"]
    with pytest.raises(rehearsal.CaptureError, match="empreinte divergente"):
        rehearsal.apply(session, digest)
    assert not (session / "attempt.json").exists()


def _generic_bundle() -> dict[str, Any]:
    return {"schema": 1, "pages": {
        "/": '<title>Accueil</title><main><h1>Projet</h1>'
             '<a href="/guide">Guide technique</a>'
             '<details><summary>Archives</summary><a href="/archive">Archive</a></details>'
             '</main>',
        "/guide": '<title>Guide</title><h1>Déploiement</h1><a href="/">Retour</a>',
        "/archive": "<title>Archive</title><h1>Historique</h1>",
    }}


@pytest.mark.parametrize("html", [
    '<script>alert(1)</script>',
    '<meta http-equiv="refresh" content="0;url=https://example.org/">',
    '<a href="https://example.org/">Sortir</a>',
    '<a href="/guide" target="_blank">Nouvel onglet</a>',
    '<a href="/guide" onclick="alert(1)">Action</a>',
    '<img src="https://example.org/image.png">',
    '<iframe src="/guide"></iframe>',
    '<form action="/guide"><input name="secret"></form>',
    '<a href="/absent">Inconnu</a>',
    '<svg><a href="/guide">SVG</a></svg>',
])
def test_generic_browser_refuses_active_markup_before_browser(
    html: str, output: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(generic, "_playwright_api", _no_browser)
    bundle = _generic_bundle()
    bundle["pages"]["/"] = html
    with pytest.raises(ValueError):
        generic.observe(bundle, "/", output)
    assert not list(output.iterdir())


def test_generic_bundle_is_normalized_and_bounded() -> None:
    bundle = _generic_bundle()
    bundle["pages"]["/guide"] += "<p>A &amp; B &lt; C</p>"
    normalized = generic._bundle(bundle)
    assert generic._bundle({"schema": 1, "pages": normalized}) == normalized
    bundle["pages"]["/guide"] = "<p>" + "x" * generic.MAX_HTML + "</p>"
    with pytest.raises(ValueError, match="volumineuse"):
        generic._bundle(bundle)


def test_real_chromium_generic_browser_observes_and_navigates_once(output: Path) -> None:
    if os.getenv("CLAWFEDORA_REQUIRE_BROWSER_REHEARSAL") != "1":
        pytest.skip("Exécuté dans le job Chromium de la CI")
    observed = generic.observe(_generic_bundle(), "/", output)
    directory = Path(observed["session"])
    assert observed["state"]["title"] == "Accueil"
    assert observed["state"]["links"] == [
        {"index": 0, "target": "/guide", "visible": True, "label": "Guide technique"},
        {"index": 1, "target": "/archive", "visible": False, "label": "Archive"},
    ]
    digest = observed["observation_sha256"]
    with pytest.raises(ValueError, match="non visible"):
        generic.preview(directory, digest, 1)
    with pytest.raises(ValueError, match="divergent"):
        generic.preview(directory, "f" * 64, 0)
    plan = generic.preview(directory, digest, 0)
    with pytest.raises(ValueError, match="non approuvée"):
        generic.apply(directory, "f" * 64)
    assert not (directory / "attempt.json").exists()
    result = generic.apply(directory, plan["approval_sha256"])
    assert result["status"] == "PASS" and result["remote_write"] is False
    assert result["served"] == ["/", "/guide"]
    assert result["after"]["headings"] == ["Déploiement"]
    assert len(result["screenshots"]) == 2
    with pytest.raises(ValueError, match="consommée"):
        generic.apply(directory, plan["approval_sha256"])


def _field_bundle() -> dict[str, Any]:
    return {"schema": 1, "pages": {
        "/": '<h1>Paramètres de recette</h1>'
             '<label for="title">Titre</label><input id="title" type="text">'
             '<input id="enabled" type="checkbox">'
             '<select id="mode"><option value="dev">Dev</option>'
             '<option value="prod">Prod</option></select>'
             '<input id="locked" type="text" disabled>'
             '<details><summary>Avancé</summary><input id="hidden" type="text"></details>',
    }}


@pytest.mark.parametrize("html", [
    '<input id="password" type="password">',
    '<input id="file" type="file">',
    '<input id="name" type="text" value="secret">',
    '<input id="name" type="text" oninput="alert(1)">',
    '<input id="name" type="text" formaction="/guide">',
    '<form action="/"><input id="name" type="text"></form>',
    '<button type="submit">Envoyer</button>',
])
def test_control_mode_refuses_active_or_sensitive_markup(html: str) -> None:
    with pytest.raises(ValueError):
        generic._bundle({"schema": 1, "pages": {"/": html}}, controls=True)


def test_control_mode_requires_explicit_opt_in() -> None:
    with pytest.raises(ValueError):
        generic._bundle(_field_bundle())
    normalized = generic._bundle(_field_bundle(), controls=True)
    assert generic._bundle({"schema": 1, "pages": normalized}, controls=True) == normalized


@pytest.mark.parametrize(("ident", "value"), [
    ("title", "Recette Atlas"), ("enabled", True), ("mode", "prod"),
])
def test_real_chromium_simulates_one_approved_field(
    output: Path, ident: str, value: object,
) -> None:
    if os.getenv("CLAWFEDORA_REQUIRE_BROWSER_REHEARSAL") != "1":
        pytest.skip("Exécuté dans le job Chromium de la CI")
    observation = generic.observe(_field_bundle(), "/", output, controls=True)
    directory = Path(observation["session"])
    digest = observation["observation_sha256"]
    for field, rejected in (("locked", "x"), ("hidden", "x"), ("enabled", "true"),
                            ("mode", "absent"), ("title", "x" * 121)):
        with pytest.raises(ValueError):
            generic.preview_field(directory, digest, field, rejected)
    plan = generic.preview_field(directory, digest, ident, value)
    with pytest.raises(ValueError, match="non approuvée"):
        generic.apply(directory, "f" * 64)
    result = generic.apply(directory, plan["approval_sha256"])
    assert result["after"] == plan["expected_after"]
    assert result["served"] == ["/"] and result["remote_write"] is False
    assert len(result["screenshots"]) == 2
    with pytest.raises(ValueError, match="consommée"):
        generic.apply(directory, plan["approval_sha256"])


def test_auth_preview_refuses_wrong_approval_and_expiration(
    output: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(auth, "_playwright_api", _no_browser)
    prepared = auth.preview(output)
    directory = Path(prepared["session"])
    assert prepared["real_credentials"] is False and prepared["remote_write"] is False
    with pytest.raises(ValueError, match="divergente"):
        auth.apply(directory, "f" * 64)
    monkeypatch.setattr(auth.time, "time", lambda: prepared["expires_at_unix"])
    with pytest.raises(ValueError, match="périmé"):
        auth.apply(directory, prepared["approval_sha256"])
    assert not (directory / "attempt.json").exists()


def test_real_chromium_auth_session_is_isolated_and_revoked(output: Path) -> None:
    if os.getenv("CLAWFEDORA_REQUIRE_BROWSER_REHEARSAL") != "1":
        pytest.skip("Exécuté dans le job Chromium de la CI")
    plan = auth.preview(output)
    directory = Path(plan["session"])
    result = auth.apply(directory, plan["approval_sha256"])
    assert result["status"] == "PASS" and result["remote_write"] is False
    assert result["cookie_flags_verified"] and result["cookie_cleared"]
    assert result["isolated_context_denied"] and result["revoked_token_denied"]
    assert [row["status"] for row in result["events"]] == [200, 200, 200, 200, 403]
    assert len(result["screenshots"]) == 3
    for file in directory.glob("*.json"):
        assert auth.ACCOUNT not in file.read_text()
        assert auth.COOKIE not in file.read_text()
    with pytest.raises(ValueError, match="consommée"):
        auth.apply(directory, plan["approval_sha256"])


@pytest.mark.parametrize("now", [9999, 10900, 10901])
def test_e06_refuses_expired_or_future_browser_approval(
    now: int, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(generic, "time", SimpleNamespace(time=lambda: now))
    with pytest.raises(ValueError, match="périmée"):
        generic._require_fresh_plan({"issued_at_unix": 10000})


def test_e06_accepts_approval_inside_its_window(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(generic, "time", SimpleNamespace(time=lambda: 10899))
    generic._require_fresh_plan({"issued_at_unix": 10000})


@pytest.mark.parametrize("controls", [False, True])
def test_e06_real_chromium_expiry_after_before_capture(
    controls: bool, output: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    if os.getenv("CLAWFEDORA_REQUIRE_BROWSER_REHEARSAL") != "1":
        pytest.skip("Exécuté dans le job Chromium de la CI")
    clock = [10000]
    monkeypatch.setattr(generic, "time", SimpleNamespace(time=lambda: clock[0]))
    bundle = _field_bundle() if controls else _generic_bundle()
    observation = generic.observe(bundle, "/", output, controls=controls)
    directory = Path(observation["session"])
    digest = observation["observation_sha256"]
    plan = (
        generic.preview_field(directory, digest, "title", "Atlas")
        if controls else generic.preview(directory, digest, 0)
    )
    screenshot = rehearsal._screenshot

    def capture_then_expire(page: Any, dest: Path, name: str) -> dict[str, Any]:
        result = screenshot(page, dest, name)
        if name == "before.png":
            clock[0] += rehearsal.TTL_SECONDS
        return result

    monkeypatch.setattr(rehearsal, "_screenshot", capture_then_expire)
    monkeypatch.setattr(generic, "_perform_field", _no_browser)
    with pytest.raises(ValueError, match="périmée"):
        generic.apply(directory, plan["approval_sha256"])
    assert (directory / "attempt.json").is_file()
    assert json.loads((directory / "receipt.json").read_text())["status"] == "FAILED"
    assert not (directory / "after.png").exists()
    clock[0] = 10000
    with pytest.raises(ValueError, match="consommée"):
        generic.apply(directory, plan["approval_sha256"])
