"""Persistent project queue (#124): four projects, one GPU worker, idempotent controls."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from clawfedora import project_queue as pq
from clawfedora.project_control import is_paused
from clawfedora.project_intake import create_project
from clawfedora.project_worker import worker_lock

ROOT = Path(__file__).resolve().parents[1]
IDS = ["projet-a", "projet-b", "projet-c", "projet-d", "projet-e"]
STATUS: dict[str, str] = {}


@pytest.fixture()
def runtime(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    runtime = tmp_path / "runtime"
    request = tmp_path / "request.md"
    request.write_text("Produire une note.", encoding="utf-8")
    for ident in IDS:
        project = create_project(ROOT, runtime, ident, ident, intake_items=[request])
        # Planning is covered elsewhere; the queue only needs an approved plan's status.
        manifest = json.loads((project / "project.json").read_text())
        manifest["status"] = "ASSIGNED"
        (project / "project.json").write_text(json.dumps(manifest))
    STATUS.clear()
    STATUS.update(dict.fromkeys(IDS, "ASSIGNED"))
    monkeypatch.setattr(pq, "current_status", lambda project: STATUS[project.name])
    return runtime


def ids(view: dict) -> list[tuple[str, str]]:
    return [(e["project_id"], e["state"]) for e in view["entries"]]


def test_fifo_is_bounded_persistent_and_idempotent(runtime: Path) -> None:
    for ident in IDS[:4]:
        pq.enqueue(runtime, ident)
    assert ids(pq.enqueue(runtime, "projet-a"))[0] == ("projet-a", "QUEUED")
    with pytest.raises(ValueError, match="quatre projets"):
        pq.enqueue(runtime, "projet-e")
    data = json.loads(pq.queue_path(runtime).read_text())
    assert [e["project_id"] for e in data["entries"]] == IDS[:4]
    pq.pause(runtime, "projet-b")
    pq.pause(runtime, "projet-b")
    assert is_paused(runtime, runtime / "projects/projet-b")
    assert ids(pq.list_queue(runtime))[1] == ("projet-b", "PAUSED")
    pq.resume(runtime, "projet-b")
    assert ids(pq.resume(runtime, "projet-b"))[1] == ("projet-b", "QUEUED")
    pq.cancel(runtime, "projet-c")
    assert [e[0] for e in ids(pq.cancel(runtime, "projet-c"))] == ["projet-a", "projet-b", "projet-d"]
    assert (runtime / "projects/projet-c/project.json").is_file()
    pq.enqueue(runtime, "projet-e")


def test_unplanned_project_is_refused(runtime: Path) -> None:
    STATUS["projet-a"] = "INTAKE"
    with pytest.raises(ValueError, match="ASSIGNED ou IN_PROGRESS"):
        pq.enqueue(runtime, "projet-a")


def test_single_worker_serves_head_then_rotates(runtime: Path) -> None:
    for ident in IDS[:4]:
        pq.enqueue(runtime, ident)
    pq.pause(runtime, "projet-a")
    calls: list[str] = []

    def runner(_repo: Path, rt: Path, project: Path) -> list[dict]:
        # The queue releases its probe before the worker takes the real lock.
        with worker_lock(rt):
            calls.append(project.name)
        return [{"task_id": "t1", "status": "PASS"}]

    plan = pq.run_next(ROOT, runtime)
    assert plan["result"] == "PLAN" and plan["project_id"] == "projet-b" and not calls
    done = pq.run_next(ROOT, runtime, apply=True, runner=runner)
    assert done["result"] == "ROTATED" and calls == ["projet-b"]
    assert [e[0] for e in ids(done)] == ["projet-a", "projet-c", "projet-d", "projet-b"]
    STATUS["projet-c"] = "DELIVERED"
    removed = pq.run_next(ROOT, runtime, apply=True, runner=runner)
    assert removed["result"] == "REMOVED" and calls == ["projet-b"]


def test_busy_worker_leaves_queue_untouched(runtime: Path) -> None:
    pq.enqueue(runtime, "projet-a")
    with worker_lock(runtime):
        result = pq.run_next(ROOT, runtime, apply=True, runner=pytest.fail)
    assert result["result"] == "BUSY"
    assert ids(result) == [("projet-a", "QUEUED")]


def test_crash_while_running_is_recovered(runtime: Path) -> None:
    pq.enqueue(runtime, "projet-a")

    def crash(*_args) -> list[dict]:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        pq.run_next(ROOT, runtime, apply=True, runner=crash)
    assert ids(pq.list_queue(runtime)) == [("projet-a", "RUNNING")]
    before = pq.queue_path(runtime).read_bytes()
    plan = pq.run_next(ROOT, runtime)
    assert plan["result"] == "PLAN"
    assert plan["entries"][0]["reason"].startswith("passage interrompu")
    assert pq.queue_path(runtime).read_bytes() == before
    assert ids(pq.list_queue(runtime)) == [("projet-a", "RUNNING")]
    result = pq.run_next(ROOT, runtime, apply=True, runner=lambda *_args: [])
    assert result["result"] == "ROTATED"
    assert ids(pq.list_queue(runtime)) == [("projet-a", "QUEUED")]


def test_pause_during_pass_is_kept(runtime: Path) -> None:
    pq.enqueue(runtime, "projet-a")
    pq.enqueue(runtime, "projet-b")

    def runner(_repo: Path, rt: Path, project: Path) -> list[dict]:
        pq.pause(rt, project.name)
        return [{"task_id": "t1", "status": "PASS"}]

    result = pq.run_next(ROOT, runtime, apply=True, runner=runner)
    assert result["result"] == "PAUSED"
    assert ids(result) == [("projet-b", "QUEUED"), ("projet-a", "PAUSED")]


def test_cancel_during_pass(runtime: Path) -> None:
    pq.enqueue(runtime, "projet-a")

    def runner(_repo: Path, rt: Path, project: Path) -> list[dict]:
        pq.cancel(rt, project.name)
        assert is_paused(rt, project)
        return []

    assert pq.run_next(ROOT, runtime, apply=True, runner=runner)["result"] == (
        "CANCELLED"
    )


def test_corrupt_queue_is_refused(runtime: Path) -> None:
    pq.queue_path(runtime).parent.mkdir(parents=True, exist_ok=True)
    pq.queue_path(runtime).write_text(json.dumps({"schema_version": 1, "entries": [
        {"project_id": "projet-a", "state": "QUEUED"},
        {"project_id": "projet-a", "state": "QUEUED"},
    ]}))
    with pytest.raises(ValueError, match="dupliquée"):
        pq.list_queue(runtime)


def test_cli_queue_actions(runtime: Path, monkeypatch: pytest.MonkeyPatch,
                           capsys: pytest.CaptureFixture[str]) -> None:
    from clawfedora import cli, project_cli

    monkeypatch.setattr(project_cli, "require_storage", lambda *_args: None)
    base = ["--root", str(ROOT), "project", "queue", "--runtime-root", str(runtime)]
    assert cli.main([*base, "--action", "add", "--project-id", "projet-a"]) == 0
    assert cli.main([*base, "--action", "pause"]) == 2
    capsys.readouterr()
    assert cli.main(base) == 0
    assert json.loads(capsys.readouterr().out)["entries"][0]["project_id"] == "projet-a"


def test_preview_does_not_remove_finished_project(runtime: Path) -> None:
    pq.enqueue(runtime, "projet-a")
    pq.enqueue(runtime, "projet-b")
    STATUS["projet-a"] = "COMPLETE"
    before = pq.queue_path(runtime).read_bytes()
    plan = pq.run_next(ROOT, runtime, runner=pytest.fail)
    assert plan["result"] == "PLAN_REMOVE"
    assert plan["project_id"] == "projet-a"
    assert pq.queue_path(runtime).read_bytes() == before
    assert ids(pq.list_queue(runtime)) == [
        ("projet-a", "QUEUED"), ("projet-b", "QUEUED"),
    ]
    removed = pq.run_next(ROOT, runtime, apply=True, runner=pytest.fail)
    assert removed["result"] == "REMOVED"
    assert ids(pq.list_queue(runtime)) == [("projet-b", "QUEUED")]
