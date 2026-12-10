"""Diagram publication semantics (V26 status grammar, public/private views) and review signals."""
from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from clawfedora.agent_tools import diagram
from clawfedora.diagram_publication import private_markers, readability
from clawfedora.document_review import inspect_document
from clawfedora.drawio import inspect_diagram
from clawfedora.svg_review import main as svg_review_main
from clawfedora.svg_review import review

ROOT = Path(__file__).resolve().parents[1]
BASE = {"nodes": ["Navigateur", "Proxy", "Base"], "edges": [[0, 1], [1, 2]]}


def _root(result: dict[str, object]) -> ET.Element:
    root = ET.fromstring(str(result["drawio"])).find("diagram/mxGraphModel/root")
    assert root is not None
    return root


def test_validated_diagrams_use_plain_lines_and_the_corrected_v3_palette() -> None:
    result = diagram({**BASE, "node_types": ["person", "access", "database"],
                      "edge_types": ["application", "administration"],
                      "status_badge": "Conception validée · non déployée"})
    root = _root(result)
    proxy, base = root.find("mxCell[@id='n1']"), root.find("mxCell[@id='n2']")
    assert proxy is not None and base is not None
    assert "#2469FB" in proxy.get("style", "") and "#15803D" in base.get("style", "")
    drawio, svg = str(result["drawio"]), str(result["svg"])
    # A validated diagram is never drawn as a provisional sketch.
    assert "dashed" not in drawio and "stroke-dasharray" not in svg
    assert "pointillé" not in svg
    assert "Applicatif" in svg and "Administration et déploiement" in svg
    assert "Conception validée" in svg
    # Arrowheads match their flow colour; the font stack is declared, never embedded.
    assert 'id="arrow-2469fb"' in svg and 'id="arrow-0b7d73"' in svg
    assert "Inter, " in svg and "@font-face" not in svg


def test_corrected_palette_meets_the_measured_contrasts() -> None:
    from clawfedora.diagram_layouts import EDGE_TYPES, NODE_TYPES
    from clawfedora.editorial_identity import _contrast

    for kind, (_fill, stroke) in NODE_TYPES.items():
        floor = 4.3 if kind == "monitoring" else 4.5
        assert _contrast(stroke, "#FFFFFF") >= floor, kind
    for flow, stroke in EDGE_TYPES.items():
        assert _contrast(stroke, "#E8F0F8") >= 3.0, flow
    assert len(set(EDGE_TYPES.values())) == 4


def test_header_badge_and_note_are_editable_cells_not_components() -> None:
    result = diagram({**BASE, "title": "Vue globale",
                      "subtitle": "Ce qui s'exécute où, et qui parle à qui",
                      "status_badge": "Conception validée · non déployée",
                      "footnote": "Sources : décisions datées du projet. Aucun déploiement réel."})
    root = _root(result)
    ids = {cell.get("id") for cell in root.findall("mxCell[@vertex='1']")}
    assert {"annotation-subtitle", "annotation-status-badge", "annotation-footnote"} <= ids
    assert inspect_diagram(str(result["drawio"]))["status"] == "PASS"
    review = result["geometry_review"][0]  # type: ignore[index]
    assert review["node_overlaps"] == []
    svg = str(result["svg"])
    for text in ("Ce qui s'exécute où", "Conception validée", "Aucun déploiement réel"):
        assert text in svg
    assert ET.fromstring(svg).attrib["viewBox"].startswith("0 -70 ")


@pytest.mark.parametrize("label", ["srv-app 192.168.150.10", "Réseau 10.0.0.0/24",
                                   "essai.opsdesk.lan", "alertes@exemple.fr",
                                   "VM fd12:3456:789a::1"])
def test_public_view_refuses_private_information(label: str) -> None:
    with pytest.raises(ValueError, match="vue publique"):
        diagram({"audience": "public", "nodes": [label, "Base"], "edges": [[0, 1]]})
    private = diagram({"audience": "private", "nodes": [label, "Base"], "edges": [[0, 1]]})
    report = private["publication"][0]  # type: ignore[index]
    assert report["audience"] == "private" and report["private_markers"]


def test_private_information_in_edge_labels_and_views_is_checked_too() -> None:
    with pytest.raises(ValueError):
        diagram({**BASE, "audience": "public", "edge_labels": ["HTTPS 443", "172.16.4.2:5432"]})
    with pytest.raises(ValueError):
        diagram({**BASE, "views": [{"title": "Détail", "audience": "public",
                                    "nodes": ["db.internal", "API"], "edges": [[1, 0]]}]})


def test_undeclared_audience_and_unconfirmed_values_are_reported() -> None:
    undeclared = diagram({"nodes": ["srv.lan", "API"], "edges": [[0, 1]]})
    report = undeclared["publication"][0]  # type: ignore[index]
    assert report["audience"] == "NOT_DECLARED"
    assert report["private_markers"] == ["domaine_interne"] and report["signals"]
    public = diagram({**BASE, "audience": "public", "footnote": "Capacité : à confirmer"})
    assert public["publication"][0]["signals"]  # type: ignore[index]


@pytest.mark.parametrize("bad", [
    {"audience": "everyone"},
    {"subtitle": ""},
    {"status_badge": "x" * 61},
    {"footnote": "ligne\nretour"},
    {"node_types": ["access", "storage", "router"]},
])
def test_invalid_publication_fields_are_rejected(bad: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        diagram({**BASE, **bad})


def test_readability_follows_inherited_font_sizes_and_real_widths() -> None:
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1900 600">'
           '<g font-size="19px"><text x="0" y="20">Lisible en grand</text>'
           '<g style="font-size: 38px"><text x="0" y="80">Titre</text></g></g>'
           '<text x="0" y="120" font-size="12">  </text></svg>')
    report = readability(svg)
    assert report["text_count"] == 2 and report["min_font_in_svg"] == 19.0
    assert report["min_display_width_for_11px"] == 1100
    readme = report["supports"][0]
    assert readme["support"] == "github_readme" and readme["texts_below_11px"] == 1
    assert readme["min_text_px"] == 9.5
    small = readability('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 200">'
                        '<text font-size="13">Court</text></svg>')
    # A narrow SVG is not enlarged beyond its own width.
    assert small["supports"][0]["min_text_px"] == 13.0


