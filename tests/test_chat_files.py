"""The local fallback import folder of a project (`!importer`)."""

from __future__ import annotations

from pathlib import Path

from clawfedora import chat_files
from clawfedora.project_intake import create_project

ROOT = Path(__file__).resolve().parents[1]


def test_fallback_inbox_is_consumed_after_success(tmp_path: Path) -> None:
    runtime = tmp_path / "runtime"
    brief = tmp_path / "brief.md"
    brief.write_text("objectif", encoding="utf-8")
    project = create_project(ROOT, runtime, "fallback-project", "Fallback", intake_items=[brief])
    inbox = runtime / "state/chat-import/inbox/fallback-project"
    inbox.mkdir(parents=True)
    (inbox / "source.txt").write_text("source locale", encoding="utf-8")
    assert chat_files.import_inbox(ROOT, runtime, project) == ["source.txt"]
    assert not list(inbox.iterdir())
    assert (project / "intake/source.txt").read_text() == "source locale"
