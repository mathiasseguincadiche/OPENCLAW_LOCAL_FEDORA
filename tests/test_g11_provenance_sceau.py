"""Petit module joué par ``test_g11_releve`` pour lire le sceau écrit par pytest."""
from __future__ import annotations

import pytest


@pytest.mark.parametrize("variante", ["a", "b"])
def test_deux_variantes(variante: str) -> None:
    assert variante in "ab"


def test_scenarios() -> None:
    assert True
