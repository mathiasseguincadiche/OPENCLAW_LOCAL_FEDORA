from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from clawfedora import desktop_native_capture as capture
from clawfedora import observation_vision as vision
from clawfedora.notion_write import _digest

ROOT = Path(__file__).resolve().parents[1]


def _fixture(tmp_path: Path) -> tuple[Path, str]:
    directory = tmp_path / "wayland-frame-test"
    directory.mkdir(mode=0o700)
    output = io.BytesIO()
    Image.new("RGB", (640, 480), "white").save(output, format="PNG")
    raw = output.getvalue()
    path = directory / "window.png"
    path.write_bytes(raw)
    path.chmod(0o600)
    body = {
        "schema": 1, "scope": "NATIVE_WAYLAND_WINDOW", "status": "CAPTURED",
        "qualification": "PENDING", "classification": "private_local_only",
        "source_type": "WINDOW", "logical_size": [640, 480],
        "capture": capture._validate_png(raw), "input": False, "remote_write": False,
    }
    digest = _digest(body)
    receipt = directory / "receipt.json"
    receipt.write_text(json.dumps({**body, "receipt_sha256": digest}))
    receipt.chmod(0o600)
    return directory, digest


def test_vision_preview_is_offline_and_rejects_tampering(tmp_path: Path) -> None:
    directory, digest = _fixture(tmp_path)
    plan = vision.preview(directory, "wayland", digest)
    assert plan["model_alias"] == "qwen-max" and plan["execution_authorized"] is False
    assert len(plan["frames"]) == 1
    with pytest.raises(ValueError):
        vision.preview(directory, "wayland-click", digest)
    (directory / "window.png").chmod(0o644)
    with pytest.raises(ValueError, match="privée"):
        vision.preview(directory, "wayland", digest)


