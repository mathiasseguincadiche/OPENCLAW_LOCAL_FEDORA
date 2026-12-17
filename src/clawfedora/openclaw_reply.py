"""Read what the OpenClaw CLI returns: configured roles and the agent answer."""

from __future__ import annotations

import json
from typing import Any

from clawfedora.core_config import AGENT_IDS

# Terminal reasons the pinned OpenClaw Gateway reports for a finished agent turn.
COMPLETE = "stop"
TRUNCATED = "length"
# livenessState of a successful turn in the pinned Gateway envelope. Failed turns were
# observed as "abandoned" or "paused": anything but this value is not proof of an end.
_DONE_LIVENESS = "working"


class IncompleteGeneration(RuntimeError):
    """A turn whose normal end is not proven. It is never a complete result.

    ``reason`` is ``length`` (output limit reached, text partial), ``timeout``,
    ``error``, ``contradictory`` or ``unproven`` (expected end metadata missing).
    """

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


TRUNCATED_MESSAGE = (
    "génération interrompue à la limite de sortie du modèle : résultat incomplet, "
    "refusé. Découper la tâche ou réduire le périmètre avant toute reprise."
)


def agent_entries(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    agents = config.get("agents", {})
    if not isinstance(agents, dict):
        raise ValueError("openclaw.json: agents invalide")
    canonical = agents.get("entries")
    if isinstance(canonical, dict):
        result = {
            str(key): dict(value, id=key)
            for key, value in canonical.items()
            if isinstance(value, dict)
        }
    else:
        entries = agents.get("list", [])
        if not isinstance(entries, list):
            raise ValueError("openclaw.json: roster invalide")
        result = {str(raw["id"]): raw for raw in entries if isinstance(raw, dict) and raw.get("id")}
    if set(result) != set(AGENT_IDS):
        raise ValueError(f"OpenClaw doit exposer exactement 7 agents: {sorted(result)}")
    return result


def visible_text(payload: dict[str, Any]) -> str:
    result = payload.get("result")
    if isinstance(result, dict):
        meta = result.get("meta")
        if isinstance(meta, dict):
            value = meta.get("finalAssistantVisibleText")
            if isinstance(value, str) and value.strip():
                return value.strip()
    final = payload.get("final")
    if isinstance(final, str) and final.strip():
        return final.strip()
    payloads = payload.get("payloads")
    if payloads is None and isinstance(result, dict):
        payloads = result.get("payloads")
    if isinstance(payloads, list):
        texts = [
            str(item.get("text", "")).strip()
            for item in payloads
            if isinstance(item, dict) and str(item.get("text", "")).strip()
        ]
        return "\n".join(texts)
    return ""


def _payload_texts(result: dict[str, Any]) -> list[str]:
    payloads = result.get("payloads")
    if not isinstance(payloads, list):
        return []
    return [
        str(item.get("text", "")).strip()
        for item in payloads
        if isinstance(item, dict) and str(item.get("text", "")).strip()
    ]


def termination(payload: dict[str, Any]) -> str:
    """Return ``stop`` or ``length`` only when the Gateway envelope proves it.

    The rules follow the envelope of the pinned OpenClaw (Gateway mode), recorded in
    ``tests/fixtures/openclaw-envelopes``: plain, structured, thinking and tool turns all
    end with the same fields. Any other shape raises IncompleteGeneration: the absence of
    a terminal reason is never read as a normal end.
    """
    if payload.get("ok") is False:
        raise IncompleteGeneration("error", "OpenClaw n'a renvoyé aucun résultat d'agent")
    status = payload.get("status")
    if status == "timeout":
        raise IncompleteGeneration("timeout", "délai de génération OpenClaw dépassé")
    if status != "ok" or payload.get("summary") != "completed":
        raise IncompleteGeneration("error", f"tour OpenClaw non terminé (status={status})")
    result = payload.get("result")
    meta = result.get("meta") if isinstance(result, dict) else None
    if not isinstance(result, dict) or not isinstance(meta, dict):
        raise IncompleteGeneration("unproven", "métadonnées de fin de génération absentes")
    if meta.get("error") is not None:
        raise IncompleteGeneration("error", "OpenClaw signale un tour incomplet ou en erreur")
    payloads = result.get("payloads")
    if isinstance(payloads, list) and any(
        isinstance(item, dict) and item.get("isError") is True for item in payloads
    ):
        raise IncompleteGeneration("error", "OpenClaw a renvoyé un message d'erreur")
    completion = meta.get("completion")
    terminal = meta.get("terminalReply")
    reasons = (
        meta.get("stopReason"),
        completion.get("stopReason") if isinstance(completion, dict) else None,
        completion.get("finishReason") if isinstance(completion, dict) else None,
    )
    if any(not isinstance(value, str) or not value for value in reasons):
        raise IncompleteGeneration("unproven", "raison de fin de génération absente")
    if len(set(reasons)) != 1:
        raise IncompleteGeneration("contradictory", "raisons de fin de génération divergentes")
    if (
        meta.get("aborted") is not False
        or meta.get("replayInvalid") is not False
        or meta.get("livenessState") != _DONE_LIVENESS
        or not isinstance(terminal, dict)
        or terminal.get("disposition") != "visible"
    ):
        raise IncompleteGeneration("unproven", "fin de génération non démontrée")
    reason = str(reasons[0])
    visible = meta.get("finalAssistantVisibleText")
    if not isinstance(visible, str) or not visible.strip():
        raise IncompleteGeneration("unproven", "texte final de l'agent absent")
    if reason == TRUNCATED:
        return TRUNCATED
    if reason != COMPLETE:
        raise IncompleteGeneration("unproven", f"raison de fin inconnue: {reason[:40]}")
    # A complete turn carries its answer and nothing else: an extra payload (such as
    # the truncation notice OpenClaw appends) contradicts a normal end.
    if "\n".join(_payload_texts(result)) != visible.strip():
        raise IncompleteGeneration("contradictory", "réponse et fin de génération incohérentes")
    return COMPLETE


def parse_agent_output(returncode: int, stdout: str) -> dict[str, Any]:
    """The JSON envelope of ``openclaw agent --json``; a failed process is never a result.

    A failed turn is not replayed here: its envelope, when there is one, only names
    the reason (timeout, provider error, incomplete turn).
    """
    try:
        envelope = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        envelope = None
    if returncode != 0:
        if isinstance(envelope, dict):
            termination(envelope)
        raise IncompleteGeneration("error", f"OpenClaw a échoué (code={returncode})")
    if not isinstance(envelope, dict):
        raise IncompleteGeneration("unproven", "réponse OpenClaw non JSON")
    return envelope


def assert_agent_success(
    payload: dict[str, Any], expected_provider: str, expected_model: str | None = None
) -> None:
    result = payload.get("result")
    if not isinstance(result, dict):
        raise ValueError("résultat agent absent")
    meta = result.get("meta")
    if not isinstance(meta, dict):
        raise ValueError("métadonnées agent absentes")
    error = meta.get("error")
    if isinstance(error, dict) and any(str(value).strip() for value in error.values()):
        raise RuntimeError(f"erreur agent OpenClaw: {error}")
    liveness = str(meta.get("livenessState", "")).casefold()
    if liveness in {"blocked", "error", "failed"}:
        raise RuntimeError(f"liveness agent invalide: {liveness}")
    status = str(payload.get("status", "")).casefold()
    if status and status != "ok":
        raise RuntimeError(f"status agent invalide: {status}")
    serialized = json.dumps(payload, ensure_ascii=False)
    agent_meta = meta.get("agentMeta", {})
    observed_provider = meta.get("provider") or (
        agent_meta.get("provider") if isinstance(agent_meta, dict) else None
    )
    if observed_provider != expected_provider:
        raise RuntimeError(f"preuve provider={expected_provider} absente")
    if expected_model is not None:
        observed_model = meta.get("model") or (
            agent_meta.get("model") if isinstance(agent_meta, dict) else None
        )
        if observed_model != expected_model:
            raise RuntimeError(f"preuve model={expected_model} absente")
    if '"transport":"embedded"' in serialized.replace(" ", ""):
        raise RuntimeError("transport embedded interdit: passer par le Gateway")
    if '"fallbackFrom":"gateway"' in serialized.replace(" ", ""):
        raise RuntimeError("fallback silencieux depuis Gateway interdit")
