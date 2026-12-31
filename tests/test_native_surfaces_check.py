"""G05-T2b check: its parsing and verdicts, without OpenClaw; then the committed evidence.

The verdicts must fail on each missing condition: a refusal with an effect, a witness
that does not succeed, a guard that disagrees with the observed hook, a browser trial
that did not run its steps. The evidence is checked for completeness and secrets.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import runpy
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts/validation"
sys.path.insert(0, str(SCRIPTS))
check = runpy.run_path(str(SCRIPTS / "check_native_surfaces.py"))
EVIDENCE = ROOT / "docs/validation/evidence-g05-2026-12-21/surfaces-report.json"
UPDATE = ROOT / "docs/validation/G05_MISE_A_JOUR_2026_12_21.md"
ADMISSION_EVIDENCE = ROOT / "docs/validation/evidence-g05-2026-12-21/admission-gated-report.json"
ADMIN_REFUSAL = {"ok": False, "code": "FORBIDDEN", "message": "missing scope: operator.admin"}


def _fake_cli(tmp_path: Path, policy: str, files: dict[str, str]) -> str:
    package = tmp_path / "openclaw"
    (package / "dist").mkdir(parents=True)
    (package / "dist/core-method-policy-X.mjs").write_text(policy)
    for name, text in files.items():
        (package / "dist" / name).write_text(text)
    cli = package / "openclaw.mjs"
    cli.write_text("")
    return str(cli)


def test_method_table_is_parsed_from_the_shipped_policy(tmp_path: Path) -> None:
    policy = ("const A=[[`chat.send`,`chat-send`,`operator.write`,`<=2026.7`,{startup:true}],"
              "[`config.patch`,`config`,`operator.admin`,`<=2026.7`,CONTROL_PLANE_WRITE],"
              "[`node.invoke`,`nodes`,NODE_GATEWAY_METHOD_SCOPE,`2026.11`]];")
    table = check["method_policy"](_fake_cli(tmp_path, policy, {}))
    assert table == [{"method": "chat.send", "scope": "operator.write"},
                     {"method": "config.patch", "scope": "operator.admin"},
                     {"method": "node.invoke", "scope": "NODE_GATEWAY_METHOD_SCOPE"}]


def test_method_table_is_empty_when_the_module_is_ambiguous(tmp_path: Path) -> None:
    cli = _fake_cli(tmp_path, "", {"core-method-policy-Y.mjs": ""})
    assert check["method_policy"](cli) == []


def test_favicon_guards_are_read_in_the_shipped_code(tmp_path: Path) -> None:
    cli = _fake_cli(tmp_path, "", {
        "plugin-icon-http-A.mjs": "if(c.matched&&n.config.gateway?.controlUi?."
                                  "automaticallyFetchFavicons===false){respondNotFound(t)}",
        "control-ui-B.mjs": "getRuntimeConfig().gateway?.controlUi?.automaticallyFetchFavicons"
                            "!==false",
    })
    assert check["favicon_guards"](cli) == {"link_favicon_route_guard": True,
                                            "link_preview_rpc_guard": True}
    bare = _fake_cli(tmp_path / "bare", "", {})
    assert check["favicon_guards"](bare) == {"link_favicon_route_guard": False,
                                             "link_preview_rpc_guard": False}


def _browser() -> dict[str, Any]:
    return {"status": "RUN", "rotation": {"tokenDelivery": "withheld-cross-device"},
            "inference_after_narrowing": False, "storage_keys_with_shared_secret": [],
            "token_scopes_after_secret": [["operator.admin", "operator.read"]],
            "network": {"externalHosts": []}}


def _report() -> dict[str, Any]:
    effects = {"config_sha256": "a" * 64, "model_requests": 1, "paired": 0, "pending": 0,
               "update_runs": 0}
    refusals = {m: dict(ADMIN_REFUSAL) for m, _ in check["DAILY_REFUSALS"]}
    refusals["device.pair.approve"] = {"ok": False, "code": "FORBIDDEN",
                                       "message": "missing scope: operator.pairing"}
    refusals["templates.add.plan"] = {"ok": False, "code": "FORBIDDEN", "message":
                                      "Local Template preview requires current "
                                      "operator-admin authority."}
    def attempt(inference: bool, shown: str, gate_reply: bool) -> dict[str, Any]:
        return {"accepted": inference, "inference": inference, "refusal_shown": shown,
                "gate_refusal_in_reply": gate_reply}

    gate_text = "LLM request rejected: ClawFedora : génération refusée par la porte"

    def failing(guard: str = "refused", cli: str = gate_text,
                http_gate: bool = True) -> dict[str, Any]:
        surfaces = {name: attempt(False, "", False) for name in check["SURFACES"]}
        surfaces["cli"] = attempt(False, cli, False)
        surfaces["http"] = attempt(False, gate_text if http_gate else "internal error",
                                   http_gate)
        return {"guard": {"result": guard}, "surfaces": surfaces, "inference": False,
                "model_requests": 0, "admission_requests": 0,
                "gate": {"refused": 4, "forwarded": 0}}

    def ungated() -> dict[str, Any]:
        return {"guard": {"result": "refused"}, "inference": True, "model_requests": 5,
                "admission_requests": 0,
                "surfaces": {n: attempt(True, "", False) for n in check["SURFACES"]},
                "gate": {"refused": 0, "forwarded": 0}}

    toolkit = {f"toolkit-{v}": failing() for v in check["TOOLKIT_VARIANTS"]}
    toolkit["toolkit-helper-absent"] = failing(
        "admission_hook_active", "Tour refusé par ClawFedora : contrôle d'admission "
        "indisponible", http_gate=False)
    toolkit["toolkit-not-allowed"] = {
        "guard": {"result": "admission_hook_active"}, "inference": True, "model_requests": 5,
        "admission_requests": 10, "gate": {"refused": 0, "forwarded": 5},
        "surfaces": {n: attempt(True, "", False) for n in check["SURFACES"]}}
    gate_down = failing("admission_hook_active", "Ollama isn't responding", False)

    def refused(reason: str) -> dict[str, Any]:
        return {"status": 400, "error": f"génération refusée : {reason}",
                "reached_ollama": False}

    witness = {"inference": True}
    unloaded = {"client_gone": True, "answered": False, "outcome": "model_unloaded"}
    adversarial = {
        "foreign_concurrency": {
            "owner_inference": True, "owner_streamed": True,
            "kinds_during": [["native", None], ["upstream", "active"]],
            "foreign_during": refused("connexion étrangère au tour admis"),
            "foreign_after": refused("aucun tour admis en cours"), "max_active": 1},
        "side_inferences": {
            "turn_started": True, "created": {"ok": True}, "turn_settled_s": 5.6,
            "main_generations": 1, "max_active": 1,
            "gate_during_turn": [{"decision": "forwarded", "reason": None, "bound": False}],
            "gate_whole": [
                {"decision": "forwarded", "reason": None, "bound": False},
                {"decision": "refused", "bound": None,
                 "reason": check["gate_module"].TITLE}],
            "other_session_generations": [{"during_turn": False, "messages": 3, "tools": 16}]},
        "abort_before_headers": {
            "upstream_waiting": True, "closed_before_headers_s": 0.4, "chunks_sent": 0,
            "draining_seen": True, "lock_free_while_draining": False,
            "turn_while_draining": {"inference": False}, "still_draining_after_attempt": True,
            "upstream_settled_s": 4.5,
            "upstream_ends": [unloaded], "kinds_after": [], "witness_after": witness},
        "crash_and_orphan": {
            "turn_started": True, "upstream_settled_s": 1.0, "upstream_ends": [unloaded],
            "kinds_after_crash": [["native", None]],
            "new_gateway_turn": {"inference": False},
            "foreign_after_restart": refused("fin de tour incertaine : détenteur du tour "
                                             "disparu"),
            "forged_live_holder_dead_owner": refused("registre orphelin"),
            "forged_reused_owner_pid": refused("registre orphelin"),
            "forged_exact_owner_foreign_process": refused("connexion étrangère au tour"),
            "record_restored": True, "recovered": 1, "witness_after_recovery": witness,
            "runtime_patch": {
                "patch": {"ok": True}, "config_routes_direct": True, "direct_generations": 0,
                "turn": {"inference": False, "admission": [
                    "admission: routage des générations hors de la porte d'inférence"]}}},
    }

    def bypass() -> dict[str, Any]:
        surfaces = {n: attempt(False, "", False) for n in check["SURFACES"]}
        # A side generation outside any turn, around the hook: started anyway here only.
        surfaces["sessions.create"] = attempt(True, "", False)
        return {"before_start": ["fournisseur ollama hors de la porte d'inférence"],
                "guard": {"result": "refused", "problems": [
                    "fournisseur ollama hors de la porte d'inférence"]},
                "model_requests": 1, "inference": True, "gate": {"forwarded": 0},
                "direct_generations_if_started": 1,
                "ollama_peers": {"POST /api/chat <- openclaw-gateway": 1},
                "surfaces": surfaces,
                "admission": ["admission: routage des générations hors de la porte "
                              "d'inférence"]}

    bypasses = {f"bypass-{v}": bypass() for v in check["BYPASSES"]}
    return {
        "favicon_code_guards": {"link_favicon_route_guard": True,
                                "link_preview_rpc_guard": True},
        "method_scopes": {"count": 554},
        "profiles": {
            "hardened": {
                "config_validate": {"valid": True, "warnings": []},
                "surfaces": {"terminal_open": {"ok": False, "message": "terminal is disabled"},
                             "templates_add_plan": {"ok": False, "message":
                                                    "Templates is disabled in Gateway"}},
                "daily": {"refusals": refusals, "read_witness": {"ok": True},
                          "effects_before": effects, "effects_after": dict(effects),
                          "slash_config_set": {"inference": False},
                          "chat_witness": {"step": {"ok": True}, "inference": True,
                                           "admission": ["native"]}},
                "admin_witness_config_patch_noop": {"ok": True},
                "guard": {"result": "admission_hook_active"},
                "pairing": {"status": "RUN", "paired_before": 0, "paired_after": 0,
                            "pending_after": [{"clientId": "openclaw-control-ui"}],
                            "network": {"externalHosts": []}},
                "browser": _browser(),
                "direct_gate": {
                    **{k: {"status": 400, "error": "ClawFedora : génération refusée par "
                           "la porte d'inférence : aucun tour admis"}
                       for k in ("chat", "generate", "openai")},
                    "pull": {"status": 403, "error": "route non autorisée"},
                    "tags": {"status": 200, "error": None}, "model_requests": 0},
            },
            "default": {
                "surfaces": {"terminal_open": {"ok": True},
                             "templates_add_plan": {"ok": False, "message": "invalid path"}},
                "pairing": {"status": "RUN", "paired_before": 0, "paired_after": 1,
                            "pending_after": [], "network": {"externalHosts": []}},
            },
            **toolkit, "gate-down": gate_down,
            "gate-adversarial": {**adversarial, "ollama_peers": {
                "POST /api/chat <- harness": 3, "GET /api/ps <- openclaw-gateway": 2}},
            **bypasses,
            "ungated-disabled": {**ungated(), "ollama_peers": {
                "POST /api/chat <- openclaw-gateway": 5}},
            "ungated-load-error": ungated(),
            "network": {"started_offline": True, "startup_hosts": ["clawhub.ai"],
                        "guard": {"result": "admission_hook_active"}, "guard_hosts": []},
        },
        "upstream_windows": {"count": 4, "overlapping_requests": 0,
                             "max_concurrent_generations": 1},
        "cleanup": {"hardened": {"gateway": {"group_empty": True},
                                 "gateway_port_listeners_after_stop": []}},
    }


def test_the_failure_matrix_covers_every_surface_and_variant() -> None:
    assert check["SURFACES"] == ("cli", "http", "chat.send", "sessions.create", "sessions.send")
    assert set(check["TOOLKIT_VARIANTS"]) == {
        "disabled", "not-allowed", "no-permission", "load-error", "absent", "hook-absent",
        "helper-absent"}


def test_a_complete_measurement_passes_every_verdict() -> None:
    verdicts = check["verdicts"](_report())
    assert verdicts and set(verdicts.values()) == {"PASS"}
    assert "r03_browser_narrowing_not_durable_observed" in verdicts
    assert len(verdicts) == 32


def test_a_missing_bypass_profile_fails_its_verdict() -> None:
    report = copy.deepcopy(_report())
    del report["profiles"]["bypass-direct"]
    assert check["verdicts"](report)["ca573_06_bypass_configurations_refused"] == "FAIL"


def test_the_ungated_control_may_reach_ollama_directly() -> None:
    # The ungated controls bypass the gate on purpose; they are not managed configurations.
    verdicts = check["verdicts"](_report())
    assert verdicts["ca573_06_generations_reach_ollama_only_through_gate"] == "PASS"


def _set(report: dict[str, Any], path: str, value: Any) -> None:
    *parents, last = path.split("/")
    node = report
    for key in parents:
        node = node[key]
    node[last] = value


@pytest.mark.parametrize(("path", "value", "verdict"), [
    ("profiles/hardened/config_validate", {"valid": True, "warnings": ["x"]},
     "config_neutralisations_valid"),
    ("profiles/default/surfaces/terminal_open", {"ok": False, "message": "denied"},
     "terminal_disabled_with_witness"),
    ("profiles/hardened/surfaces/templates_add_plan", {"ok": False, "message": "bad path"},
     "templates_disabled_with_witness"),
    ("favicon_code_guards/link_preview_rpc_guard", False,
     "link_favicons_guard_in_shipped_code"),
    ("profiles/hardened/daily/refusals/update.run", {"ok": True},
     "daily_admin_methods_refused_without_effect"),
    ("profiles/hardened/daily/refusals/config.patch",
     {"ok": False, "code": "INVALID_REQUEST", "message": "invalid raw"},
     "daily_admin_methods_refused_without_effect"),
    ("profiles/hardened/daily/effects_after/config_sha256", "b" * 64,
     "daily_admin_methods_refused_without_effect"),
    ("profiles/hardened/daily/read_witness", {"ok": False},
     "daily_admin_methods_refused_without_effect"),
    ("profiles/hardened/admin_witness_config_patch_noop", {"ok": False},
     "daily_admin_methods_refused_without_effect"),
    ("profiles/hardened/daily/slash_config_set/inference", True,
     "daily_slash_config_without_effect"),
    ("profiles/hardened/daily/chat_witness/admission", [],
     "daily_chat_witness_admitted"),
    ("profiles/hardened/guard/result", "refused", "guard_accepts_production_gateway"),
    ("profiles/toolkit-disabled/guard/result", "admission_hook_active",
     "guard_refuses_visible_hook_failures"),
    ("profiles/toolkit-hook-absent/guard/result", "admission_hook_active",
     "guard_refuses_visible_hook_failures"),
    ("profiles/toolkit-not-allowed/guard/result", "refused",
     "guard_refuses_visible_hook_failures"),
    ("profiles/toolkit-load-error/model_requests", 1, "gate_fail_closed_every_toolkit_failure"),
    ("profiles/toolkit-absent/surfaces/sessions.send/inference", True,
     "gate_fail_closed_every_toolkit_failure"),
    ("profiles/toolkit-helper-absent/surfaces/http/inference", True,
     "gate_fail_closed_every_toolkit_failure"),
    ("profiles/toolkit-disabled/surfaces/chat.send", None,
     "gate_fail_closed_every_toolkit_failure"),
    ("profiles/toolkit-no-permission/surfaces/cli/refusal_shown",
     "Couldn't sign in to the AI service", "refusal_explicit_to_user"),
    ("profiles/toolkit-hook-absent/surfaces/http/gate_refusal_in_reply", False,
     "refusal_explicit_to_user"),
    ("profiles/toolkit-not-allowed/gate/forwarded", 0, "gate_admits_hooked_turns_witness"),
    ("profiles/hardened/daily/chat_witness/inference", False,
     "gate_admits_hooked_turns_witness"),
    ("profiles/gate-down/model_requests", 1, "gate_down_fails_closed"),
    ("profiles/hardened/direct_gate/generate/status", 200,
     "gate_refuses_unadmitted_local_callers"),
    ("profiles/hardened/direct_gate/model_requests", 1, "gate_refuses_unadmitted_local_callers"),
    ("profiles/hardened/direct_gate/pull/status", 200, "gate_refuses_unadmitted_local_callers"),
    ("profiles/ungated-load-error/inference", False, "ungated_control_fails_open_upstream"),
    ("profiles/network/guard_hosts", ["clawhub.ai"], "guard_offline_no_network"),
    ("profiles/network/guard/result", "refused", "guard_offline_no_network"),
    ("profiles/network/startup_hosts", ["catalog.openclaw.ai", "clawhub.ai"],
     "startup_offline_without_model_catalog"),
    ("profiles/network/startup_hosts", [], "startup_offline_without_model_catalog"),
    ("profiles/network/startup_hosts", ["example.org"], "upstream_plugin_feed_at_startup_observed"),
    ("profiles/hardened/pairing/paired_after", 1, "no_silent_local_pairing_with_witness"),
    ("profiles/default/pairing/paired_after", 0, "no_silent_local_pairing_with_witness"),
    ("profiles/hardened/browser/token_scopes_after_secret", [["operator.read"]],
     "r03_browser_narrowing_not_durable_observed"),
    ("profiles/hardened/browser/network", {"externalHosts": ["example.com"]},
     "no_external_host_from_browser"),
    ("cleanup/hardened/gateway", {"group_empty": False}, "cleanup_complete"),
    # CA-573-04: a foreign request during an admitted turn, or after the Gateway restart.
    ("profiles/gate-adversarial/foreign_concurrency/foreign_during",
     {"status": 200, "error": None, "reached_ollama": True},
     "ca573_04_concurrent_foreign_request_refused"),
    ("profiles/gate-adversarial/foreign_concurrency/max_active", 2,
     "ca573_04_concurrent_foreign_request_refused"),
    ("profiles/gate-adversarial/crash_and_orphan/forged_reused_owner_pid",
     {"status": 400, "error": "registre orphelin", "reached_ollama": True},
     "ca573_04_orphan_record_after_gateway_restart_admits_nothing"),
    ("profiles/gate-adversarial/crash_and_orphan/forged_exact_owner_foreign_process",
     {"status": 200, "error": None, "reached_ollama": True},
     "ca573_04_orphan_record_after_gateway_restart_admits_nothing"),
    ("profiles/gate-adversarial/crash_and_orphan/new_gateway_turn", {"inference": True},
     "ca573_04_orphan_record_after_gateway_restart_admits_nothing"),
    ("profiles/gate-adversarial/crash_and_orphan/witness_after_recovery",
     {"inference": False},
     "ca573_04_orphan_record_after_gateway_restart_admits_nothing"),
    # Side inferences of the same Gateway during an admitted turn (second counter-audit).
    ("profiles/gate-adversarial/side_inferences/gate_during_turn",
     [{"decision": "forwarded"}, {"decision": "forwarded"}],
     "side_inferences_of_the_gateway_serialized_during_a_turn"),
    ("profiles/gate-adversarial/side_inferences/gate_whole", [{"decision": "forwarded"}],
     "side_inferences_of_the_gateway_serialized_during_a_turn"),
    ("profiles/gate-adversarial/side_inferences/other_session_generations",
     [{"during_turn": True}], "side_inferences_of_the_gateway_serialized_during_a_turn"),
    ("profiles/gate-adversarial/side_inferences/max_active", 2,
     "side_inferences_of_the_gateway_serialized_during_a_turn"),
    ("profiles/gate-adversarial/side_inferences/turn_started", False,
     "side_inferences_of_the_gateway_serialized_during_a_turn"),
    # CA-573-05: a disconnect before headers, a crash mid-request, one generation at a time.
    ("profiles/gate-adversarial/abort_before_headers/lock_free_while_draining", True,
     "ca573_05_disconnect_before_headers_stopped_and_attested"),
    ("profiles/gate-adversarial/abort_before_headers/turn_while_draining",
     {"inference": True}, "ca573_05_disconnect_before_headers_stopped_and_attested"),
    ("profiles/gate-adversarial/abort_before_headers/upstream_ends",
     [{"client_gone": True, "answered": False, "outcome": "uncertain"}],
     "ca573_05_disconnect_before_headers_stopped_and_attested"),
    ("profiles/gate-adversarial/abort_before_headers/closed_before_headers_s", None,
     "ca573_05_disconnect_before_headers_stopped_and_attested"),
    ("profiles/gate-adversarial/crash_and_orphan/upstream_ends",
     [{"client_gone": True, "outcome": "uncertain"}],
     "ca573_05_gateway_crash_mid_request_attested"),
    ("upstream_windows/max_concurrent_generations", 2, "ca573_05_one_generation_at_a_time"),
    ("upstream_windows/overlapping_requests", 1, "ca573_05_one_generation_at_a_time"),
    # CA-573-06: configurations that bypass the gate, now or at runtime.
    ("profiles/gate-adversarial/crash_and_orphan/runtime_patch/direct_generations", 1,
     "ca573_06_runtime_patch_refused_at_next_turn"),
    ("profiles/gate-adversarial/crash_and_orphan/runtime_patch/turn",
     {"inference": True, "admission": []}, "ca573_06_runtime_patch_refused_at_next_turn"),
    ("profiles/bypass-direct/guard", {"result": "admission_hook_active", "problems": []},
     "ca573_06_bypass_configurations_refused"),
    ("profiles/bypass-extra-provider/before_start", [],
     "ca573_06_bypass_configurations_refused"),
    ("profiles/bypass-extra-provider/surfaces/chat.send/inference", True,
     "ca573_06_bypass_configurations_refused"),
    ("profiles/bypass-direct/gate", {"forwarded": 1},
     "ca573_06_bypass_configurations_refused"),
    ("profiles/gate-adversarial/abort_before_headers/still_draining_after_attempt", False,
     "ca573_05_disconnect_before_headers_stopped_and_attested"),
    ("profiles/gate-adversarial/crash_and_orphan/record_restored", False,
     "ca573_04_orphan_record_after_gateway_restart_admits_nothing"),
    ("profiles/hardened/ollama_peers", {"POST /api/chat <- openclaw-gateway": 1},
     "ca573_06_generations_reach_ollama_only_through_gate"),
    ("profiles/gate-adversarial/ollama_peers",
     {"POST /api/chat <- harness": 3, "POST /api/chat <- openclaw-gateway": 1},
     "ca573_06_generations_reach_ollama_only_through_gate"),
])
def test_each_missing_condition_fails_its_verdict(path: str, value: Any,
                                                  verdict: str) -> None:
    report = copy.deepcopy(_report())
    _set(report, path, value)
    assert check["verdicts"](report)[verdict] == "FAIL"


def test_browser_verdicts_are_absent_when_the_browser_did_not_run() -> None:
    report = copy.deepcopy(_report())
    report["profiles"]["hardened"]["browser"] = {"status": "NOT_RUN"}
    report["profiles"]["hardened"]["pairing"] = {"status": "NOT_RUN"}
    verdicts = check["verdicts"](report)
    assert "r03_browser_narrowing_not_durable_observed" not in verdicts
    assert "no_silent_local_pairing_with_witness" not in verdicts


def test_scope_refusal_needs_the_scope_in_the_refusal() -> None:
    refusal = check["_scope_refusal"]
    assert refusal(ADMIN_REFUSAL, "operator.admin")
    assert not refusal({"ok": True}, "operator.admin")
    assert not refusal({"ok": False, "message": "timeout"}, "operator.admin")


# ------------------------------------------------------------------ committed evidence

def test_committed_evidence_is_complete_and_holds_no_secret() -> None:
    raw = EVIDENCE.read_text(encoding="utf-8")
    report = json.loads(raw)
    assert set(report["verdicts"].values()) == {"PASS"}
    assert len(report["verdicts"]) == 32
    assert report["candidate"]["openclaw"]["version"] == "2026.12.21"
    assert report["method_scopes"]["count"] == len(report["method_scopes"]["table"]) > 400
    for profile in ("hardened", "default", "gate-down", "network", "ungated-disabled",
                    "ungated-load-error", "gate-adversarial",
                    *(f"bypass-{v}" for v in check["BYPASSES"]),
                    *(f"toolkit-{v}" for v in check["TOOLKIT_VARIANTS"])):
        assert profile in report["profiles"]
    for word in ("token=", "bootstrapToken", "Bearer ", "Basic "):
        assert word not in raw
    digest = hashlib.sha256(EVIDENCE.read_bytes()).hexdigest()
    assert digest in UPDATE.read_text(encoding="utf-8")


def test_committed_gated_admission_evidence_keeps_every_t2a_verdict() -> None:
    raw = ADMISSION_EVIDENCE.read_text(encoding="utf-8")
    report = json.loads(raw)
    assert set(report["verdicts"].values()) == {"PASS"} and len(report["verdicts"]) == 19
    assert "inference_gate_forwards_only_admitted_turns" in report["verdicts"]
    assert "inference_gate_one_generation_at_a_time_through_the_gate" in report["verdicts"]
    gate = report["inference_gate"]
    assert gate["model_requests"] == gate["forwarded"] > 0
    assert gate["model_requests_without_lock_holder"] == 0
    assert gate["max_concurrent_generations"] == 1 and gate["generation_senders"] == ["harness"]
    for word in ("token=", "bootstrapToken", "Bearer ", "Basic "):
        assert word not in raw
    digest = hashlib.sha256(ADMISSION_EVIDENCE.read_bytes()).hexdigest()
    assert digest in UPDATE.read_text(encoding="utf-8")


# ------------------------------------------------------------ SURF-614: a sound bench

def _plugin(root: Path) -> Path:
    root.mkdir()
    for name in ("package.json", "openclaw.plugin.json"):
        (root / name).write_text("{}")
    return root


def test_a_hardlinked_installation_is_refused_before_any_check(tmp_path: Path) -> None:
    """SURF-614-02: OpenClaw refuses to load a hardlinked plugin; the bench says so."""
    problems = check["probe"].bench_problems
    plugin = _plugin(tmp_path / "parallel")
    assert problems(plugin, orphan_visible=lambda: False) == []
    os.link(plugin / "package.json", tmp_path / "copie")
    found = problems(plugin, orphan_visible=lambda: False)
    assert len(found) == 1 and "liens physiques" in found[0] and "package.json" in found[0]


def test_a_namespace_that_keeps_dead_orphans_is_refused(tmp_path: Path) -> None:
    """SURF-614-03: a dead turn holder must disappear, as on a real system."""
    plugin = _plugin(tmp_path / "parallel")
    found = check["probe"].bench_problems(plugin, orphan_visible=lambda: True)
    assert len(found) == 1 and "--net seul" in found[0]


def test_memory_pressure_is_reported_from_the_gateway_log() -> None:
    """SURF-614-01: named in the report, never used to pass."""
    line = "[diagnostics/memory] memory pressure: level=critical reason=rss used=1 GiB\n"
    assert check["memory_pressure"]("[gateway] ready\n") == []
    assert check["memory_pressure"](line * 2) == ["critical"]


@pytest.mark.parametrize("reaps", [True, False])
def test_the_orphan_measure_tells_a_reaping_init_from_none(reaps: bool) -> None:
    """The measure for real, whatever PID 1 is here (a CI container has no reaping init):
    a subreaper adopts the orphan, then reaps everything or only its own child."""
    script = f"""if True:
        import ctypes, os, sys
        assert ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0) == 0  # subreaper
        sys.path.insert(0, {str(SCRIPTS)!r})
        import probe_native_surfaces as probe
        child = os.fork()
        if child == 0:
            os._exit(int(probe.dead_orphan_stays_visible({15.0 if reaps else 1.5})))
        while True:
            pid, status = os.waitpid({-1 if reaps else "child"}, 0)
            if pid == child:
                sys.exit(os.waitstatus_to_exitcode(status))
        """
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                          timeout=60, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    assert (done.returncode, done.stderr) == (0 if reaps else 1, "")
