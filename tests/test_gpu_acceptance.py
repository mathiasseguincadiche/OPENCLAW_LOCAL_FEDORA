from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from clawfedora.gpu_acceptance import benchmark, main


def test_benchmark_reports_only_measured_gpu_state_and_recommends_largest_full_gpu(
    tmp_path: Path,
) -> None:
    calls: list[int] = []

    def fake_probe(_root: Path, *, context_tokens: int, fill_ratio: float) -> dict[str, Any]:
        assert fill_ratio == 0.6
        calls.append(context_tokens)
        return {
            "context_tokens": context_tokens,
            "prompt_tokens": 1234,
            "prompt_fill_pct": 60.0,
            "allocated_context_tokens": context_tokens,
            "gpu_share_pct": 100.0 if context_tokens <= 16384 else 75.0,
            "resident_gib": 9.0,
            "resident_vram_gib": 9.0 if context_tokens <= 16384 else 6.75,
            "prompt_tokens_per_second": 230.0,
            "output_tokens_per_second": 21.2,
            "verdict": "FULL_GPU" if context_tokens <= 16384 else "PARTIAL_CPU_OFFLOAD",
        }

    result = benchmark(tmp_path, context_sizes=(8192, 16384, 32768), probe=fake_probe)
    assert calls == [8192, 16384, 32768]
    assert result["recommended_full_gpu_context"] == 16384
    assert result["cloud_used"] is False
    assert result["config_modified"] is False
    assert len(result["results"]) == 3


def test_gpu_benchmark_refuses_unknown_and_non_measured_verdicts(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="contextes autorisés"):
        benchmark(tmp_path, context_sizes=(500_000,), probe=lambda *a, **kw: {})
    with pytest.raises(ValueError, match="non certifiable"):
        benchmark(
            tmp_path, context_sizes=(8192,),
            probe=lambda *a, **kw: {"verdict": "SUPER_FAST"},
        )


def test_gpu_benchmark_dry_run_never_calls_model(tmp_path: Path, capsys: Any) -> None:
    assert main(["--root", str(tmp_path), "--contexts", "16384,32768"]) == 0
    output = capsys.readouterr().out
    assert '"model_calls": 0' in output
    assert '"config_modified": false' in output
    assert '"cloud_used": false' in output


def test_near_limit_context_qualification_requires_real_fill_and_allocation(
    tmp_path: Path,
) -> None:
    def measured(
        _root: Path, *, context_tokens: int, fill_ratio: float,
    ) -> dict[str, Any]:
        assert fill_ratio == 0.9
        return {
            "context_tokens": context_tokens,
            "prompt_tokens": round(context_tokens * 0.9),
            "prompt_fill_pct": 90.0,
            "allocated_context_tokens": context_tokens,
            "gpu_share_pct": 100.0,
            "resident_gib": 9.1,
            "resident_vram_gib": 9.1,
            "prompt_tokens_per_second": 140.0,
            "output_tokens_per_second": 18.5,
            "verdict": "FULL_GPU",
        }

    passed = benchmark(tmp_path, context_sizes=(16384,), near_limit=True, probe=measured)
    assert passed["qualified_near_limit_context"] == 16384
    assert passed["results"][0]["near_limit_qualified"] is True
    provisional = benchmark(
        tmp_path, context_sizes=(16384,), near_limit=False,
        probe=lambda _root, *, context_tokens, fill_ratio: {
            **measured(_root, context_tokens=context_tokens, fill_ratio=0.9),
        },
    )
    assert provisional["qualified_near_limit_context"] is None
    assert provisional["recommended_context_is_provisional"] is True


@pytest.mark.parametrize("bad_fill, bad_alloc", [(10.0, 32768), (90.0, 8192), (90.0, 65536)])
def test_near_limit_rejects_false_full_gpu_evidence(
    tmp_path: Path, bad_fill: float, bad_alloc: int,
) -> None:
    def misleading(_root: Path, *, context_tokens: int, fill_ratio: float) -> dict[str, Any]:
        return {
            "context_tokens": context_tokens,
            "prompt_fill_pct": bad_fill,
            "allocated_context_tokens": bad_alloc,
            "verdict": "FULL_GPU",
        }

    result = benchmark(tmp_path, context_sizes=(32768,), near_limit=True, probe=misleading)
    assert result["qualified_near_limit_context"] is None
    assert result["results"][0]["near_limit_qualified"] is False


def test_near_limit_dry_run_never_calls_a_model(tmp_path: Path, capsys: Any) -> None:
    assert main(["--root", str(tmp_path), "--contexts", "32768", "--near-limit"]) == 0
    output = capsys.readouterr().out
    assert '"model_calls": 0' in output
    assert '"near_limit_requested": true' in output