def test_generated_views_report_their_readability() -> None:
    report = diagram(BASE)["publication"][0]  # type: ignore[index]
    assert report["readability"]["assessment"].startswith("TEXT_SIZE_SIGNALS_ONLY")
    assert [item["support"] for item in report["readability"]["supports"]] == [
        "github_readme", "notion", "telephone"]


def test_svg_review_cli_blocks_only_private_details_in_a_public_view(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    detailed = tmp_path / "detail.svg"
    detailed.write_text(
        '<?xml version="1.0"?><!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" '
        '"http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 900">'
        '<text font-size="10px">srv-app · 192.168.150.10</text>'
        '<text font-size="10px">Capacité : à confirmer</text></svg>', encoding="utf-8")
    assert svg_review_main([str(detailed), "--audience", "public"]) == 1
    assert "information privée" in capsys.readouterr().out
    assert svg_review_main([str(detailed), "--audience", "private"]) == 0
    hostile = tmp_path / "entites.svg"
    hostile.write_text('<!DOCTYPE svg [<!ENTITY x "y">]><svg>&x;</svg>', encoding="utf-8")
    assert svg_review_main([str(hostile)]) == 1


def test_svg_review_reports_file_hygiene() -> None:
    report = review('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 200">'
                    '<style>@font-face{font-family:X;src:url(data:font/woff;base64,AA)}</style>'
                    '<image href="https://exemple.org/logo.png"/><text>Texte</text></svg>')
    assert report["hygiene"]["embedded_font"] is True
    assert report["hygiene"]["external_references"] == 1
    assert report["hygiene"]["title_present"] is False
    assert len(report["signals"]) == 3


def test_published_repository_diagrams_carry_no_private_information() -> None:
    for path in sorted((ROOT / "docs").rglob("*.svg")):
        report = review(path.read_text(encoding="utf-8"), "public")
        assert report["blocking"] == [], path


def test_private_marker_detection_avoids_geometry_and_versions() -> None:
    assert private_markers("rx=10.38 · Ollama 0.40.19 · OpenClaw 2026.12.1") == []
    assert private_markers("port 18890 sur 127.0.0.1") == []
    assert private_markers("NAT 192.168.150.0/24") == ["adresse_ipv4_privee"]


def test_writing_signals_follow_the_v26_list_of_things_to_avoid() -> None:
    fence = "`" * 3
    content = "\n".join([
        "# Projet", "", "Cette section vous propose une solution robuste, fiable à 100 %.",
        "", "![](docs/a.png)", "", "[ici](docs/x.md)", "", fence, "ls", fence, "",
        fence + "bash", "$ ssh <hôte>", "cat <<FIN", "FIN", "ping VOTRE_IP", fence, "",
        "| Élément | Implémenté |", "", "Rédigé avec ChatGPT.",
    ])
    rules = [(item["rule"], item["line"])
             for item in inspect_document(content, "readme")["writing_signals"]]
    assert ("qualificatif_a_justifier", 3) in rules
    assert ("formule_de_remplissage", 3) in rules
    assert ("texte_alternatif_absent_ou_vague", 5) in rules
    assert ("lien_qui_ne_dit_pas_ou_il_mene", 7) in rules
    assert ("bloc_de_code_sans_langage", 9) in rules
    assert ("invite_dollar_dans_commande", 14) in rules
    assert ("valeur_a_remplacer_cachee", 14) in rules
    assert ("valeur_a_remplacer_cachee", 17) in rules
    assert ("valeur_a_remplacer_cachee", 15) not in rules
    assert ("statut_hors_vocabulaire", 20) in rules
    assert ("nom_d_outil_d_ia", 22) in rules
    course = inspect_document("# Fiche\n\nRésultat : NON EXÉCUTÉ\n", "course")
    assert course["writing_signals"][0]["rule"] == "vocabulaire_d_audit_dans_un_cours"
    clean = inspect_document("# Restaurer la base\n\nLe service garde ses données.\n", "procedure")
    assert clean["writing_signals"] == []


def test_v26_readme_and_course_sections_are_located() -> None:
    readme = inspect_document(
        "# Projet\n\n## Mon rôle dans ce projet\n\n## Pourquoi ces choix\n\n"
        "## Contribuer ou reprendre le projet\n\n## Licence et provenance\n", "readme")
    found = {item["id"] for item in readme["indicators"] if item["state"] == "SIGNAL_FOUND"}
    assert {"role", "choices", "contribution", "provenance"} <= found
    course = inspect_document(
        "# Fiche\n\n## 1. Le problème\n\n## 8. Ce que tu dois savoir expliquer\n\n"
        "## 9. Et ailleurs ?\n", "course")
    found = {item["id"] for item in course["indicators"] if item["state"] == "SIGNAL_FOUND"}
    assert {"problem", "explain", "transfer"} <= found


def test_toolkit_schema_exposes_the_publication_fields() -> None:
    source = (ROOT / "plugins/clawfedora-toolkit/index.mjs").read_text(encoding="utf-8")
    for field in ("audience", "subtitle", "status_badge", "footnote", '"access"', '"storage"'):
        assert field in source
    assert "node_status" not in source and "planned" not in source
