"""R04 signals are localized and exclude complex or protected blocks."""
from clawfedora.document_paragraphs import paragraph_review
from clawfedora.document_review import inspect_document

A = "Dans ce scénario le service répond à une demande de test."
B = "Dans ce scénario le service doit attendre la réponse du proxy."


def test_repeated_openings_and_paragraphs_are_located() -> None:
    text = f"# Projet\n\n{A}\n\n{B}\n\n{A}\n"
    report = paragraph_review(text)
    assert report["paragraphs_examined"] == 3
    assert report["signals"] == [
        {"rule": "repeated_adjacent_opening_to_review", "start_line": 5, "end_line": 5,
         "related_line": 3},
        {"rule": "repeated_paragraph_to_review", "start_line": 7, "end_line": 7,
         "related_line": 3},
        {"rule": "repeated_adjacent_opening_to_review", "start_line": 7, "end_line": 7,
         "related_line": 5},
    ]
    reviewed = inspect_document(text, "course")
    assert reviewed["paragraph_review"] == report
    assert reviewed["editorial_score"] is None


def test_ignore_protected_blocks_and_separated_openings() -> None:
    text = (
        f"{A}\n\n## Autre\n\n{B}\n\n"
        f"> {A}\n\n~~~text\n{A}\n~~~\n\n"
        f"- {A}\n\n{A} `systemctl`\n\n"
        f"{A} [source](https://example.invalid)\n\n"
        f"« {A} »\n\n{A} https://example.invalid\n"
    )
    report = paragraph_review(text)
    assert report["paragraphs_examined"] == 2
    assert report["paragraphs_skipped"] == 4
    assert not report["signals"]


def test_long_paragraph_signal_and_output_budget() -> None:
    text = " ".join(["mot"] * 121)
    report = paragraph_review(text)
    assert report["signals"][0]["rule"] == "long_paragraph_to_review"
    many = paragraph_review("\n\n".join([A] * 60))
    assert many["signal_count"] == 59
    assert len(many["signals"]) == 40 and many["truncated"]
    assert A not in str(many)
