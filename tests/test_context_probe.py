from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from clawfedora import ops_cli
from clawfedora.context_probe import probe_context
from clawfedora.core_config import root_contract

ROOT = Path(__file__).resolve().parents[1]
MODEL = "qwen3.5:9b-q4_K_M"
CATALOG = root_contract(ROOT, "model_catalog.yaml")["models"]
DIGEST = CATALOG["qwen-max"]["reference_digest"]


def _tag(model: str) -> dict[str, Any]:
    spec = next(spec for spec in CATALOG.values() if spec["runtime_id"] == model)
    return {"name": model, "digest": spec["reference_digest"],
            "details": {"quantization_level": spec["quantization"]}}


def _server(size_vram: int, prompt_tokens: int = 19000) -> Any:
    calls: list[dict[str, Any]] = []

    def request(url: str, *, payload: dict[str, Any] | None = None, timeout: float = 10) -> Any:
        if url.endswith("/api/tags"):
            return {"models": [_tag(MODEL)]}
        if url.endswith("/api/generate"):
            assert payload is not None
            calls.append(payload)
            return {
                "done": True, "model": MODEL, "response": "Résumé.",
                "prompt_eval_count": prompt_tokens,
                "prompt_eval_duration": 10_000_000_000,
                "eval_count": 100,
                "eval_duration": 4_000_000_000,
                "load_duration": 3_000_000_000,
            }
        return {"models": [{"name": MODEL, "digest": DIGEST,
                            "size": 8 * 1024**3, "size_vram": size_vram}]}

    request.calls = calls  # type: ignore[attr-defined]
    return request


def test_probe_uses_the_daily_context_and_reports_full_gpu() -> None:
    request = _server(8 * 1024**3)
    report = probe_context(ROOT, request=request)
    assert report["verdict"] == "FULL_GPU" and report["gpu_share_pct"] == 100.0
    assert report["context_tokens"] == report["daily_context_tokens"] == 32768
    assert report["prompt_tokens_per_second"] == 1900.0
    assert report["output_tokens_per_second"] == 25.0
    options = request.calls[0]["options"]
    assert options["num_ctx"] == 32768 and request.calls[0]["think"] is False


def test_probe_detects_cpu_offload_truncation_and_bad_input() -> None:
    assert probe_context(ROOT, request=_server(6 * 1024**3))["verdict"] == "PARTIAL_CPU_OFFLOAD"
    assert probe_context(ROOT, request=_server(0))["verdict"] == "CPU_ONLY"
    truncated = probe_context(ROOT, 16384, request=_server(8 * 1024**3, prompt_tokens=16384))
    assert truncated["verdict"] == "PROMPT_TRUNCATED"
    with pytest.raises(ValueError, match="contexte autorisé"):
        probe_context(ROOT, 131072, request=_server(1))
    with pytest.raises(ValueError, match="tokens d'entrée"):
        probe_context(ROOT, request=_server(1, prompt_tokens=0))


def test_the_documented_64k_switch_can_be_measured() -> None:
    measure = probe_context(ROOT, 65536, request=_server(6 * 1024**3))
    assert measure["context_tokens"] == 65536
    assert measure["daily_context_tokens"] == 32768


