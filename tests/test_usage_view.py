"""The shared progress view and next-step hint, as read by the chat and the dashboard."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from test_chat_projects import ask
from test_chat_projects import chat as chat
from test_daily_worker import planned as planned

from clawfedora.chat_gateway import MODEL_IDS
from clawfedora.project_common import read_json, write_json
from clawfedora.project_control import request_pause, write_progress
from clawfedora.project_worker import worker_lock
from clawfedora.usage_view import activity, project_hint


def test_activity_uses_the_lock_and_recorded_time_without_a_percentage(chat: Any) -> None:
    _, _, runtime, project = chat
    with worker_lock(runtime):
        write_progress(runtime, project, "running", role="ingenieur-devops", session="private-run")
        path = runtime / "state/worker-status.json"
        record = read_json(path)
        record["started_at"] = (datetime.now(UTC) - timedelta(seconds=65)).isoformat()
        write_json(path, record)
        view = activity(runtime)
        assert view["active"] and view["project_id"] == project.name
        assert 65 <= view["elapsed_seconds"] <= 70
        assert "1 min" in view["elapsed_label"]
        assert "Rédaction" in view["label"]
        assert "private-run" not in json.dumps(view) and "%" not in json.dumps(view)
    view = activity(runtime)
    assert not view["active"] and "interrompu" in view["label"]
    assert view["elapsed_seconds"] is None and view["project_id"] == ""


@pytest.mark.parametrize("stamp", ["broken", "2026-01-01", "2999-01-01T00:00:00+00:00"])
def test_activity_does_not_invent_an_elapsed_time(chat: Any, stamp: str) -> None:
    _, _, runtime, project = chat
    with worker_lock(runtime):
        write_progress(runtime, project, "chat")
        path = runtime / "state/worker-status.json"
        write_json(path, {**read_json(path), "started_at": stamp})
        assert activity(runtime)["elapsed_seconds"] is None


def test_pause_and_guided_steps_have_the_same_guidance_as_the_chat(chat: Any) -> None:
    server, _, runtime, project = chat
    request_pause(runtime, project)
    hint = project_hint(runtime, project)
    assert "pause" in hint
    _, response = ask(
        server, MODEL_IDS[0], ("assistant", "📁 Projet : " + project.name), ("user", "!etat")
    )
    assert hint in response


@pytest.mark.parametrize(
    "state, expected",
    [
        ("AWAITING_PRACTICE", "Complétez l’étape guidée"),
        ("AWAITING_FEEDBACK", "demandez le retour"),
    ],
)
def test_guidance_prioritizes_the_human_learning_step(chat: Any, state: str, expected: str) -> None:
    server, runner, runtime, project = chat
    path = project / "context/learning/tasks/design-choice.json"
    write_json(path, {"status": state})
    hint = project_hint(runtime, project)
    assert expected in hint
    assert runner.calls == []
