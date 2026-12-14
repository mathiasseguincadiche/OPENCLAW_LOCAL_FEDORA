"""Public documentation must stay navigable and aligned with code contracts.

This is intentionally a fast static test: no network, browser, model or GPU.
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote

import yaml

ROOT = Path(__file__).resolve().parents[1]
DOCS = (
    *sorted(ROOT.glob("*.md")),
    *sorted((ROOT / "docs").rglob("*.md")),
    *sorted((ROOT / ".github").glob("*.md")),
)
LOCAL_LINK = re.compile(r"!?(?:\[[^\]\n]*\])\(([^)\n]+)\)")


def test_all_repository_documentation_links_are_resolvable() -> None:
    broken: list[str] = []
    for file in DOCS:
        for match in LOCAL_LINK.finditer(file.read_text(encoding="utf-8")):
            href = match.group(1).strip().split(' "', 1)[0].strip("<>")
            if not href or href.startswith(("#", "http://", "https://", "mailto:", "data:")):
                continue
            target = unquote(href.split("#", 1)[0].split("?", 1)[0])
            if not target:
                continue
            candidate = file.parent / target
            if not candidate.exists():
                broken.append(f"{file.relative_to(ROOT)} -> {href}")
    assert not broken, "Liens locaux introuvables:\n" + "\n".join(broken)


def test_current_versions_documented_without_updating_history() -> None:
    versions = yaml.safe_load(
        (ROOT / "config/runtime_versions.yaml").read_text(encoding="utf-8")
    )
    status = (ROOT / "STATUS.md").read_text(encoding="utf-8")
    integrity = (ROOT / "docs/INSTALLATION_INTEGRITE.md").read_text(encoding="utf-8")
    for text in (status, integrity):
        assert versions["openclaw"]["version"] in text
        assert versions["ollama"]["version"] in text
        assert "/data/IA/Openclaw" in text
    assert "32K" not in (ROOT / "docs/INSTALLATION_SIMPLE_FEDORA45.md").read_text(
        encoding="utf-8"
    ).split("## 3. Un seul contrôle rapide", 1)[0]


def test_public_navigation_and_quick_check_match_runtime() -> None:
    main = (ROOT / "README.md").read_text(encoding="utf-8")
    docs = (ROOT / "docs/README.md").read_text(encoding="utf-8")
    guide = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    menu = (ROOT / "menu.sh").read_text(encoding="utf-8")
    assert all("/data/IA/Openclaw" in text for text in (main, docs, guide))
    assert "quick-check)" in menu
    for content in (main, docs, guide):
        assert "./menu.sh --action quick-check" in content
    for folder in ("reference", "validation", "archives/2026"):
        assert (ROOT / "docs" / folder / "README.md").is_file()
    for path in sorted((ROOT / "docs/fiches").glob("*.md")):
        assert path.name in docs, path.name


def test_historical_plans_are_identified_as_non_normative() -> None:
    plans = (
        "PROGRAMME_AMELIORATION_2026.md",
        "PLAN_QUALITE_2026.md",
        "PLAN_MIGRATION_HYBRIDE.md",
        "MIGRATION_OPENCLAW_2026_10_2.md",
        "PLAN_INTEGRATION_WEBUI.md",
        "AUDIT_COMPLEMENTAIRE_2026_10.md",
    )
    for name in plans:
        path = ROOT / "docs/archives/2026" / name
        assert "Archive de conception 2026" in path.read_text(encoding="utf-8")


def test_release_documentation_uses_real_line_breaks() -> None:
    """Reject literal backslash-n left by programmatic Markdown updates."""
    for name in ("STATUS.md", "docs/PYTHON_RUNTIME_LOCK.md"):
        content = (ROOT / name).read_text(encoding="utf-8")
        assert "\\n" not in content, f"{name}: escaped newline instead of Markdown line break"
    status_lines = (ROOT / "STATUS.md").read_text(encoding="utf-8").splitlines()
    assert any(line.startswith("| Runtime Python IA |") for line in status_lines)


def test_documented_menu_actions_exist_in_the_shipped_menu() -> None:
    """Reject stale --action commands in current public guides."""
    menu = (ROOT / "menu.sh").read_text(encoding="utf-8")
    action_block = menu.split('case "$ACTION" in', 1)[1]
    choices = set()
    for match in re.finditer(r"^  ([a-z][a-z0-9_-]*(?:\|[a-z0-9_-]+)*)\)", action_block, re.M):
        choices.update(match.group(1).split("|"))
    assert {"install", "quick-check", "validate"} <= choices
    assert "local-retire-cloud" not in choices
    pattern = re.compile(r"\./menu\.sh\s+--action\s+([a-z][a-z0-9_-]*)")
    stale = []
    for path in DOCS:
        if "Archive de conception 2026" in path.read_text(encoding="utf-8"):
            continue
        for match in pattern.finditer(path.read_text(encoding="utf-8")):
            if match.group(1) not in choices:
                stale.append(f"{path.relative_to(ROOT)}: {match.group(1)}")
    assert not stale, "Actions documentées inconnues:\n" + "\n".join(stale)


def test_pedagogy_and_preferences_are_documented_in_public_entrypoints() -> None:
    policy = yaml.safe_load((ROOT / "config/evals/pedagogy_conversations.yaml").read_text(
        encoding="utf-8"
    ))
    assert len(policy["scenarios"]) == 4
    assert all(len(item["turns"]) >= 3 for item in policy["scenarios"])
    guide = (ROOT / "docs/EVALUATION_PEDAGOGIE.md").read_text(encoding="utf-8")
    assert "clawfedora-pedagogy --plan" in guide
    for word in ("Clarté", "Profondeur", "Interactivité", "Exactitude"):
        assert word in guide
    for name in (
        "README.md",
        "docs/README.md",
        "docs/GUIDE.md",
        "docs/validation/README.md",
        "docs/fiches/05-apprendre.md",
    ):
        assert "EVALUATION_PEDAGOGIE.md" in (ROOT / name).read_text(encoding="utf-8")
    for field in ("explanation_style", "learning_summary"):
        assert field in (ROOT / "src/clawfedora/mentor.py").read_text(encoding="utf-8")
        assert field in (ROOT / "docs/fiches/08-reglages.md").read_text(encoding="utf-8")


def test_install_guide_uses_real_line_breaks_instead_of_escaped_newlines() -> None:
    guide = (ROOT / "docs/INSTALLATION_SIMPLE_FEDORA45.md").read_text(
        encoding="utf-8"
    )
    assert "\\nLe Python" not in guide
    assert "\\nen **Python" not in guide


def test_first_installation_guide_does_not_require_missing_python_dependencies() -> None:
    """A clean Workstation has no promise of git or project PyYAML before bootstrap."""
    full = (ROOT / "docs/INSTALLATION_SIMPLE_FEDORA45.md").read_text(
        encoding="utf-8"
    )
    handout = (ROOT / "docs/fiches/01-installer.md").read_text(
        encoding="utf-8"
    )
    # Installation commands live in operational guides; the README links to them.
    for document in (full, handout):
        assert "command -v git >/dev/null 2>&1 || sudo dnf5 install -y git" in document
        assert "mountpoint -q /data" in document
        assert 'cd "/data/IA/Openclaw/sources/OPENCLAW_LOCAL_FEDORA"' in document
        assert document.index("mountpoint -q /data") < document.index("sources clone")
        assert document.index("sources clone") < document.index(
            "./menu.sh --action install --apply"
        )
        assert "findmnt --mountpoint /data" in document
        # A new GNOME login starts in HOME, not in the git clone's directory.
        atelier = document.index("./menu.sh --action atelier-status")
        assert document.rfind('cd "/data/IA/Openclaw/sources/OPENCLAW_LOCAL_FEDORA"', 0, atelier) > (
            document.index("./menu.sh --action install --apply")
        )
    assert "python3.13 -m venv" in (ROOT / "scripts/linux/00_bootstrap.sh").read_text(
        encoding="utf-8"
    )
    install_commands = handout.split("## Installer\n", 1)[1].split(
        "## Ce que fait l'installation", 1
    )[0]
    assert install_commands.index("./menu.sh --action install --apply") < (
        install_commands.index("./menu.sh --action validate")
    )


def test_menu_is_executable_and_invokes_the_expected_installation_stages() -> None:
    import stat

    launcher = ROOT / "menu.sh"
    assert launcher.stat().st_mode & stat.S_IXUSR
    menu = launcher.read_text(encoding="utf-8")
    install = (ROOT / "scripts/linux/06_install.sh").read_text(encoding="utf-8")
    for step in (
        (
            "  install)\n"
            '    ((APPLY == 0)) || "$LINUX/19_preinstall_check.sh"\n'
            "    with_apply 06_install.sh"
        ),
        "claw_require_storage",
    ):
        assert step in menu
    for step in (
        '"$LINUX/00_bootstrap.sh"',
        '"$LINUX/05_provision_models.sh"',
        '"$LINUX/03_configure_openclaw.sh"',
    ):
        assert step in install
    assert "13_openwebui" not in menu and "webui-" not in menu


def test_install_guide_has_precheck_install_smoke_and_32k_acceptance_in_order() -> None:
    for path in ("docs/INSTALLATION_SIMPLE_FEDORA45.md",):
        content = (ROOT / path).read_text(encoding="utf-8")
        commands = (
            "./menu.sh --action precheck",
            "./menu.sh --action install --apply",
            "./menu.sh --action atelier-status",
            "./menu.sh --action quick-check",
            "./menu.sh --action acceptance-32k --apply",
        )
        positions = [content.index(command) for command in commands]
        assert positions == sorted(positions), path


def test_readme_routes_live_prequalification_and_installation_to_separate_guides() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/LIVE_USB_FEDORA45_PREQUALIFICATION.md" in readme
    assert "docs/INSTALLATION_SIMPLE_FEDORA45.md" in readme
    assert "docs/AUDIT_SOURCE_2026_10_27.md" in readme
    assert "bash scripts/linux/16_live_usb_preflight.sh" in readme
    # The hardware-only Live probe must not become an installer recipe.
    live = (ROOT / "docs/LIVE_USB_FEDORA45_PREQUALIFICATION.md").read_text(encoding="utf-8")
    assert "\\`" not in live
    assert "INSTALLATION_AUTHORIZED=false" in live
    assert "ni OpenClaw, ni les modèles, ni l'Atelier" in live


def test_first_use_guides_do_not_send_readers_to_retired_interface() -> None:
    for name in ("01-installer.md", "02-premier-essai.md", "03-discuter.md"):
        guide = (ROOT / "docs/fiches" / name).read_text(encoding="utf-8")
        assert "http://127.0.0.1:18890" in guide
        assert "http://127.0.0.1:3000" not in guide
    first = (ROOT / "docs/fiches/02-premier-essai.md").read_text(encoding="utf-8")
    assert "cela ne vaut pas réception complète" in first
    assert "rapport privé" in first


def test_installation_delivery_documentation_matches_approved_policy() -> None:
    import json

    policy = json.loads(
        (ROOT / "config/npm-tar8-candidate/policy.json").read_text(encoding="utf-8")
    )
    guide = (ROOT / "docs/INSTALLATION_SIMPLE_FEDORA45.md").read_text(encoding="utf-8")
    # A revocation must remain possible without changing this documentation test.
    assert type(policy["deployment_approved"]) is bool
    assert "deployment_approved" in guide and "vaut `true`" in guide
    assert policy["legacy"]["deployment_approved"] is False
    assert policy["release"]["zip_sha256"] in guide
    assert policy["release"]["draft"] in guide
    assert guide.index("sha256sum -c -") < guide.index("pack_npm_tar8_delivery.py verify")
    assert guide.index("pack_npm_tar8_delivery.py verify") < guide.index("python3 -m zipfile -e")
    assert guide.index("--verify-candidate") < guide.index("./menu.sh --action install --apply")
    assert "s'arrêter au premier échec" in guide


def test_maintenance_guides_preserve_integrity_and_restore_boundaries() -> None:
    help_text = (ROOT / "docs/fiches/10-depanner.md").read_text(encoding="utf-8")
    maintenance = (ROOT / "docs/fiches/09-entretenir.md").read_text(encoding="utf-8")
    assert "Ne pas supprimer `state/model-identities.json`" in help_text
    assert "digest de référence divergent" in help_text
    assert "supprime `/data/IA/Openclaw/state/model-identities.json`" not in help_text
    assert "distinct du runtime actif" in maintenance
    assert "clawfedora-backup-verify ARCHIVE" in maintenance
    assert "Ne pas déplacer la copie restaurée à la place de" in maintenance
    assert "ne pas restaurer un ancien arbre npm" in maintenance
    assert "la sauvegarde ou l'arrêt peut lui-même échouer" in maintenance
    assert "contrôles d'intégrité et l'audit" in maintenance


def test_public_documentation_indexes_cover_reference_and_acceptance_pages() -> None:
    docs = ROOT / "docs"
    indexes = (docs / "README.md", docs / "reference/README.md", docs / "validation/README.md")
    scope = {
        *docs.glob("*.md"),
        *(docs / "validation").glob("*.md"),
        *(docs / "fiches").glob("*.md"),
    }
    indexed = set(indexes)
    for index in indexes:
        for match in LOCAL_LINK.finditer(index.read_text(encoding="utf-8")):
            href = match.group(1).strip().split(' "', 1)[0].strip("<>")
            if not href or href.startswith(("#", "http://", "https://", "mailto:", "data:")):
                continue
            target = unquote(href.split("#", 1)[0].split("?", 1)[0])
            if target:
                indexed.add((index.parent / target).resolve())
    missing = sorted(scope - indexed)
    assert not missing, "Documents absents des index :\n" + "\n".join(
        str(path.relative_to(ROOT)) for path in missing
    )


def test_documentation_onboarding_precedes_advanced_topics() -> None:
    docs = ROOT / "docs"
    index = (docs / "README.md").read_text(encoding="utf-8")
    headings = (
        "## Commencer simplement", "## Les 11 fiches pédagogiques",
        "## Trouver une référence ou une preuve", "## Choisir les modèles selon le travail",
    )
    positions = [index.index(heading) for heading in headings]
    assert positions == sorted(positions)
    for destination in ("reference/README.md", "validation/README.md", "archives/2026/README.md"):
        assert f"]({destination})" in index[index.index(headings[2]):index.index(headings[3])]
    home = (ROOT / "README.md").read_text(encoding="utf-8")
    for destination in ("docs/README.md", "docs/reference/README.md", "docs/validation/README.md"):
        assert f"]({destination})" in home


def test_public_entrypoint_markdown_anchors_resolve() -> None:
    from urllib.parse import urlsplit

    from clawfedora.github_document_links import _document

    entrypoints = (
        "README.md", "STATUS.md", "docs/README.md", "docs/reference/README.md",
        "docs/validation/README.md", "docs/GUIDE.md",
    )
    broken = []
    for name in entrypoints:
        source = ROOT / name
        document = _document(source.read_text(encoding="utf-8"))
        for line, href in document.links:
            url = urlsplit(href)
            if url.scheme or url.netloc or not url.fragment:
                continue
            target = source.parent / unquote(url.path) if url.path else source
            if target.suffix.lower() != ".md":
                continue
            if not target.is_file() or unquote(url.fragment) not in _document(
                target.read_text(encoding="utf-8")
            ).anchors:
                broken.append(f"{name}:{line}: {href}")
    assert not broken, "Ancres locales introuvables :\n" + "\n".join(broken)


def test_current_status_distinguishes_software_and_physical_reception() -> None:
    import json

    status = (ROOT / "STATUS.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    grammar = json.loads(
        (ROOT / "config/editorial/grammalecte-rpm-lock.json").read_text(encoding="utf-8")
    )
    language_tool = json.loads(
        (ROOT / "config/editorial/languagetool-lock.json").read_text(encoding="utf-8")
    )
    assert "NOT_END_TO_END_QUALIFIED" in status and "NOT_END_TO_END_QUALIFIED" in readme
    assert "installation physique à faire" in readme
    assert "SHA testé, résultats et limites](STATUS.md)" in readme
    assert "2 387 tests" not in readme
    assert grammar["decision"]["production_activation"] is False
    assert grammar["decision"]["default_external_checker"] == "NONE"
    assert language_tool["deployment_status"] == "BLOCKED_PENDING_SUPPLY_CHAIN_REVIEW"
    assert "Aucun correcteur externe activé" in status
    assert "LanguageTool suspendu" in status
