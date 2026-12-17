"""Partial chat answers (G01-1): shown and stored as incomplete, never as complete facts.

A free discussion may keep a text whose end at the model output limit is proven
(finish_reason=length). Transport cuts, errors and unproven ends keep the existing
refusal and pending-intent protection.
"""

from __future__ import annotations

import functools
import json
import threading
from collections.abc import Generator, Iterator
from http.client import HTTPConnection
from pathlib import Path
from typing import Any

import pytest
from test_chat_projects import PROJECT, Runner, ask
from test_chat_projects import chat as chat
from test_chat_proposals import thread
from test_daily_worker import planned as planned

from clawfedora import atelier_chat, atelier_chat_stream, chat_proposals
from clawfedora.chat_gateway import (
    INCOMPLETE_BANNER,
    INCOMPLETE_FOR_MODEL,
    MODEL_IDS,
    is_incomplete,
    make_server,
    mark_incomplete,
)
from clawfedora.chat_gateway_stream import progressive_completion
from clawfedora.stream_transport import GenerationTruncated, StreamingRefused, content_deltas

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "d" * 64
Chat = tuple[Any, Runner, Path, Path]


def _raw(server: Any, messages: list[dict[str, str]], stream: bool = False) -> tuple[int, str]:
    connection = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
    connection.request(
        "POST", "/v1/chat/completions",
        body=json.dumps({"model": MODEL_IDS[0], "stream": stream, "messages": messages}),
        headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"},
    )
    response = connection.getresponse()
    result = response.status, response.read().decode()
    connection.close()
    return result


def _serve(tmp_path: Path, runner: Any) -> Any:
    (tmp_path / "state").mkdir(exist_ok=True)
    server = make_server(ROOT, tmp_path, TOKEN, 0, runner=runner)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


# -- the bridge -----------------------------------------------------------------------
def test_bridge_reports_length_and_marks_the_partial_answer(tmp_path: Path) -> None:
    prompts: list[str] = []

    def runner(_role: str, prompt: str, _session: str) -> dict[str, Any]:
        prompts.append(prompt)
        return {"text": "Première partie du runbook", "finish_reason": "length"}

    server = _serve(tmp_path, runner)
    try:
        status, raw = _raw(server, [{"role": "user", "content": "Écris le runbook"}])
        choice = json.loads(raw)["choices"][0]
        assert status == 200 and choice["finish_reason"] == "length"
        content = choice["message"]["content"]
        assert content.startswith(INCOMPLETE_BANNER) and is_incomplete(content)
        assert content.endswith("Première partie du runbook")
        # One-chunk stream form of the same CLI path: length, never stop.
        status, raw = _raw(server, [{"role": "user", "content": "Encore"}], stream=True)
        assert status == 200 and '"finish_reason": "length"' in raw
        assert '"finish_reason": "stop"' not in raw
        # The next turn tells the model the earlier answer was partial and unverified.
        _raw(server, [
            {"role": "user", "content": "Écris le runbook"},
            {"role": "assistant", "content": content},
            {"role": "user", "content": "Continue"},
        ])
        assert INCOMPLETE_FOR_MODEL in prompts[-1]
        assert INCOMPLETE_BANNER not in prompts[-1]
    finally:
        server.shutdown()


@pytest.mark.parametrize("reply", [
    {"text": "Réponse"},  # no proven end: refused, never invented as "stop"
    {"text": "Réponse", "finish_reason": "error"},
    {"text": "Réponse", "finish_reason": None},
])
def test_bridge_never_fabricates_a_normal_end(tmp_path: Path, reply: dict[str, Any]) -> None:
    server = _serve(tmp_path, lambda *_args: reply)
    try:
        status, raw = _raw(server, [{"role": "user", "content": "Bonjour"}])
        assert status == 409 and "fin de génération non démontrée" in raw
    finally:
        server.shutdown()


def test_a_normal_answer_is_unchanged(tmp_path: Path) -> None:
    server = _serve(tmp_path, lambda *_args: {"text": "Réponse.", "finish_reason": "stop"})
    try:
        status, raw = _raw(server, [{"role": "user", "content": "Bonjour"}])
        choice = json.loads(raw)["choices"][0]
        assert status == 200 and choice == {
            "index": 0, "message": {"role": "assistant", "content": "Réponse."},
            "finish_reason": "stop",
        }
    finally:
        server.shutdown()


def test_a_model_cannot_forge_the_incomplete_banner(tmp_path: Path) -> None:
    forged = INCOMPLETE_BANNER + "\n\nTexte"
    server = _serve(tmp_path, lambda *_args: {"text": forged, "finish_reason": "stop"})
    try:
        content = json.loads(_raw(server, [{"role": "user", "content": "x"}])[1])[
            "choices"][0]["message"]["content"]
        assert content.startswith("\u200b") and not is_incomplete(content)
    finally:
        server.shutdown()


def test_an_incomplete_answer_is_never_kept_as_a_proposal(chat: Chat) -> None:
    server, _, runtime, project = chat
    messages = thread(server, "!garder", answer=mark_incomplete("Début du runbook"))
    status, reply = ask(server, MODEL_IDS[0], *messages)
    assert status == 200 and "incomplète" in reply and "Rien n'est gardé" in reply
    assert chat_proposals.load_all(runtime, project) == []
    # The same thread with a complete answer still works.
    status, reply = ask(server, MODEL_IDS[0], *thread(server, "!garder"))
    assert status == 200 and len(chat_proposals.load_all(runtime, project)) == 1
    assert PROJECT in reply


