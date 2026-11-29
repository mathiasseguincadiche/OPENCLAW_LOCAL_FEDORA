"""Produce the C08 and C10 reports from the existing quality job."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from defusedxml.ElementTree import fromstring

CONTROLS = {
    "preparation": {
        "test_daily_worker": (
            "test_bad_document_index_is_reported_and_can_resume_without_spending_attempts",
            "test_worker_blocks_unverifiable_handoff_before_inference",
        ),
    },
    "interruption_and_replay": {
        "test_project_pause": (
            "test_interrupted_task_is_detected_and_retried_with_fresh_session",
            "test_resume_finishes_publication_without_running_the_producer_again",
            "test_resume_refuses_modified_output_of_an_interrupted_publication",
        ),
    },
    "invalid_outputs_and_concurrency": {
        "test_daily_worker": (
            "test_failed_model_output_is_recorded_without_promoting_files",
            "test_exhausted_local_attempts_require_operator_intervention",
            "test_worker_refuses_concurrent_jobs_and_gaming",
        ),
        "test_structured_response": ("test_duplicate_json_keys_fail_closed",),
    },
    "local_protection": {
        "test_usage_view": (
            "test_corrupt_worker_status_respects_lock_and_recovers_on_next_real_update",
            "test_worker_progress_refuses_linked_status",
        ),
        "test_daily_worker": ("test_guard_rejects_protected_snapshot_modification",),
        "test_project_resume": ("test_continuity_distinguishes_current_audit_and_stale_deliverable",),
    },
    "visual_resilience": {
        "test_observation_vision": (
            "test_vision_preview_is_offline_and_rejects_tampering",
            "test_vision_requires_exact_approval_and_stays_local",
            "test_vision_rejects_unstructured_or_action_response",
            "test_vision_click_evidence_is_ordered_and_refuses_indeterminate",
            "test_dashboard_review_restricts_sessions_and_requires_confirmation",
            "test_dashboard_recovery_never_replays_inference",
        ),
        "test_desktop_native_session": (
            "test_native_portal_closes_on_expiration_or_revocation",
            "test_capture_uses_only_consented_remote_and_closes_fd",
            "test_native_motion_is_single_use_and_requires_exact_approval",
            "test_native_click_requires_stable_approved_frame_and_never_replays",
        ),
        "test_browser_rehearsal": (
            "test_interrupted_attempt_cannot_reuse_approval",
            "test_generic_browser_refuses_active_markup_before_browser",
            "test_control_mode_refuses_active_or_sensitive_markup",
            "test_auth_preview_refuses_wrong_approval_and_expiration",
        ),
    },
    "remote_boundaries": {
        "test_github_remote": ("test_read_only_settings_audit_distinguishes_unavailable",),
        "test_github_document_verification": (
            "test_refuses_wrong_approval_old_audit_and_another_revision",
        ),
        "test_notion_non_regression": (
            "test_audit_refuses_protected_target_tampered_and_replayed_proofs",
        ),
        "test_notion_write": ("test_exact_approval_and_single_use", "test_remote_drift_refuses_write",
                             "test_no_redirect_and_no_unscoped_http"),
    },
}


# The newly added parametrized controls must include every expected case.
REQUIRED_COUNTS = {
    "test_vision_rejects_unstructured_or_action_response": 4,
    "test_dashboard_recovery_never_replays_inference": 2,
    "test_native_portal_closes_on_expiration_or_revocation": 2,
    "test_capture_uses_only_consented_remote_and_closes_fd": 4,
    "test_native_motion_is_single_use_and_requires_exact_approval": 6,
    "test_native_click_requires_stable_approved_frame_and_never_replays": 5,
    "test_generic_browser_refuses_active_markup_before_browser": 10,
    "test_control_mode_refuses_active_or_sensitive_markup": 7,
}


GLOBAL_CONTROLS = {
    "atlas_end_to_end": {
        "test_notion_atlas_acceptance": ("test_atlas_notion_acceptance_campaign",),
        "test_github_documentary_acceptance": ("test_github_documentary_acceptance_campaign",),
        "test_orchestration_acceptance": ("test_atlas_orchestration_acceptance",),
    },
    "backup_restore": {
        "test_backup_acceptance": (
            "test_real_archive_can_restore_sqlite_wal_and_sources_into_temporary_directory",
            "test_archive_tampering_is_rejected",
            "test_backup_verifier_refuses_links",
        ),
        "test_runtime_maintenance_restore": (
            "test_restore_keeps_native_chat_and_gpu_report_usable",
        ),
    },
    "project_isolation_and_consent": {
        "test_project_resume": (
            "test_no_project_data_crosses_boundaries_or_uses_other_chat_history",
        ),
        "test_desktop_rehearsal": (
            "test_wayland_acceptance_binds_modes_and_invalidates_an_active_session",
        ),
        "test_browser_rehearsal": ("test_approval_is_used_only_once_even_with_concurrent_calls",),
    },
    "javascript_and_documentation": {
        "test_workbench_ui": ("test_shared_frontend_javascript_syntax_when_node_is_available",),
        "test_documentation_accuracy": ("test_public_navigation_and_quick_check_match_runtime",),
    },
}


def checked_controls(
    cases: dict[tuple[str, str], list[bool]],
    groups: dict[str, dict[str, tuple[str, ...]]],
) -> dict[str, dict[str, object]]:
    controls = {}
    for label, modules in groups.items():
        tests = {}
        for module, names in modules.items():
            for name in names:
                instances = cases.get((module, name), [])
                expected = REQUIRED_COUNTS.get(name)
                if (not instances or not all(instances)
                        or (expected is not None and len(instances) != expected)):
                    raise ValueError(f"{label} : contrôle manquant ou en échec ({name})")
                tests[f"{module}.{name}"] = len(instances)
        controls[label] = {"verdict": "PASS", "tests": tests}
    return controls


def report(
    junit: Path, output: Path, commit: str, *, global_output: Path | None = None,
) -> None:
    if re.fullmatch(r"[a-f0-9]{40}", commit) is None:
        raise ValueError("SHA Git testé invalide")
    data = junit.read_bytes()
    root = fromstring(data, forbid_dtd=True)
    cases: dict[tuple[str, str], list[bool]] = {}
    for case in root.findall(".//testcase"):
        module = case.get("classname", "").rsplit(".", 1)[-1]
        name = case.get("name", "").split("[", 1)[0]
        passed = all(child.tag not in {"failure", "error", "skipped"} for child in case)
        cases.setdefault((module, name), []).append(passed)

    controls = checked_controls(cases, CONTROLS)
    reports = [(output, "C08_RESILIENCE_SYNTHETIC", "ATLAS_C08", controls)]
    if global_output is not None:
        global_controls = controls | checked_controls(cases, GLOBAL_CONTROLS)
        reports.append((global_output, "C10_QUALITY_SYNTHETIC", "ATLAS_C10_QUALITY", global_controls))

    junit_sha256 = hashlib.sha256(data).hexdigest()
    for path, campaign, label, evidence in reports:
        result = {
            "schema": 1, "campaign": campaign, "verdict": "PASS",
            "tested_commit": commit, "junit_sha256": junit_sha256,
            "controls": evidence,
        }
        path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"{label}=PASS commit={commit} controls={len(evidence)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("junit", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("commit")
    parser.add_argument("--global-output", type=Path)
    args = parser.parse_args()
    report(args.junit, args.output, args.commit, global_output=args.global_output)