def test_vision_requires_exact_approval_and_stays_local(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    directory, digest = _fixture(tmp_path)
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    plan = vision.preview(directory, "wayland", digest)
    identity = {"alias": "qwen-max", "runtime_id": "qwen3.5:9b-q4_K_M", "digest": "a" * 64}
    calls: list[str] = []
    monkeypatch.setattr(vision.local_vision, "enabled", lambda _runtime: True)
    monkeypatch.setattr(vision, "_identity", lambda *_args: identity)

    def http(endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        calls.append(endpoint)
        assert payload["model"] == identity["runtime_id"]
        if endpoint == "/api/show":
            return {"capabilities": ["vision"]}
        assert endpoint == "/api/chat" and "tools" not in payload
        assert payload["format"] == vision.SCHEMA
        return {
            "model": identity["runtime_id"], "done": True, "done_reason": "stop",
            "message": {"role": "assistant", "content": json.dumps({
                "description": "Fenêtre claire.", "uncertainties": [],
            })},
        }

    monkeypatch.setattr(vision.local_vision, "_local_json", http)
    with pytest.raises(ValueError, match="approbation"):
        vision.review(ROOT, runtime, directory, "wayland", digest, approval="f" * 64)
    assert not calls
    report = vision.review(
        ROOT, runtime, directory, "wayland", digest, approval=plan["approval_sha256"],
    )
    assert calls == ["/api/show", "/api/chat"]
    assert report["assessment"] == "LOCAL_VISUAL_REVIEW_REQUIRED"
    assert report["visual_outcome_verified"] is False
    assert report["observations"][0]["frame_sha256"] == plan["frames"][0]["sha256"]
    assert report["report_sha256"] == _digest({
        key: value for key, value in report.items() if key != "report_sha256"
    })


@pytest.mark.parametrize("content", [
    '{"description":"OK","uncertainties":[],"action":"click"}',
    '{"description":"OK","description":"duplicate","uncertainties":[]}',
    '{"description":"","uncertainties":[]}',
    '{"description":"OK","uncertainties":[true]}',
])
def test_vision_rejects_unstructured_or_action_response(
    content: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(vision.local_vision, "_local_json", lambda *_args: {
        "model": "local", "done": True, "done_reason": "stop",
        "message": {"role": "assistant", "content": content},
    })
    with pytest.raises(ValueError):
        vision._describe("local", b"data")


def test_vision_accepts_sealed_browser_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "private"
    root.mkdir(mode=0o700)

    def observe(directory: Path, *_args: Any, **_kwargs: Any) -> dict[str, Any]:
        picture = directory / "observation.png"
        Image.new("RGB", (640, 480), "white").save(picture)
        return {
            "screenshot": vision.browser_session._shot(picture),
            "state": {"path": "/", "title": "Recette", "headings": [], "links": []},
        }

    monkeypatch.setattr(vision.browser_session, "_exercise", observe)
    result = vision.browser_session.observe(
        {"schema": 1, "pages": {"/": "<h1>Recette</h1>"}}, "/", root,
    )
    directory = Path(result["session"])
    plan = vision.preview(directory, "browser", result["observation_sha256"])
    assert plan["frames"][0]["filename"] == "observation.png"
    Image.new("RGB", (640, 480), "black").save(directory / "observation.png")
    with pytest.raises(ValueError):
        vision.preview(directory, "browser", result["observation_sha256"])


def test_vision_click_evidence_is_ordered_and_refuses_indeterminate(tmp_path: Path) -> None:
    directory, _ = _fixture(tmp_path)
    raw = (directory / "window.png").read_bytes()
    for name in ("before.png", "after.png"):
        path = directory / name
        path.write_bytes(raw)
        path.chmod(0o600)
    body = {
        "schema": 1, "scope": "NATIVE_WAYLAND_POINTER", "status": "REVIEW_REQUIRED",
        "qualification": "PENDING", "classification": "private_local_only",
        "action": "left_click_rehearsal", "remote_write": False,
        "before": {**capture._validate_png(raw), "filename": "before.png"},
        "after": {**capture._validate_png(raw), "filename": "after.png"},
    }
    receipt = directory / "receipt.json"
    receipt.write_text(json.dumps({**body, "receipt_sha256": _digest(body)}))
    plan = vision.preview(directory, "wayland-click", _digest(body))
    assert [frame["filename"] for frame in plan["frames"]] == ["before.png", "after.png"]
    body["status"] = "INDETERMINATE_DO_NOT_REPLAY"
    receipt.write_text(json.dumps({**body, "receipt_sha256": _digest(body)}))
    with pytest.raises(ValueError, match="indéterminé"):
        vision.preview(directory, "wayland-click", _digest(body))


def test_dashboard_review_restricts_sessions_and_requires_confirmation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = tmp_path / "runtime"
    root = runtime / "state" / "visual-observations"
    root.mkdir(parents=True, mode=0o700)
    directory, digest = _fixture(root)
    session = "wayland-frame-" + "a" * 32
    directory.rename(root / session)
    data = {"kind": "wayland", "session": session, "source_sha256": digest}
    plan = vision.dashboard_review(ROOT, runtime, data, approved=False)
    assert plan["execution_authorized"] is False
    with pytest.raises(ValueError):
        vision.dashboard_review(ROOT, runtime, {**data, "session": "../outside"}, approved=False)
    with pytest.raises(ValueError):
        vision.dashboard_review(ROOT, runtime, data, approved=True)
    monkeypatch.setattr(vision.local_vision, "enabled", lambda _runtime: False)
    with pytest.raises(ValueError, match="approbation"):
        vision.dashboard_review(ROOT, runtime, {
            **data, "approval_sha256": plan["approval_sha256"], "human_approved": True,
        }, approved=True)
    assert not (root / session / "vision-review.json").exists()


@pytest.mark.parametrize("interrupted", [False, True])
def test_dashboard_recovery_never_replays_inference(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, interrupted: bool,
) -> None:
    runtime = tmp_path / "runtime"
    root = runtime / "state" / "visual-observations"
    root.mkdir(parents=True, mode=0o700)
    directory, digest = _fixture(root)
    session = "wayland-frame-" + "b" * 32
    directory.rename(root / session)
    data = {"kind": "wayland", "session": session, "source_sha256": digest}
    plan = vision.dashboard_review(ROOT, runtime, data, approved=False)
    approved = {**data, "approval_sha256": plan["approval_sha256"], "human_approved": True}
    identity = {"runtime_id": "local", "digest": "a" * 64}
    calls: list[bytes] = []
    monkeypatch.setattr(vision.local_vision, "enabled", lambda _runtime: True)
    monkeypatch.setattr(vision, "_identity", lambda *_args: identity)
    monkeypatch.setattr(vision.local_vision, "_local_json",
                        lambda *_args: {"capabilities": ["vision"]})

    def describe(_model: str, raw: bytes) -> dict[str, Any]:
        calls.append(raw)
        if interrupted:
            raise OSError("interruption simulée")
        return {"description": "Fenêtre.", "uncertainties": []}

    monkeypatch.setattr(vision, "_describe", describe)
    assert vision.dashboard_review(ROOT, runtime, data, approved=False, recover=True) == {
        "status": "NOT_STARTED",
    }
    if interrupted:
        with pytest.raises(OSError, match="interruption"):
            vision.dashboard_review(ROOT, runtime, approved, approved=True)
    else:
        vision.dashboard_review(ROOT, runtime, approved, approved=True)
    recovered = vision.dashboard_review(ROOT, runtime, data, approved=False, recover=True)
    assert recovered["status"] == ("STARTED_DO_NOT_REPLAY" if interrupted else "REPORT_AVAILABLE")
    if not interrupted:
        assert recovered["report"]["execution_authorized"] is False
    with pytest.raises(ValueError, match="déjà tentée"):
        vision.dashboard_review(ROOT, runtime, approved, approved=True)
    assert len(calls) == 1
