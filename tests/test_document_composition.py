"""Composition inventory distinguishes actual Markdown blocks from their examples."""
from clawfedora.document_composition import composition_review
from clawfedora.document_review import inspect_document


def test_composition_inventory() -> None:
    content = (
        "# Exemple\n\nUne explication.\n\n"
        "- Objet\n  - Détail imbriqué\n\n"
        "1. Action\n2. Vérification\n\n"
        "| Objet | État |\n| --- | --- |\n| A | B |\n\n"
        "> Citation\n\n"
        "![Figure](schema.svg)\n\n"
        "~~~markdown\n- faux item\n![faux](faux.svg)\n~~~\n"
    )
    result = composition_review(content)
    assert result["counts"] == {
        "paragraph": 1, "bullet_list": 1, "ordered_list": 1, "table": 1,
        "quotation": 1, "paragraph_with_image": 1, "fenced_code": 1,
    }
    assert result["block_count"] == 7
    assert result["blocks"][0] == {"kind": "paragraph", "start_line": 3, "end_line": 3}
    assert inspect_document(content, "course")["composition_review"] == result
    assert "schema.svg" not in str(result)


def test_composition_is_bounded() -> None:
    result = composition_review("Un paragraphe.\n\n" * 100)
    assert result["block_count"] == 100
    assert len(result["blocks"]) == 80
    assert result["truncated"] is True
