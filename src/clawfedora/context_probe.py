"""Measure whether a context size really fits the GPU on this machine.

The daily context (32768 tokens) is a software setting. Only this measurement, run on
the target PC, tells whether the model stays fully on the GPU and how fast it answers
once the context is actually filled.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from clawfedora import ollama_api
from clawfedora.core_config import daily_limits, root_contract
from clawfedora.lifecycle import model_plan

ENDPOINT = "http://127.0.0.1:11434"
ALLOWED_CONTEXTS = (8192, 16384, 32768, 65536)
Request = Callable[..., dict[str, Any]]

# One French sentence is about 30 tokens; the exact count comes from the server.
_SENTENCE = (
    "Le service web écoute sur le port 8443 derrière un reverse proxy, "
    "et chaque ligne du journal doit être relue avant de conclure. "
)


def _rate(count: Any, duration_ns: Any) -> float | None:
    if type(count) is not int or count < 0 or type(duration_ns) is not int or duration_ns <= 0:
        return None
    return round(count / (duration_ns / 1_000_000_000), 1)



def _seconds(duration_ns: Any) -> float | None:
    if type(duration_ns) is not int or duration_ns < 0:
        return None
    return round(duration_ns / 1_000_000_000, 3)


def _output_count(count: Any) -> int | None:
    return count if type(count) is int and count >= 0 else None


def probe_context(
    repo_root: Path,
    context_tokens: int | None = None,
    *,
    fill_ratio: float = 0.6,
    verify_near_limit: bool = False,
    model_alias: str | None = None,
    request: Request = ollama_api.request_json,
) -> dict[str, Any]:
    """Fill a share of the context, generate a short answer and read the GPU share."""
    limits = daily_limits(repo_root)
    context = limits["context_tokens"] if context_tokens is None else context_tokens
    if type(context) is not int or context not in ALLOWED_CONTEXTS:
        raise ValueError(f"contexte autorisé: {', '.join(map(str, ALLOWED_CONTEXTS))}")
    if isinstance(fill_ratio, bool) or not 0.1 <= fill_ratio <= 0.95:
        raise ValueError("fill_ratio entre 0.1 et 0.95")
    if verify_near_limit and (context != 32768 or fill_ratio < 0.85):
        raise ValueError("réception 32K exige contexte 32768 et remplissage >= 85 %")
    models = model_plan(repo_root)
    choices = {str(item["alias"]): str(item["runtime_id"]) for item in models}
    if model_alias is not None and model_alias not in choices:
        raise ValueError("Modèle non autorisé pour la sonde GPU")
    selected_alias = model_alias if model_alias is not None else "qwen-max"
    model = choices[selected_alias]
    catalog = root_contract(repo_root, "model_catalog.yaml")["models"]
    expected_digest = catalog[selected_alias]["reference_digest"]
    installed = ollama_api.model_inventory(
        request(ENDPOINT + "/api/tags"),
        [{"alias": selected_alias, "runtime_id": model,
          "quantization": catalog[selected_alias]["quantization"]}],
    )[0]
    if installed["digest"].removeprefix("sha256:") != expected_digest:
        raise ValueError("sonde: digest de référence divergent avant génération")
    repeats = max(1, int(context * fill_ratio / 30))
    answer = request(
        ENDPOINT + "/api/generate",
        payload={
            "model": model,
            "prompt": _SENTENCE * repeats + "\nRésume ce texte en une phrase.",
            "stream": False,
            "think": False,
            "options": {"num_ctx": context, "num_predict": 128, "temperature": 0},
            "keep_alive": str(limits["keep_alive"]),
        },
        timeout=600,
    )
    if answer.get("model") != model:
        raise ValueError("sonde: modèle de réponse divergent")
    if answer.get("done") is not True:
        raise ValueError("sonde: génération non terminée")
    response = answer.get("response")
    if not verify_near_limit and (not isinstance(response, str) or not response.strip()):
        raise ValueError("sonde: réponse du modèle vide ou invalide")
    prompt_tokens = answer.get("prompt_eval_count")
    if type(prompt_tokens) is not int or prompt_tokens <= 0:
        raise ValueError("sonde: le serveur n'a pas rapporté de tokens d'entrée")
    runners = request(ENDPOINT + "/api/ps").get("models")
    if not isinstance(runners, list) or len(runners) != 1:
        raise ValueError("sonde: un seul modèle résident requis")
    loaded = runners[0]
    if not isinstance(loaded, dict) or not any(
        loaded.get(key) == model for key in ("name", "model")
    ) or any(loaded.get(key) not in (None, "", model) for key in ("name", "model")):
        raise ValueError("sonde: modèle résident divergent ou ambigu")
    digest = loaded.get("digest")
    if not isinstance(digest, str) or digest.removeprefix("sha256:") != expected_digest:
        raise ValueError("sonde: digest du modèle résident divergent")
    size, size_vram = loaded.get("size"), loaded.get("size_vram")
    if type(size) is not int or type(size_vram) is not int or not 0 <= size_vram <= size or size <= 0:
        raise ValueError("sonde: taille résidente illisible")
    allocation = loaded.get("context_length")
    if allocation is not None and (type(allocation) is not int or allocation <= 0):
        raise ValueError("sonde: allocation de contexte invalide")
    gpu_share = round(100 * size_vram / size, 1)
    truncated = prompt_tokens >= context - 128
    if truncated:
        verdict = "PROMPT_TRUNCATED"
    elif verify_near_limit and 100 * prompt_tokens < 80 * context:
        verdict = "CONTEXT_UNDERFILLED"
    elif verify_near_limit and not (
        allocation == context
    ):
        verdict = "CONTEXT_ALLOCATION_UNVERIFIED"
    elif verify_near_limit and (not isinstance(response, str) or not response.strip()):
        verdict = "EMPTY_MODEL_RESPONSE"
    elif size_vram >= size:
        verdict = "FULL_GPU"
    elif size_vram > 0:
        verdict = "PARTIAL_CPU_OFFLOAD"
    else:
        verdict = "CPU_ONLY"
    return {
        "verdict": verdict,
        "model": model,
        "model_alias": selected_alias,
        "model_digest": expected_digest,
        "identity_verified": True,
        "resident_model_count": len(runners),
        "thinking_requested": False,
        "context_tokens": context,
        "allocated_context_tokens": allocation,
        "prompt_tokens": prompt_tokens,
        "prompt_fill_pct": round(100 * prompt_tokens / context, 1),
        "target_fill_pct": round(fill_ratio * 100, 1),
        "near_limit_32k_verified": bool(verify_near_limit and verdict == "FULL_GPU"),
        "resident_gib": round(size / 1024**3, 2),
        "resident_vram_gib": round(size_vram / 1024**3, 2),
        "gpu_share_pct": gpu_share,
        "load_seconds": _seconds(answer.get("load_duration")),
        "total_seconds": _seconds(answer.get("total_duration")),
        "output_tokens": _output_count(answer.get("eval_count")),
        "done_reason": answer.get("done_reason") if answer.get("done_reason") in (
            "stop", "length"
        ) else None,
        "prompt_tokens_per_second": _rate(prompt_tokens, answer.get("prompt_eval_duration")),
        "output_tokens_per_second": _rate(answer.get("eval_count"), answer.get("eval_duration")),
        "daily_context_tokens": limits["context_tokens"],
        "note": (
            "FULL_GPU décrit la résidence rapportée par Ollama pour cet essai, "
            "pas la stabilité ni la capacité maximale. PARTIAL_CPU_OFFLOAD: "
            "une partie du modèle reste hors VRAM; examiner les profils expérimentaux."
        ),
    }
