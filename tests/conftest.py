"""JUnit files say which commit they were played on, and what was planned (CA-610-02)."""
from __future__ import annotations

import json
import sys
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/validation"))
import g11_provenance  # noqa: E402

sys.path.pop(0)


@pytest.fixture(scope="session", autouse=True)
def provenance(request: pytest.FixtureRequest,
               record_testsuite_property: Callable[[str, object], None]) -> Iterator[None]:
    options = request.config.option
    if not getattr(options, "xmlpath", None):
        yield
        return
    before = g11_provenance.etat()
    planned = Counter(f"{item.path.stem}::{getattr(item, 'originalname', None) or item.name}"
                      for item in request.session.items)
    # A choice of variants would let a test look whole while a part of it was never asked for.
    chosen = bool(options.keyword or options.markexpr or getattr(options, "lf", False)
                  or getattr(options, "deselect", None)
                  or any("::" in str(word) for word in request.config.args))
    yield
    record_testsuite_property("g11_provenance", json.dumps(g11_provenance.sceau(before)))
    record_testsuite_property("g11_selection", "partielle" if chosen else "complete")
    record_testsuite_property("g11_prevus", json.dumps(planned, sort_keys=True))
