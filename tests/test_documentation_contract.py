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


def test_discussion_role_table_matches_active_agent_catalog() -> None:
    agents = root_contract(ROOT, "core/agents.yaml")["agents"]
    models = root_contract(ROOT, "model_catalog.yaml")["models"]
    guide = (ROOT / "docs/fiches/03-discuter.md").read_text(encoding="utf-8")
    labels = {
        "Mentor": "chef-operations",
        "Recherche": "expert-recherche",
        "Architecte": "architecte-solutions",
        "DevOps": "ingenieur-devops",
        "Sécurité": "ingenieur-securite",
        "Rédacteur": "redacteur-pedagogique",
        "Auditeur": "auditeur-qualite",
    }
    assert set(labels.values()) == set(agents)
    table = guide.split("| Besoin | Rôle / modèle |", 1)[1].split("\n\n", 1)[0]
    rows = {}
    for line in table.splitlines():
        if " / " in line:
            label, family = line.split("|")[2].strip().split(" / ")
            assert label not in rows
            rows[label] = family.lower()
    assert rows == {
        label: models[agents[role]["model"]]["family"] for label, role in labels.items()
    }


def test_settings_distinguish_history_limits_and_reasoning_capabilities() -> None:
    models = root_contract(ROOT, "model_catalog.yaml")["models"]
    settings = (ROOT / "docs/fiches/08-reglages.md").read_text(encoding="utf-8")
    assert {name for name, spec in models.items() if "thinking" in spec["capabilities"]} == {
        "qwen-max", "ornith-code",
    }
    assert {name for name, spec in models.items() if spec.get("thinking_default") == "low"} == {
        "ornith-code",
    }
    assert "Qwen et Ornith déclarent la capacité" in settings
    assert "Seul Ornith active explicitement" in settings
    assert "Plafond configuré d'historique | 32 000 octets" in settings
    assert f"Sélection native des échanges | {HISTORY_CHAR_BUDGET:,}".replace(",", " ") in settings
    assert "Le projet est réglé pour un seul modèle" not in settings
    assert "simple changement de tag ne suffit pas" in settings


def test_active_evaluation_and_reception_guides_preserve_local_fleet() -> None:
    evaluation = (ROOT / "docs/EVALUATION_AGENTS.md").read_text(encoding="utf-8")
    reception = (ROOT / "docs/QUALIFICATION_FINALE_FEDORA.md").read_text(encoding="utf-8")
    assert "route cloud approuvée" not in evaluation
    assert "aucune route d’inférence cloud n’est autorisée" in evaluation
    assert "Qwen, Ornith et Gemma" in reception
    assert "8K, 16K puis 32K séparément pour Qwen, Ornith et Gemma" in reception
    assert "qualification des trois modèles actuels" in evaluation
