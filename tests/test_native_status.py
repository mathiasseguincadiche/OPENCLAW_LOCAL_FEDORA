"""G05-T4b: ``/etat`` says what was read, and nothing it did not read (U12)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from clawfedora import native_status, session_projects
from clawfedora.core_config import root_contract
from clawfedora.native_missions import _folder, _record
from clawfedora.project_intake import create_project
from clawfedora.project_worker import worker_lock

ROOT = Path(__file__).resolve().parents[1]
VERSION = root_contract(ROOT, "runtime_versions.yaml")["ollama"]["version"]


@pytest.fixture
def answers(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    known: dict[str, Any] = {"/api/version": {"version": VERSION}, "/api/ps": {"models": []}}

    def request(url: str, **_: Any) -> Any:
        found = known[url.removeprefix("http://127.0.0.1:11434")]
        if isinstance(found, Exception):
            raise found
        return found

    monkeypatch.setattr(native_status.ollama_api, "request_json", request)
    monkeypatch.setattr(native_status, "_listening", lambda _: True)
    monkeypatch.setattr(native_status, "check_routing", lambda _: None)
    monkeypatch.setattr(native_status, "native_checks", lambda *_: None)
    return known


@pytest.fixture
def runtime(tmp_path: Path) -> Path:
    (tmp_path / "runtime/state").mkdir(parents=True, mode=0o700)
    return tmp_path / "runtime"


def ask(runtime: Path, args: str = "") -> str:
    return str(session_projects.handle(runtime, ROOT, {
        "op": "etat", "agent": "chef-operations", "session_key": "agent:chef-operations:s1",
        "session_id": "session-0001", "args": args})["text"])


def test_a_quiet_workshop(runtime: Path, answers: dict[str, Any]) -> None:
    text = ask(runtime)
    for words in ("à l'écoute", f"version {VERSION}.", "**Modèle chargé** : aucun", "conformes",
                  "profil quotidien", "**Travail en cours** : aucun.", "Connectée",
                  "**Sauvegarde** : aucune"):
        assert words in text
    assert "Derniers traitements" not in text
    with pytest.raises(ValueError, match="ne prend pas d'argument"):
        ask(runtime, "x")


def test_what_does_not_answer_is_said(
    runtime: Path, answers: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    answers["/api/version"] = ConnectionRefusedError()
    monkeypatch.setattr(native_status, "_listening", lambda _: False)

    def refuse(*_: Any) -> None:
        raise ValueError("modèle requis absent: <b>x</b>")

    monkeypatch.setattr(native_status, "native_checks", refuse)
    (runtime / "state/gaming-mode").touch()
    text = ask(runtime)
    assert "**Porte d'inférence** : ne répond pas" in text
    assert "**Ollama** : ne répond pas" in text and "Modèle chargé" not in text
    assert "**Une question serait refusée** : modèle requis absent: \\<b\\>x" in text
    assert "mode jeu" in text


@pytest.mark.parametrize("answer", [{}, {"models": None}, ValueError("x")])
def test_an_unreadable_answer_is_not_an_empty_one(
    runtime: Path, answers: dict[str, Any], answer: Any,
) -> None:
    answers["/api/ps"] = answer
    assert "aucun, il le sera" not in ask(runtime)


@pytest.mark.parametrize(("item", "shown"), [
    ({"name": "m", "size": 200, "size_vram": 200}, "m, 100% en mémoire vidéo"),
    ({"name": "m", "size": 200, "size_vram": 50}, "m, 25% en mémoire vidéo"),
    ({"name": "m", "size": 0, "size_vram": 5}, "part en mémoire vidéo inconnue"),
    ({"name": "m"}, "part en mémoire vidéo inconnue"), ("?", "inconnue")])
def test_the_part_on_the_card(
    runtime: Path, answers: dict[str, Any], item: Any, shown: str,
) -> None:
    answers["/api/ps"] = {"models": [item]}
    answers["/api/version"] = {"version": "0.0.1"}
    text = ask(runtime)
    assert shown in text and f"0.0.1 (attendue : {VERSION})" in text


def test_work_and_uncertain_end(runtime: Path, answers: dict[str, Any]) -> None:
    with worker_lock(runtime):
        assert "Une seule génération à la fois" in ask(runtime)
    folder = runtime / "state/admission"
    folder.mkdir(mode=0o700)
    record = folder / f"inflight-{'a' * 32}.json"
    record.write_text(json.dumps({"v": 1}))
    record.chmod(0o600)
    assert "pas de fin attestée" in ask(runtime)
    assert record.exists()  # told, never settled here


def test_last_jobs_are_those_of_the_same_project(
    runtime: Path, answers: dict[str, Any],
) -> None:
    project = create_project(ROOT, runtime, "alpha", "Projet alpha")
    created = json.loads((project / "project.json").read_text())["created_at"]
    folder = _folder(runtime)
    for name, born in (("alpha", created), ("disparu", created)):
        _record(folder, name, created_at=born, run="0" * 32, job="plan", status="failed",
                detail="[x](http://x.invalid)")
    text = ask(runtime)
    assert "`alpha` · Traitement : **rédaction du plan en échec**" in text
    assert "disparu" not in text and "](http" not in text
    _record(folder, "alpha", created_at="1999-01-01T00:00:00+00:00", run="0" * 32, job="plan",
            status="failed", detail="")
    assert "Derniers traitements" not in ask(runtime)


def test_the_last_backup_is_dated_not_vouched_for(
    runtime: Path, answers: dict[str, Any], tmp_path: Path,
) -> None:
    folder = runtime / "backups"
    folder.mkdir()
    (tmp_path / "other").touch()
    for stamp in ("20261201T101500000000Z", "20261224T063000000000Z"):
        (folder / f"openclaw-local-fedora-{stamp}.tar.gz").touch()
    (folder / "openclaw-local-fedora-20270101T000000000000Z.tar.gz.partial").touch()
    (folder / "openclaw-local-fedora-20270102T000000000000Z.tar.gz").symlink_to(tmp_path / "other")
    text = ask(runtime)
    assert "2026-12-24 à 06:30 UTC" in text and "pas vérifiée ici" in text
