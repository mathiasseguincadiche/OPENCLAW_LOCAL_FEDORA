"""G05-T2b (CA-573-03) identity check: verdicts without OpenClaw, then the evidence.

Each verdict must fail on its missing condition: a forged header that gets a hello, a
daily identity with operator.admin or an admin method that passes, an admin identity
without effect, a browser that keeps a secret or reaches an external host.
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
check = runpy.run_path(str(SCRIPTS / "check_native_identity.py"))
EVIDENCE = ROOT / "docs/validation/evidence-g05-2026-12-21/identity-report.json"
UPDATE = ROOT / "docs/validation/G05_MISE_A_JOUR_2026_12_21.md"
DAILY = sorted(check["DAILY"])


def _refused() -> dict[str, Any]:
    return {"hello_scopes": None, "refusal": {"kind": "ws_error"}, "results": {},
            "inference": False}


def _conn(scopes: list[str], *, admin_ok: bool, inference: bool = True) -> dict[str, Any]:
    results = {m: ({"ok": True, "code": None, "missing_scope": False} if admin_ok else
                   {"ok": False, "code": "FORBIDDEN", "missing_scope": True})
               for m in check["ADMIN_ONLY"]}
    results["sessions.list"] = {"ok": True, "code": None, "missing_scope": False}
    results["chat.send"] = {"ok": True, "code": None, "missing_scope": False}
    return {"hello_scopes": sorted(scopes), "refusal": None, "results": results,
            "inference": inference}


def _clean() -> dict[str, Any]:
    return {"gateway": {"group_empty": True}, "gateway_port_listeners_after_stop": []}


def _report() -> dict[str, Any]:
    browser = {"status": "RUN", "hellos": [DAILY, DAILY], "device_token_issued": False,
               "config_patch": {"config_patch": False, "config_patch_after_reload": False},
               "config_patch_missing_scope": True, "inference": True,
               "secret_in_storage": False, "external_hosts": []}
    return {
        "loopback": {
            "allowLoopback=false": {"forged_admin_without_secret": _refused(),
                                    "forged_daily_without_secret": _refused(),
                                    "password_backend": _conn(["operator.admin"],
                                                              admin_ok=True)},
            "allowLoopback=true": {"forged_admin_without_secret": _conn(
                ["operator.admin"], admin_ok=True, inference=False)},
            "cleanup_allowLoopback=false": _clean(), "cleanup_allowLoopback=true": _clean(),
        },
        "isolated": {
            "connections": {
                "direct_veth_forged_admin": _refused(),
                "direct_veth_forged_admin_ui": _refused(),
                "direct_loopback_forged_admin": _refused(),
                "proxy_daily_without_credentials": _refused(),
                "proxy_daily_with_admin_password": _refused(),
                "proxy_daily": _conn(DAILY, admin_ok=False),
                "proxy_daily_with_forged_admin_header": _conn(DAILY, admin_ok=False),
                "proxy_admin": _conn(["operator.admin"], admin_ok=True),
                "loopback_password_backend": _conn(["operator.admin", "operator.read"],
                                                   admin_ok=True),
            },
            "after_restart": {"proxy_daily": _conn(DAILY, admin_ok=False)},
            "browser_daily": browser,
            "devices_after_daily_browser": {"read": True, "paired": 1,
                                            "paired_with_admin": 0},
            "browser_admin": {**browser, "hellos": [["operator.admin"]],
                              "config_patch": {"config_patch": True}},
            "cleanup": _clean(), "cleanup_after_restart": _clean(),
        },
    }


def test_a_complete_measurement_passes_every_verdict() -> None:
    verdicts = check["verdicts"](_report())
    assert len(verdicts) == 13 and set(verdicts.values()) == {"PASS"}


def _set(report: dict[str, Any], path: str, value: Any) -> None:
    *parents, last = path.split("/")
    node = report
    for key in parents:
        node = node[key]
    node[last] = value


C = "isolated/connections"


@pytest.mark.parametrize(("path", "value", "verdict"), [
    ("loopback/allowLoopback=false/forged_admin_without_secret/hello_scopes",
     ["operator.admin"], "loopback_proxy_refused_by_default"),
    ("loopback/allowLoopback=true/forged_admin_without_secret/hello_scopes", None,
     "loopback_proxy_forgeable_observed"),
    (f"{C}/direct_veth_forged_admin/hello_scopes", ["operator.admin"],
     "direct_forged_headers_refused"),
    (f"{C}/direct_loopback_forged_admin/inference", True, "direct_forged_headers_refused"),
    (f"{C}/proxy_daily_without_credentials/hello_scopes", DAILY,
     "proxy_requires_its_credentials"),
    (f"{C}/proxy_daily_with_admin_password/hello_scopes", DAILY,
     "proxy_requires_its_credentials"),
    (f"{C}/proxy_daily/hello_scopes", sorted([*DAILY, "operator.admin"]),
     "daily_identity_without_admin"),
    (f"{C}/proxy_daily/results/update.run", {"ok": True, "missing_scope": False},
     "daily_identity_without_admin"),
    (f"{C}/proxy_daily/results/sessions.list", {"ok": False},
     "daily_identity_without_admin"),
    (f"{C}/proxy_daily/inference", False, "daily_chat_admitted_through_gate"),
    (f"{C}/proxy_daily_with_forged_admin_header/hello_scopes", ["operator.admin"],
     "forged_admin_header_through_proxy_stays_daily"),
    (f"{C}/proxy_admin/results/config.patch", {"ok": False},
     "admin_identity_separate_and_effective"),
    (f"{C}/proxy_admin/hello_scopes", sorted(["operator.admin", *DAILY]),
     "admin_identity_separate_and_effective"),
    (f"{C}/loopback_password_backend/inference", False, "worker_cli_password_path_kept"),
    ("isolated/after_restart/proxy_daily/hello_scopes", ["operator.admin"],
     "daily_identity_after_restart"),
    ("isolated/browser_daily/hellos", [DAILY], "browser_daily_without_admin"),
    ("isolated/browser_daily/hellos", [DAILY, ["operator.admin"]],
     "browser_daily_without_admin"),
    ("isolated/browser_daily/secret_in_storage", True, "browser_daily_without_admin"),
    ("isolated/browser_daily/external_hosts", ["example.com"], "browser_daily_without_admin"),
    ("isolated/browser_daily/config_patch_missing_scope", False,
     "browser_daily_without_admin"),
    ("isolated/devices_after_daily_browser/paired_with_admin", 1,
     "browser_daily_without_admin"),
    ("isolated/browser_admin/config_patch/config_patch", False, "browser_admin_identity"),
    ("isolated/cleanup/gateway", {"group_empty": False}, "cleanup_complete"),
])
def test_each_missing_condition_fails_its_verdict(path: str, value: Any,
                                                  verdict: str) -> None:
    report = copy.deepcopy(_report())
    _set(report, path, value)
    assert check["verdicts"](report)[verdict] == "FAIL"


def test_without_the_namespace_wrapper_only_the_loopback_part_is_judged() -> None:
    report = copy.deepcopy(_report())
    report["isolated"] = {"status": "NOT_RUN"}
    assert set(check["verdicts"](report)) == {"loopback_proxy_refused_by_default",
                                              "loopback_proxy_forgeable_observed"}


def test_the_proxy_stand_in_is_labelled_test_only_and_strips_identity_headers() -> None:
    text = (SCRIPTS / "native_probe/identity_proxy.py").read_text(encoding="utf-8")
    assert text.startswith('"""TEST-ONLY stand-in')
    proxy = runpy.run_path(str(SCRIPTS / "native_probe/identity_proxy.py"))
    assert {"x-clawfedora-user", "x-forwarded-for", "forwarded", "authorization"} <= \
        proxy["STRIP"]
    assert "hmac.compare_digest" in text


def test_committed_evidence_is_complete_and_holds_no_secret() -> None:
    raw = EVIDENCE.read_text(encoding="utf-8")
    report = json.loads(raw)
    assert set(report["verdicts"].values()) == {"PASS"} and len(report["verdicts"]) == 13
    assert report["candidate"]["openclaw"]["version"] == "2026.12.21"
    assert report["proxy"] == "test-only stand-in"
    for word in ("password\": \"", "Basic ", "Bearer ", "token="):
        assert word not in raw
    digest = hashlib.sha256(EVIDENCE.read_bytes()).hexdigest()
    assert digest in UPDATE.read_text(encoding="utf-8")