def test_all_models_are_benchmarked_separately_without_remote_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any,
) -> None:
    import json

    from clawfedora import gpu_acceptance

    calls: list[str] = []

    def fake_benchmark(
        _repo: Path, *, context_sizes: tuple[int, ...],
        near_limit: bool, model_alias: str,
    ) -> dict[str, Any]:
        assert context_sizes == (8192,)
        assert near_limit is False
        calls.append(model_alias)
        return {"model_alias": model_alias, "cloud_used": False,
                "config_modified": False}

    (tmp_path / ".openclaw-fedora-runtime").touch()
    monkeypatch.setattr(gpu_acceptance, "load_settings", lambda _: None)
    monkeypatch.setattr(gpu_acceptance, "require_storage", lambda *_args: None)
    monkeypatch.setattr(gpu_acceptance, "benchmark", fake_benchmark)
    assert main(["--root", str(tmp_path), "--contexts", "8192", "--runtime-root", str(tmp_path),
                 "--models", "all", "--apply"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert calls == ["qwen-max", "ornith-code", "gemma-expert"]
    assert output["cloud_used"] is False
    assert output["config_modified"] is False
    assert set(output["benchmarks"]) == {"qwen-max", "ornith-code", "gemma-expert"}


def test_all_models_dry_run_is_inert(tmp_path: Path, capsys: Any) -> None:
    import json

    assert main(["--root", str(tmp_path), "--models", "all"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["model_calls"] == 0
    assert output["models"] == ["qwen-max", "ornith-code", "gemma-expert"]
    assert output["config_modified"] is False


def test_e11_refuses_duplicate_or_misattributed_context(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="contextes autorisés"):
        benchmark(
            tmp_path, context_sizes=(8192, 8192),
            probe=lambda *args, **kwargs: pytest.fail("unexpected probe"),
        )
    with pytest.raises(ValueError, match="contexte mesuré différent"):
        benchmark(
            tmp_path, context_sizes=(8192,),
            probe=lambda *args, **kwargs: {
                "context_tokens": 16384, "verdict": "FULL_GPU",
            },
        )


@pytest.mark.parametrize("changes", [
    {"prompt_tokens": 6553, "prompt_fill_pct": 80.0},
    {"prompt_tokens": 8192 - 128},
    {"gpu_share_pct": 99.9},
    {"prompt_tokens": None},
])
def test_e11_near_limit_requires_raw_token_count_and_full_gpu(
    tmp_path: Path, changes: dict[str, Any],
) -> None:
    def probe(*args: Any, **kwargs: Any) -> dict[str, Any]:
        return {
            "context_tokens": 8192,
            "allocated_context_tokens": 8192,
            "prompt_tokens": 7000,
            "prompt_fill_pct": 85.4,
            "gpu_share_pct": 100.0,
            "verdict": "FULL_GPU",
            **changes,
        }

    result = benchmark(tmp_path, context_sizes=(8192,), near_limit=True, probe=probe)
    assert result["qualified_near_limit_context"] is None
    assert result["recommended_context_is_provisional"] is True


def test_64k_is_explicit_and_never_part_of_default_plan(tmp_path: Path, capsys: Any) -> None:
    import json

    assert main(["--root", str(tmp_path)]) == 0
    assert json.loads(capsys.readouterr().out)["contexts"] == [8192, 16384, 32768]
    assert main(["--root", str(tmp_path), "--contexts", "65536", "--near-limit"]) == 0
    planned = json.loads(capsys.readouterr().out)
    assert planned["contexts"] == [65536]
    assert planned["model_calls"] == 0
    assert planned["config_modified"] is False


def test_64k_measurement_preserves_identity_and_timing(tmp_path: Path) -> None:
    def fake(*args: Any, **kwargs: Any) -> dict[str, Any]:
        assert kwargs["context_tokens"] == 65536
        return {
            "context_tokens": 65536, "allocated_context_tokens": 65536,
            "prompt_tokens": 58000, "prompt_fill_pct": 88.5,
            "gpu_share_pct": 100.0, "verdict": "FULL_GPU",
            "identity_verified": True, "model_digest": "a" * 64,
            "resident_model_count": 1, "thinking_requested": False,
            "total_seconds": 55.25, "output_tokens": 32, "done_reason": "stop",
        }

    report = benchmark(tmp_path, context_sizes=(65536,), near_limit=True, probe=fake)
    row = report["results"][0]
    assert row["model_digest"] == "a" * 64
    assert row["total_seconds"] == 55.25
    assert row["identity_verified"] is True
    assert row["output_tokens"] == 32
    assert report["qualified_near_limit_context"] == 65536
    assert report["recommendation_requires_human_approval"] is True
