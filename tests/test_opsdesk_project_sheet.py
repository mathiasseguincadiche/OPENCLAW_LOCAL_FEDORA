from __future__ import annotations

from pathlib import Path

from clawfedora.public_boundary import public_text_problems

ROOT = Path(__file__).resolve().parents[1]
SHEET = ROOT / "docs/projets/OPSDESK_FICHE_PROJET.md"


def test_opsdesk_sheet_is_public_safe_and_follows_the_template() -> None:
    text = SHEET.read_text(encoding="utf-8")
    assert public_text_problems(text) == []
    template = (ROOT / "templates/projet/fiche-projet.md").read_text(encoding="utf-8")
    for heading in (line for line in template.splitlines() if line.startswith("## ")):
        assert heading in text, heading


def test_opsdesk_sheet_carries_the_rules_agents_must_keep() -> None:
    text = SHEET.read_text(encoding="utf-8")
    for rule in ("trois VM seulement", "Pas de corrigé dans les fiches",
                 "Guider sans faire l'exercice à ma place",
                 "Mathias SEGUIN-CADICHE — DevOps / InfraOps", "Notion (privé)"):
        assert rule in text
    assert "notion.so" not in text and "app.notion.com" not in text
