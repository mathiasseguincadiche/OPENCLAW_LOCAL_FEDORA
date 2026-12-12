"""R03 distinguishes outline defects from legitimate navigation choices."""
from clawfedora.document_headings import heading_review
from clawfedora.document_review import inspect_document


def test_setext_and_atx_outline_ignore_code_quotes_and_html() -> None:
    content = (
        "Projet Atlas\n===========\n\n"
        "## Prérequis\n\nTexte.\n\n"
        "~~~md\n# Faux titre\n~~~\n\n"
        "> ## Citation\n\n"
        "<!--\n## Commentaire\n-->\n\n"
        "### Vérification\n\nTexte."
    )
    report = heading_review(content)
    assert report["heading_count"] == 3
    assert report["main_heading_count"] == 1
    assert [item["level"] for item in report["outline"]] == [1, 2, 3]
    assert not report["signals"]
    result = inspect_document(content, "procedure")
    assert result["heading_review"] == report
    assert result["editorial_score"] is None


def test_repetition_in_distinct_branches_is_not_a_sibling_duplicate() -> None:
    content = (
        "# Projet\n\n## VM A\n\n### Vérification\n\nTexte.\n\n"
        "## VM B\n\n### Vérification\n\nTexte.\n\n"
        "### **Vérification**\n\nTexte."
    )
    report = heading_review(content)
    repeated = [item for item in report["signals"]
                if item["rule"] == "repeated_sibling_heading"]
    assert repeated == [{"rule": "repeated_sibling_heading", "line": 15, "related_line": 11}]
    assert not any(item["rule"] == "heading_without_following_content"
                   for item in report["signals"])


def test_located_signals_do_not_automatically_reject_titles() -> None:
    content = "## Introduction\n\nTexte.\n\n#### " + "X" * 101 + "\n\n## Limites\n"
    report = heading_review(content)
    assert {(item["rule"], item["line"]) for item in report["signals"]} == {
        ("first_heading_not_h1", 1), ("generic_heading_to_review", 1),
        ("heading_depth_jump", 5), ("long_heading_to_review", 5),
        ("heading_without_following_content", 5), ("heading_without_following_content", 7),
    }
    assert report["assessment"] == "HEADING_SIGNALS_ONLY_NO_EDITORIAL_VERDICT"


def test_bounded_report_and_no_title_text_echo() -> None:
    report = heading_review("# Projet\n\n" + "## Introduction\n\n" * 100)
    assert report["heading_count"] == 101
    assert len(report["outline"]) == 80
    assert len(report["signals"]) == 40
    assert report["signal_count"] > 40 and report["truncated"]
    assert "Introduction" not in str(report)
