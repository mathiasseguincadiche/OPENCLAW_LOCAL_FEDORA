"""G05-T1 probe: offline checks of its pure helpers and of the committed evidence.

No OpenClaw, no Gateway, no network: the probe itself runs only on demand.
"""

from __future__ import annotations

import json
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/validation/probe_native_surfaces.py"
probe = runpy.run_path(str(SCRIPT))
EVIDENCE = ROOT / "docs/validation/evidence-g05-t1/probe-report.json"
REPORT = ROOT / "docs/validation/G05_T1_NATIVE_SURFACES.md"


def test_proc_net_addresses_are_decoded() -> None:
    assert probe["_address"]("0100007F", 4) == "127.0.0.1"
    assert probe["_address"]("00000000", 4) == "0.0.0.0"
    assert probe["_address"]("00000000000000000000000001000000", 6) == "::1"


def test_security_notice_is_dropped_and_text_bounded() -> None:
    text = "(node) SECURITY WARNING: upgrade\nINVALID_REQUEST: refused"
    assert probe["_quiet"](text) == "INVALID_REQUEST: refused"
    assert probe["_short"](b"a\n  b", 10) == "a b"
    assert len(probe["_short"]("x" * 500)) == 300


def test_probe_cannot_run_beside_a_real_ollama_or_promote_itself() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    assert "port 11434 occupé" in source
    assert '"physical_qualification": "NOT_RUN"' in source
    assert '"inference": "FAKE_OLLAMA_SYNTHETIC"' in source
    # The observer gates only synthetic markers; it is never an admission gate.
    assert source.count("G05-MARK-") >= 3


def test_evidence_is_synthetic_and_matches_the_report() -> None:
    raw = EVIDENCE.read_text(encoding="utf-8")
    assert "/tmp/" not in raw and "/home/" not in raw
    evidence = json.loads(raw)
    assert evidence["lot"] == "G05-T1"
    assert evidence["inference"] == "FAKE_OLLAMA_SYNTHETIC"
    assert evidence["physical_qualification"] == "NOT_RUN"
    held = [row for row in evidence["admission_paths"] if row["worker_lock_held_by_probe"]]
    assert len(held) == 3
    assert all(row["inference_while_worker_lock_held"] for row in held)  # R01 reproduced
    gated = [row for row in evidence["before_agent_run_gate"] if "marker" in row]
    assert gated and all(row["ollama_chat_requests"] == 0 for row in gated)
    assert evidence["auth"]["gateway_call_wrong_token"]["wrong"]["ok"] is False
    text = REPORT.read_text(encoding="utf-8")
    assert "R01 est reproduit sur données synthétiques" in text
    assert "`NOT_RUN`" in text
