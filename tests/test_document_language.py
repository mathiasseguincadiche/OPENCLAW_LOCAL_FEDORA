"""R11: bounded prose signals and explicit false-positive exclusions."""
from clawfedora.document_language import language_review
from clawfedora.document_review import inspect_document


def test_language_signals_are_located_and_do_not_copy_prose() -> None:
    content = (
        "# Guide\n\nLe service service répond en temps voulu.\n\n"
        + " ".join(["mot"] * 43) + ".\n"
    )
    result = language_review(content)
    assert result["paragraphs_examined"] == 2
    assert {row["rule"] for row in result["signals"]} == {
        "adjacent_word_repetition_to_review", "imprecise_expression_to_review",
        "long_sentence_to_review",
    }
    assert result["signals"][0]["start_line"] == 3
    assert "en temps voulu" not in str(result)
    review = inspect_document(content, "procedure")
    assert review["language_review"] == result
    assert review["editorial_score"] is None


def test_language_review_excludes_technical_and_quoted_material() -> None:
    content = """
# Guide

> service service en temps voulu.

- service service en temps voulu.

| Colonne |
| --- |
| service service |

~~~bash
echo service service
~~~

Lire \x60service service\x60 en temps voulu.

Le fichier /etc/service service est traité en temps voulu.

« service service en temps voulu. »

[service service](https://example.invalid)

L'adresse est 192.0.2.1 en temps voulu.

Le terme service est répété dans une autre phrase. Le service reste utile.
"""
    result = language_review(content)
    assert result["signal_count"] == 0
    assert result["paragraphs_examined"] == 1
    assert result["paragraphs_skipped"] == 5


def test_language_detail_is_bounded_without_hiding_total() -> None:
    result = language_review(("Le service service répond en temps voulu.\n\n") * 20)
    assert result["signal_count"] == 40
    assert len(result["signals"]) == 16
    assert result["truncated"] is True