def test_probe_cli_is_a_plan_without_apply(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = ops_cli.main(["--root", str(ROOT), "--runtime-root", str(tmp_path), "context-probe"])
    assert code == 0
    assert "CONTEXT_PROBE_PLAN context=32768" in capsys.readouterr().out


def test_near_limit_32k_requires_real_answer_allocation_and_fill() -> None:
    def realistic(prompt: int, *, output: str = "Résumé.", allocation: int = 32768,
                  vram: int = 8 * 1024**3) -> Any:
        def request(url: str, *, payload: dict[str, Any] | None = None,
                    timeout: float = 10) -> Any:
            if url.endswith("/api/tags"):
                return {"models": [_tag(MODEL)]}
            if url.endswith("/api/generate"):
                assert payload is not None
                assert payload["options"]["num_ctx"] == 32768
                assert payload["options"]["num_predict"] == 128
                return {
                    "done": True, "model": MODEL, "prompt_eval_count": prompt, "response": output,
                    "eval_count": 10, "eval_duration": 1_000_000_000,
                    "prompt_eval_duration": 8_000_000_000,
                }
            return {"models": [{
                "name": MODEL, "digest": DIGEST, "size": 8 * 1024**3,
                "size_vram": vram, "context_length": allocation,
            }]}
        return request

    good = probe_context(ROOT, fill_ratio=0.9, verify_near_limit=True,
                         request=realistic(29000))
    assert good["verdict"] == "FULL_GPU"
    assert good["near_limit_32k_verified"] is True
    for prompt, kwargs, expected in (
        (19000, {}, "CONTEXT_UNDERFILLED"),
        (26000, {}, "CONTEXT_UNDERFILLED"),
        (29000, {"allocation": 65536}, "CONTEXT_ALLOCATION_UNVERIFIED"),
        (29000, {"allocation": 16384}, "CONTEXT_ALLOCATION_UNVERIFIED"),
        (29000, {"output": ""}, "EMPTY_MODEL_RESPONSE"),
        (32760, {}, "PROMPT_TRUNCATED"),
        (29000, {"vram": 4 * 1024**3}, "PARTIAL_CPU_OFFLOAD"),
    ):
        state = probe_context(ROOT, fill_ratio=0.9, verify_near_limit=True,
                              request=realistic(prompt, **kwargs))
        assert state["verdict"] == expected
        assert state["near_limit_32k_verified"] is False
    with pytest.raises(ValueError, match="réception 32K"):
        probe_context(ROOT, fill_ratio=0.6, verify_near_limit=True,
                      request=realistic(29000))


def test_probe_can_select_ornith_without_changing_default_model() -> None:
    ornith = "ornith-1.5:9b"
    seen: list[str] = []

    def request(url: str, *, payload: dict[str, Any] | None = None,
                timeout: float = 10) -> Any:
        if url.endswith("/api/tags"):
            return {"models": [_tag(ornith)]}
        if url.endswith("/api/generate"):
            assert payload is not None
            seen.append(payload["model"])
            return {"done": True, "model": ornith, "prompt_eval_count": 3000,
                    "response": "OK", "eval_count": 2,
                    "eval_duration": 1_000_000_000}
        return {"models": [{"name": ornith, "digest": _tag(ornith)["digest"], "size": 6 * 1024**3,
                            "size_vram": 6 * 1024**3, "context_length": 8192}]}

    result = probe_context(ROOT, 8192, model_alias="ornith-code", request=request)
    assert result["verdict"] == "FULL_GPU"
    assert result["model_alias"] == "ornith-code"
    assert seen == [ornith]
    with pytest.raises(ValueError, match="non autorisé"):
        probe_context(ROOT, 8192, model_alias="unknown-model", request=request)
    assert seen == [ornith]


@pytest.mark.parametrize("bad", [
    {"done": False},
    {"response": ""},
    {"response": None},
    {"response": 123},
    {"prompt_eval_count": True},
])
def test_probe_refuses_incomplete_or_invalid_generation(bad: dict[str, Any]) -> None:
    base = _server(8 * 1024**3)

    def request(url: str, **kwargs: Any) -> Any:
        result = base(url, **kwargs)
        return {**result, **bad} if url.endswith("/api/generate") else result

    with pytest.raises(ValueError):
        probe_context(ROOT, request=request)


def test_probe_rejects_impossible_gpu_residency() -> None:
    with pytest.raises(ValueError, match="taille résidente"):
        probe_context(ROOT, request=_server(9 * 1024**3))


@pytest.mark.parametrize("damage", ["tag_digest", "tag_absent", "quantization", "response_model",
                                    "resident_digest", "duplicate_resident", "ambiguous_name"])
def test_probe_refuses_misattributed_measurements(damage: str) -> None:
    base = _server(8 * 1024**3)

    def request(url: str, **kwargs: Any) -> Any:
        result = base(url, **kwargs)
        if url.endswith("/api/tags"):
            if damage == "tag_digest":
                result["models"][0]["digest"] = "0" * 64
            elif damage == "tag_absent":
                result["models"] = []
            elif damage == "quantization":
                result["models"][0]["details"]["quantization_level"] = "Q8_0"
        elif url.endswith("/api/generate") and damage == "response_model":
            result["model"] = "wrong:tag"
        elif url.endswith("/api/ps"):
            if damage == "resident_digest":
                result["models"][0]["digest"] = "0" * 64
            elif damage == "duplicate_resident":
                result["models"].append(dict(result["models"][0]))
            elif damage == "ambiguous_name":
                result["models"][0]["model"] = "wrong:tag"
        return result

    with pytest.raises(ValueError):
        probe_context(ROOT, request=request)
    if damage.startswith("tag_") or damage == "quantization":
        assert base.calls == []


@pytest.mark.parametrize("context", [0, False, 8192.0])
def test_probe_refuses_coerced_context_values(context: Any) -> None:
    request = _server(8 * 1024**3)
    with pytest.raises(ValueError, match="contexte autorisé"):
        probe_context(ROOT, context, request=request)
    assert request.calls == []


def test_probe_records_verified_identity_and_does_not_invent_missing_timing() -> None:
    result = probe_context(ROOT, request=_server(8 * 1024**3))
    assert result["model_digest"] == DIGEST
    assert result["identity_verified"] is True
    assert result["resident_model_count"] == 1
    assert result["thinking_requested"] is False
    assert result["output_tokens"] == 100
    assert result["total_seconds"] is None
    assert result["done_reason"] is None
