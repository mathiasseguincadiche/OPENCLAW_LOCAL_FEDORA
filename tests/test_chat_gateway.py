from __future__ import annotations

import json
import threading
from http.client import HTTPConnection
from pathlib import Path
from typing import Any

import pytest

from clawfedora.chat_gateway import (
    MODEL_IDS,
    bounded_history,
    chat_prompt,
    make_server,
    select_native_history,
)
from clawfedora.project_worker import worker_lock

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "a" * 64


def request(server: Any, path: str, data: Any = None, token: str = TOKEN) -> tuple[int, str]:
    conn = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    conn.request(
        "GET" if data is None else "POST",
        path,
        body=None if data is None else json.dumps(data),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    response = conn.getresponse()
    result = response.status, response.read().decode()
    conn.close()
    return result


def test_bridge_preserves_admission_and_never_exposes_gateway_auth(tmp_path: Path) -> None:
    called: list[str] = []

    def runner(role: str, prompt: str, _session: str) -> dict[str, Any]:
        called.append(role)
        assert "aucun changement d’état" in prompt
        with pytest.raises(ValueError, match="déjà actif"), worker_lock(tmp_path):
            pass
        return {"text": "Vérifier le service et ses journaux.", "finish_reason": "stop"}

    with make_server(ROOT, tmp_path, TOKEN, 0, runner=runner) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        payload = {
            "model": MODEL_IDS[0],
            "messages": [{"role": "user", "content": "Comment diagnostiquer ?"}],
        }
        assert request(server, "/v1/models", token="wrong")[0] == 404
        assert request(server, "/v1/models")[0] == 404
        assert not called
        assert request(server, "/unknown")[0] == 404
        assert request(server, "/unknown", payload)[0] == 404
        status, raw = request(server, "/v1/chat/completions", payload)
        assert status == 200 and json.loads(raw)["choices"][0]["message"]["content"]
        assert request(server, "/v1/chat/completions", payload, token="wrong")[0] == 401
        with worker_lock(tmp_path):
            assert request(server, "/v1/chat/completions", payload)[0] == 409
        (tmp_path / "state/gaming-mode").touch()
        assert request(server, "/v1/chat/completions", payload)[0] == 409
        (tmp_path / "state/gaming-mode").unlink()
        status, raw = request(server, "/v1/chat/completions", {**payload, "stream": True})
        assert status == 200 and "data: [DONE]" in raw
        assert "chat.completion.chunk" in raw and "stop" in raw
        assert request(server, "/v1/chat/completions", {**payload, "model": "gpt-cloud"})[0] == 400
        server.shutdown()
        thread.join(timeout=5)
    assert called == ["chef-operations"] * 2


@pytest.mark.parametrize(
    "patch",
    [
        {"model": "ollama/other"},
        {"max_tokens": 4097},
        {"stream": "true"},
        {"messages": []},
        {"messages": [{"role": "tool", "content": "x"}]},
        {"messages": [{"role": "user", "content": [{"type": "image_url"}]}]},
        {"messages": [{"role": "user", "content": "x" * 32001}]},
    ],
)
def test_bridge_rejects_bypass_and_oversized_context(patch: dict[str, Any]) -> None:
    payload = {"model": MODEL_IDS[0], "messages": [{"role": "user", "content": "x"}], **patch}
    with pytest.raises(ValueError):
        chat_prompt(payload)


def test_bridge_defaults_match_the_daily_limits_contract() -> None:
    from clawfedora import chat_gateway
    from clawfedora.core_config import daily_limits

    budget = daily_limits(ROOT)
    assert chat_gateway.DEFAULT_MAX_TOKENS == budget["max_output_tokens"] == 4096
    assert budget["max_history_bytes"] == chat_gateway.DEFAULT_HISTORY_BYTES
    assert budget["context_tokens"] == 32768
    role, _prompt = chat_prompt(
        {"model": MODEL_IDS[0], "max_tokens": 4096, "messages": [{"role": "user", "content": "x"}]}
    )
    assert role == "chef-operations"


def test_a_second_turn_is_refused_while_a_chat_is_running(tmp_path: Path) -> None:
    entered, release = threading.Event(), threading.Event()

    def runner(*_args: Any) -> dict[str, Any]:
        entered.set()
        assert release.wait(timeout=4)
        return {"text": "Terminé", "finish_reason": "stop"}

    with make_server(ROOT, tmp_path, TOKEN, 0, runner=runner) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        payload = {"model": MODEL_IDS[0], "messages": [{"role": "user", "content": "x"}]}
        chat = threading.Thread(target=request, args=(server, "/v1/chat/completions", payload))
        chat.start()
        assert entered.wait(timeout=2)
        assert request(server, "/v1/chat/completions", payload)[0] == 409
        release.set()
        chat.join(timeout=3)
        server.shutdown()
        thread.join(timeout=3)


def test_client_tool_catalog_and_overrides_are_never_forwarded() -> None:
    role, prompt = chat_prompt(
        {
            "model": MODEL_IDS[0],
            "messages": [{"role": "user", "content": "Bonjour"}],
            "tools": [{"name": "exec", "description": "UNTRUSTED_TOOL"}],
            "base_url": "https://cloud.invalid",
            "user": "OPERATOR_SESSION",
            "extra_body": {"model": "REMOTE_MODEL"},
        }
    )
    assert role == "chef-operations"
    assert all(
        value not in prompt
        for value in ("UNTRUSTED_TOOL", "cloud.invalid", "OPERATOR_SESSION", "REMOTE_MODEL")
    )


def test_maintenance_refuses_active_inference_and_reuses_inherited_lock(tmp_path: Path) -> None:
    import os
    import shlex
    import subprocess

    (tmp_path / ".openclaw-fedora-runtime").touch()
    script = ROOT / "scripts/linux/lib/runtime.sh"
    env = {**os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": str(tmp_path)}
    # Isolate locking from the separately tested physical storage guard.
    command = 'source "$1"; claw_require_storage() { :; }; claw_lock_worker'
    with worker_lock(tmp_path):
        result = subprocess.run(
            ["bash", "-c", command, "maintenance", str(script)],
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        assert result.returncode == 2 and "discussion active" in result.stderr
    result = subprocess.run(
        [
            "bash",
            "-c",
            command + "; bash -c " + shlex.quote(command) + ' child "$1"',
            "maintenance",
            str(script),
        ],
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_chat_uses_approved_notes_and_displays_history_omission(tmp_path: Path) -> None:
    from clawfedora.mentor import save_profile

    save_profile(tmp_path, {"human_approved": True, "background": "Administrateur Linux"})
    captured = []

    def runner(_role: str, prompt: str, _session: str) -> dict[str, Any]:
        captured.append(prompt)
        return {"text": "Vérifions une observation.", "finish_reason": "stop"}

    with make_server(ROOT, tmp_path, TOKEN, 0, runner=runner) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        messages = [
            {"role": "user", "content": "old" + "x" * 31990},
            {"role": "user", "content": "Question actuelle"},
        ]
        status, raw = request(
            server, "/v1/chat/completions", {"model": MODEL_IDS[0], "messages": messages}
        )
        assert status == 200
        assert "Contexte allégé" in json.loads(raw)["choices"][0]["message"]["content"]
        assert "Administrateur Linux" in captured[0]
        server.shutdown()
        thread.join(timeout=5)



def test_the_bridge_takes_no_cloud_switch(tmp_path: Path) -> None:
    with pytest.raises(TypeError):
        make_server(  # type: ignore[call-arg]
            ROOT, tmp_path, TOKEN, 0, cloud_ready=lambda: True,
            runner=lambda *_args: {"text": "test", "finish_reason": "stop"},
        )


def test_a_retired_cloud_model_is_refused(tmp_path: Path) -> None:
    prompts: list[str] = []

    def runner(_role: str, prompt: str, _session: str) -> dict[str, Any]:
        prompts.append(prompt)
        return {"text": "Réponse", "finish_reason": "stop"}

    with make_server(ROOT, tmp_path, TOKEN, 0, runner=runner) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        payload = {
            "model": "openclaw-cloud/" + MODEL_IDS[0].split("/", 1)[1],
            "messages": [{"role": "user", "content": "Explique ce Terraform"}],
        }
        status, answer = request(server, "/v1/chat/completions", payload)
        assert status == 400 and "rôles locaux" in answer
        assert prompts == []
        server.shutdown()
        thread.join(timeout=5)


def test_bounded_history_preserves_complete_utf8_suffix_and_exact_limit() -> None:
    history = [
        {"role": "user", "content": "A" * 400},
        {"role": "assistant", "content": "Éléments \\" + "\n"},
        {"role": "user", "content": "déploie"},
    ]
    suffix = json.dumps(history[1:], ensure_ascii=False, separators=(",", ":"))
    encoded, omitted = bounded_history(history, len(suffix.encode()))
    assert omitted == 1 and encoded == suffix
    assert json.loads(encoded) == history[1:]
    assert len(encoded.encode()) < len(json.dumps(history[1:], ensure_ascii=False).encode())
    latest = json.dumps(history[-1:], ensure_ascii=False, separators=(",", ":"))
    with pytest.raises(ValueError, match="dernier message"):
        bounded_history(history, len(latest.encode()) - 1)


def test_long_history_keeps_newest_messages_without_reserializing(monkeypatch: Any) -> None:
    from clawfedora import chat_gateway

    history = [{"role": "user", "content": str(i)} for i in range(5000)]
    original = json.dumps
    calls = 0

    def counted(*args: Any, **kwargs: Any) -> str:
        nonlocal calls
        calls += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(chat_gateway.json, "dumps", counted)
    encoded, omitted = bounded_history(history, 1024)
    assert calls == len(history)
    assert omitted > 4900 and json.loads(encoded) == history[omitted:]


@pytest.mark.parametrize("budget", [3000, 32000])
def test_native_selection_reaches_gateway_without_second_trim(monkeypatch, budget):
    from clawfedora import chat_gateway, chat_projects

    monkeypatch.setattr(chat_gateway, "daily_limits", lambda _: {"max_history_bytes": budget})
    prefix = ({"role": "assistant", "content": chat_projects.bridge_reply("opsdesk", "état")},)
    history = [
        {"role": role, "content": "😀" * 1300}
        for role in ("user", "assistant")
    ] * 4
    history += [
        {"role": "user", "content": "question"},
        {"role": "assistant", "content": "réponse", "artifacts": [{"opaque": "x" * 30000}]},
    ]
    current = "suite"
    selected, stats = select_native_history(ROOT, history, current, prefix=prefix)
    payload = [*prefix, *selected, {"role": "user", "content": current}]
    _, prompt = chat_prompt(
        {"model": MODEL_IDS[0], "messages": payload}, max_history_bytes=budget,
    )
    encoded = prompt.split("\n", 1)[1]
    decoded = json.loads(encoded)
    assert len(decoded) == len(payload)
    assert len(encoded.encode()) <= stats["sent_json_bytes_upper_bound"] <= budget
    assert len(selected) == 2 * stats["sent_turns"]
    assert decoded[0]["content"] == chat_projects.BRIDGE_PLACEHOLDER
    assert decoded[-1]["content"] == current
    assert "opaque" not in encoded and "artifacts" not in encoded
    assert "0 anciens messages retirés" in prompt
