"""Keep the programme's acceptance gates navigable and acyclic."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROGRAMME = ROOT / "docs/PROGRAMME_CLAWFEDORA_EXCELLENCE.md"


def test_programme_has_a_complete_ordered_dependency_graph() -> None:
    content = PROGRAMME.read_text(encoding="utf-8")
    rows = re.findall(
        r"^\| (E\d{2}) \| [^|]+ \| ([^|]+) \| ([^|]+) \| ([^|]+) \|$",
        content, re.M,
    )
    expected = [f"E{number:02d}" for number in range(14)]
    assert [row[0] for row in rows] == expected
    seen: set[str] = set()
    for phase, dependencies, progress, control in rows:
        deps = set(re.findall(r"E\d{2}", dependencies))
        assert deps <= seen, phase
        if phase != "E00":
            assert deps, phase
        else:
            assert dependencies.strip() == "—"
        if phase == "E13":
            assert deps == seen
        assert progress.strip() in {"Prévu", "En cours", "Réalisé", "Abandonné"}
        assert control.strip() in {"Non vérifié", "Vérifié", "Échec constaté"}
        if control.strip() == "Vérifié":
            assert progress.strip() == "Réalisé"
        seen.add(phase)
    assert re.findall(r"^### (E\d{2}) —", content, re.M) == expected
    assert content.count("**Gate :**") == len(expected)


def test_programme_is_linked_and_does_not_replace_native_reception() -> None:
    for name in ("README.md", "STATUS.md", "docs/README.md"):
        assert PROGRAMME.name in (ROOT / name).read_text(encoding="utf-8")
    content = PROGRAMME.read_text(encoding="utf-8")
    for reference in (
        "RECETTE_GLOBALE.md",
        "EXCELLENCE_NATIVE_QUALIFICATION.md",
        "EXCELLENCE_EDITORIALE.md",
        "NOT_END_TO_END_QUALIFIED",
        "Aucune moyenne",
        "aucune route d'inférence cloud",
    ):
        assert reference in content
