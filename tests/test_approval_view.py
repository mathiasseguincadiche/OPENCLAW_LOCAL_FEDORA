"""CA-581-05: cutting a long content always ends, loses nothing and breaks no escape."""

from __future__ import annotations

import random
import re
import signal
from collections.abc import Iterator
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest
from test_native_mission_integrity import create, draft, everything, plan, status
from test_native_missions import runtime as runtime

from clawfedora import approval_view as view

PAGE = view.PAGE_CHARS
SUITE = view.CUT
# An escaped character, a named one or an ordinary one: never half of the first two.
WHOLE = re.compile(r"(?:\\[^\n]|⟨[^⟨⟩]*⟩|[^\\⟨])*", re.DOTALL)


@pytest.fixture(autouse=True)
def bounded() -> Iterator[None]:
    """A cut that no longer advances fails here instead of filling the memory."""
    def stop(*_args: Any) -> None:
        raise TimeoutError("le découpage n'avance plus")

    previous = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, 5)
    yield
    signal.setitimer(signal.ITIMER_REAL, 0)
    signal.signal(signal.SIGALRM, previous)


def check(row: str) -> list[str]:
    parts = view._split(row)
    assert parts[0] + "".join(part.removeprefix(SUITE).removeprefix(
        " " if before.endswith(" ") else "") for before, part in pairwise(parts)) == row
    assert all(part.startswith(SUITE) and len(part) > len(SUITE) for part in parts[1:])
    assert all(len(part) <= PAGE and WHOLE.fullmatch(part) for part in parts)
    assert len(parts) <= len(row) // (PAGE // 2 - 2 * len(SUITE)) + 1  # bounded
    return parts


@pytest.mark.parametrize("text", [
    "\\", "*", "\\*", "_", "a\\", "\u200b", "\\\u200b", "\n", "⟨", "é", "mot ", "* ", "a b\\\\ "])
def test_a_long_repeated_text_is_cut_and_kept(text: str) -> None:
    for prefix in ("", "- **Titre** : "):
        assert len(check(prefix + view.exact(text * 20_000))) > 1


@pytest.mark.parametrize("text", ["\\", "*", "\u200b", "\U0010ffff", "a"])
def test_every_position_around_the_page_limit(text: str) -> None:
    shown = view.exact(text * PAGE)
    for shift in range(24):
        check("x" * shift + shown)
        size = PAGE - 12 + shift
        check("x" * (size - 2 * (size // 2)) + r"\*" * (size // 2))
    for size, parts in ((PAGE, 1), (PAGE + 1, 2)):
        assert len(check("x" * size)) == parts


def test_mixed_texts() -> None:
    source = random.Random(581)
    for _ in range(60):
        runs = (source.choice("\\\\\\**_a é\u200b\n⟨⟩") * source.choice((1, 2, 3, 700, 4000))
                for _ in range(12))
        check("- " + view.exact("".join(runs)))


def test_all_the_pages_open_and_give_the_whole_text() -> None:
    row = "- " + view.exact("\\" * 9_001 + "*" * 9_001)
    args, shown, last = "", "", False
    for _ in range(20):
        text, last = view.page([row], "empreinte", args, "valider")
        found = re.search(r"\n\nLa suite : `!valider (\d+ [0-9A-F]{6})`.*$", text)
        assert (found is None) == last
        shown += re.sub(r"^\*Page \d+ sur \d+\*\n\n", "", text[:found.start()] if found else text)
        if found is None:
            break
        args = found.group(1)
    assert last and re.sub(f"{SUITE} ?", "", shown) == row


def test_an_escaped_plan_reaches_its_code(runtime: Path) -> None:
    project = create(runtime)
    status(project, "ANALYZED")
    draft(project, "plan", plan(objective="\\" * 9_000 + " FIN-OBJECTIF"))
    text = everything(runtime)
    assert text.count("\\\\") == 9_000 and "FIN-OBJECTIF" in text
    assert text.index("FIN-OBJECTIF") < text.index("/approuver plan")
