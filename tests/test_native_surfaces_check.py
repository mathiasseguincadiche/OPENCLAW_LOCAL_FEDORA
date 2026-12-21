"""G05-T2b check: its parsing and verdicts, without OpenClaw; then the committed evidence.

The verdicts must fail on each missing condition: a refusal with an effect, a witness
that does not succeed, a guard that disagrees with the observed hook, a browser trial
that did not run its steps. The evidence is checked for completeness and secrets.
"""

from __future__ import annotations

import copy
import hashlib
import json
import runpy
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts/validation"
sys.path.insert(0, str(SCRIPTS))
check = runpy.run_path(str(SCRIPTS / "check_native_surfaces.py"))
EVIDENCE = ROOT / "docs/validation/evidence-g05-t2b/surfaces-report.json"
REPORT = ROOT / "docs/validation/G05_T2B_NATIVE_SURFACES.md"
ADMISSION_EVIDENCE = ROOT / "docs/validation/evidence-g05-t2b/admission-gated-report.json"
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
            "ungated-disabled": ungated(), "ungated-load-error": ungated(),
            "network": {"started_offline": True, "startup_hosts": ["clawhub.ai"],
                        "guard": {"result": "admission_hook_active"}, "guard_hosts": []},
        },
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
    assert len(report["verdicts"]) == 23
    assert report["candidate"]["openclaw"]["version"] == "2026.12.7"
    assert report["method_scopes"]["count"] == len(report["method_scopes"]["table"]) > 400
    for profile in ("hardened", "default", "gate-down", "network", "ungated-disabled",
                    "ungated-load-error", *(f"toolkit-{v}" for v in check["TOOLKIT_VARIANTS"])):
        assert profile in report["profiles"]
    for word in ("token=", "bootstrapToken", "Bearer ", "Basic "):
        assert word not in raw
    digest = hashlib.sha256(EVIDENCE.read_bytes()).hexdigest()
    assert digest in REPORT.read_text(encoding="utf-8")


def test_committed_gated_admission_evidence_keeps_every_t2a_verdict() -> None:
    raw = ADMISSION_EVIDENCE.read_text(encoding="utf-8")
    report = json.loads(raw)
    assert set(report["verdicts"].values()) == {"PASS"} and len(report["verdicts"]) == 18
    assert "inference_gate_forwards_only_admitted_turns" in report["verdicts"]
    gate = report["inference_gate"]
    assert gate["model_requests"] == gate["forwarded"] > 0
    assert gate["model_requests_without_lock_holder"] == 0
    for word in ("token=", "bootstrapToken", "Bearer ", "Basic "):
        assert word not in raw
    digest = hashlib.sha256(ADMISSION_EVIDENCE.read_bytes()).hexdigest()
    assert digest in REPORT.read_text(encoding="utf-8")