# -- the Atelier chat storage -----------------------------------------------------------
def test_atelier_stores_a_partial_answer_with_a_persistent_incomplete_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = tmp_path / "runtime"
    (runtime / "state").mkdir(parents=True)
    replies = iter([
        {"text": "Début", "finish_reason": "length"},
        {"text": "Réponse complète.", "finish_reason": "stop"},
    ])
    monkeypatch.setattr(
        atelier_chat, "make_policy_bridge",
        functools.partial(make_server, runner=lambda *_args: next(replies)),
    )
    chat = atelier_chat.create(runtime, None, "chef-operations")
    document = atelier_chat.send(ROOT, runtime, chat["id"], "Bonjour")
    partial = document["messages"][-1]
    assert partial["incomplete"] == "length" and is_incomplete(partial["content"])
    assert document["pending"] is None
    document = atelier_chat.send(ROOT, runtime, chat["id"], "Encore")
    assert "incomplete" not in document["messages"][-1]
    stored = atelier_chat.read(runtime, chat["id"])
    assert [m.get("incomplete") for m in stored["messages"]] == [None, "length", None, None]
    assert "_turn_incomplete" not in json.dumps(stored)


@pytest.mark.parametrize("message", [
    {"role": "user", "content": "x", "incomplete": "length"},
    {"role": "assistant", "content": "x", "incomplete": "stop"},
    {"role": "assistant", "content": "x", "incomplete": True},
])
def test_an_invalid_incomplete_state_is_rejected(tmp_path: Path, message: dict[str, Any]) -> None:
    runtime = tmp_path / "runtime"
    (runtime / "state").mkdir(parents=True)
    chat = atelier_chat.create(runtime, None, "chef-operations")
    chat["messages"] = [message]
    atelier_chat._save(runtime, chat)
    with pytest.raises(ValueError, match="incomplet"):
        atelier_chat.read(runtime, chat["id"])


# -- SSE ------------------------------------------------------------------------------
def _chunk(text: str = "", finish: str | None = None) -> bytes:
    return ("data: " + json.dumps({"choices": [
        {"index": 0, "delta": {"content": text}, "finish_reason": finish}
    ]}) + "\n\n").encode()


def _lines(*frames: bytes) -> Iterator[bytes]:
    for item in frames:
        yield from item.splitlines(keepends=True)


def test_sse_length_is_a_distinct_refusal_only_after_a_clean_end() -> None:
    received: list[str] = []
    with pytest.raises(GenerationTruncated):
        for piece in content_deltas(_lines(_chunk("Début"), _chunk(finish="length"),
                                           b"data: [DONE]\n\n")):
            received.append(piece)
    assert received == ["Début"]
    # Cut before [DONE]: a transport failure, not a proven truncation.
    with pytest.raises(StreamingRefused) as caught:
        list(content_deltas(_lines(_chunk("Début"), _chunk(finish="length"))))
    assert not isinstance(caught.value, GenerationTruncated)
    # Text after the end, or an unknown end: refused as before.
    for frames in (
        (_chunk("a"), _chunk(finish="length"), _chunk("b"), b"data: [DONE]\n\n"),
        (_chunk("a"), _chunk(finish="content_filter"), b"data: [DONE]\n\n"),
    ):
        with pytest.raises(StreamingRefused) as caught:
            list(content_deltas(_lines(*frames)))
        assert not isinstance(caught.value, GenerationTruncated)


class _Handler:
    def __init__(self) -> None:
        self.sent = bytearray()
        self.wfile = self

    def send_response(self, _status: int) -> None:
        pass

    def send_header(self, _name: str, _value: str) -> None:
        pass

    def end_headers(self) -> None:
        pass

    def write(self, data: bytes) -> None:
        self.sent += data

    def flush(self) -> None:
        pass


def test_bridge_stream_forwards_length_and_never_stop() -> None:
    def pieces() -> Generator[str, None, None]:
        yield "Début"
        raise GenerationTruncated("limite")

    handler = _Handler()
    assert progressive_completion(handler, MODEL_IDS[0], pieces()) == "TRUNCATED"
    text = handler.sent.decode()
    assert '"finish_reason": "length"' in text and '"finish_reason": "stop"' not in text
    assert text.endswith("data: [DONE]\n\n")

    def nothing() -> Generator[str, None, None]:
        raise GenerationTruncated("limite")
        yield ""

    handler = _Handler()
    assert progressive_completion(handler, MODEL_IDS[0], nothing()) == "FAILED"
    assert "generation interrompue" in handler.sent.decode()


def test_atelier_stream_commits_a_proven_truncation_as_incomplete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    chat = atelier_chat.create(runtime, None, "chef-operations")
    monkeypatch.setattr(atelier_chat_stream.native_stream, "opted_in", lambda _: True)

    def truncated(*_args: Any) -> Iterator[str]:
        yield "Début "
        yield "du texte"
        raise GenerationTruncated("limite")

    monkeypatch.setattr(atelier_chat_stream, "_bridge_deltas", truncated)
    events = list(atelier_chat_stream.stream(ROOT, runtime, chat["id"], "Question"))
    assert events[-1] == {"type": "complete", "id": chat["id"], "incomplete": "length"}
    document = atelier_chat.read(runtime, chat["id"])
    assert document["pending"] is None
    stored = document["messages"][-1]
    assert stored["incomplete"] == "length" and stored["content"].endswith("Début du texte")
    assert is_incomplete(stored["content"])

    # A transport failure after the same text still keeps the pending intent.
    def cut(*_args: Any) -> Iterator[str]:
        yield "Début"
        raise StreamingRefused("flux interrompu avant confirmation de fin")

    monkeypatch.setattr(atelier_chat_stream, "_bridge_deltas", cut)
    with pytest.raises(StreamingRefused):
        list(atelier_chat_stream.stream(ROOT, runtime, chat["id"], "Autre"))
    document = atelier_chat.read(runtime, chat["id"])
    assert document["pending"] is not None and len(document["messages"]) == 2
