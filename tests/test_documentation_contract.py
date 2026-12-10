"""Prevent stale user-facing capability claims from surviving configuration changes."""

from pathlib import Path

from clawfedora.atelier_chat import MAX_USER_BYTES
from clawfedora.chat_context import HISTORY_CHAR_BUDGET, RECALLED_TURNS, RECENT_TURNS
from clawfedora.core_config import daily_limits, root_contract

ROOT = Path(__file__).resolve().parents[1]


def test_chat_guide_tracks_local_context() -> None:
    fleet = root_contract(ROOT, "model_catalog.yaml")["fleet_policy"]
    guide = (ROOT / "docs/fiches/03-discuter.md").read_text(encoding="utf-8")
    files = (ROOT / "docs/fiches/06-fichiers-et-schemas.md").read_text(
        encoding="utf-8"
    )
    context = int(fleet["openclaw_agent_context_tokens"])
    architecture = (ROOT / "docs/ARCHITECTURE_LOCALE_QWEN_ORNITH.md").read_text()
    assert str(context) in architecture
    assert "Qwen" in architecture and "Ornith" in architecture
    native = guide.split("## Anciennes interfaces", 1)[0]
    assert f"{MAX_USER_BYTES:,}".replace(",", " ") in native
    assert f"{HISTORY_CHAR_BUDGET:,}".replace(",", " ") in native
    assert "six échanges" in native.replace("\n", " ") and RECENT_TURNS == 6
    assert "trois échanges" in native and RECALLED_TURNS == 3
    assert "Open WebUI" not in native
    assert int(daily_limits(ROOT)["max_history_bytes"]) == 32_000
    assert "local" in files and "cloud" in files
    assert "projet" in files and "ingestion" in files


def test_public_readme_is_clear_about_unverified_runtime() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    status = (ROOT / "STATUS.md").read_text(encoding="utf-8")
    assert "PC cible reste à valider" in readme
    assert "À mesurer" in status and "OpenRouter" in status
    assert "sans créer de projet" in readme


def test_october_stabilization_docs_do_not_overclaim_runtime() -> None:
    audit = (ROOT / "docs/archives/2026/AUDIT_COMPLEMENTAIRE_2026_10.md").read_text(encoding="utf-8")
    status = (ROOT / "STATUS.md").read_text(encoding="utf-8")
    programme = (ROOT / "docs/archives/2026/PROGRAMME_AMELIORATION_2026.md").read_text(
        encoding="utf-8"
    )
    assert "fait encore `pip install --upgrade pip setuptools wheel`" not in audit
    for number in range(110, 115):
        assert f"#{number}" in audit
    assert "pas des essais sur le PC cible" in status
    assert "dépendances transitives" in programme
    assert not (ROOT / "config/webui_policy.yaml").exists()
