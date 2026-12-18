from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from clawfedora.agents import deploy_workspaces, validate_agent_assets
from clawfedora.audit import collect_audit
from clawfedora.browser_rehearsal import add_browser_parser, run_browser_command
from clawfedora.contracts import validate_repository
from clawfedora.core_config import resolve_runtime_root
from clawfedora.core_contracts import validate_core_contracts
from clawfedora.desktop_portal import add_portal_parser, run_portal_command
from clawfedora.desktop_rehearsal import add_desktop_parser, run_desktop_command
from clawfedora.hardware_gate import collect_hardware_gate, write_hardware_evidence
from clawfedora.openclaw_config import build_openclaw_patch, write_openclaw_patch
from clawfedora.project_cli import add_project_parser, run_project_command
from clawfedora.storage import load_settings, require_storage


def _root_from_args(value: str | None) -> Path:
    if value:
        return Path(value).expanduser().resolve()
    env = os.environ.get("OPENCLAW_LOCAL_FEDORA_REPO")
    if env:
        return Path(env).expanduser().resolve()
    return Path(__file__).resolve().parents[2]


def _validate(root: Path, as_json: bool) -> int:
    failures: list[str] = []
    warnings: list[str] = []
    try:
        report = validate_repository(root)
        failures.extend(report.failures)
        warnings.extend(report.warnings)
        core_failures, core_warnings = validate_core_contracts(root)
        failures.extend(core_failures)
        warnings.extend(core_warnings)
    except (FileNotFoundError, ValueError) as exc:
        failures.append(str(exc))

    if as_json:
        print(
            json.dumps(
                {
                    "verdict": "PASS" if not failures else "FAIL",
                    "failures": failures,
                    "warnings": warnings,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        for warning in warnings:
            print(f"WARN {warning}")
        for failure in failures:
            print(f"FAIL {failure}")
        if failures:
            print(f"CONTRACT_RESULT=FAIL failures={len(failures)}")
        else:
            print("CONTRACT_RESULT=PASS")
    return 0 if not failures else 2


def _audit(strict: bool, as_json: bool) -> int:
    report = collect_audit(strict=strict)
    if as_json:
        print(report.to_json())
    else:
        for check in report.checks:
            print(f"{check.status:<4} {check.id:<24} {check.detail}")
        print(
            f"AUDIT_RESULT={'PASS' if report.ok else 'FAIL'} "
            f"failures={report.failures} warnings={report.warnings}"
        )
    return 0 if report.ok else 2


def _hardware(
    root: Path,
    gate: str,
    runtime_value: str | None,
    as_json: bool,
) -> int:
    try:
        report = collect_hardware_gate(root, gate)
        runtime = resolve_runtime_root(runtime_value)
        require_storage(runtime, load_settings(root))
        evidence = write_hardware_evidence(
            report,
            runtime / "proofs" / "hardware",
        )
    except (FileNotFoundError, OSError, ValueError) as exc:
        if as_json:
            print(json.dumps({"verdict": "FAIL", "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"HARDWARE_RESULT=FAIL error={exc}")
        return 2
    if as_json:
        payload = report.payload()
        payload["evidence"] = str(evidence)
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        for check in report.checks:
            print(f"{check.status:<4} {check.id:<24} {check.detail}")
        print(f"EVIDENCE={evidence}")
        print(
            f"HARDWARE_RESULT={'PASS' if report.ok else 'FAIL'} "
            f"gate={report.gate} failures={report.failures} warnings={report.warnings}"
        )
    return 0 if report.ok else 2


def _agents_validate(root: Path, as_json: bool) -> int:
    failures = list(validate_agent_assets(root))
    if as_json:
        print(
            json.dumps(
                {"verdict": "PASS" if not failures else "FAIL", "failures": failures},
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        for failure in failures:
            print(f"FAIL {failure}")
        if failures:
            print(f"AGENTS_RESULT=FAIL failures={len(failures)}")
        else:
            print("AGENTS_RESULT=PASS")
    return 0 if not failures else 2


def _agents_deploy(root: Path, runtime_value: str | None, as_json: bool) -> int:
    runtime_root = resolve_runtime_root(runtime_value)
    try:
        require_storage(runtime_root, load_settings(root))
        from clawfedora.project_worker import maintenance_lock

        with maintenance_lock(runtime_root, allow_gaming=False):
            deployed = deploy_workspaces(root, runtime_root)
    except (OSError, PermissionError, ValueError) as exc:
        if as_json:
            print(json.dumps({"verdict": "FAIL", "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"AGENTS_DEPLOY_RESULT=FAIL error={exc}")
        return 2
    if as_json:
        print(
            json.dumps(
                {
                    "verdict": "PASS",
                    "runtime_root": str(runtime_root),
                    "workspaces": [str(path) for path in deployed],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
    else:
        print(f"AGENTS_DEPLOY_RESULT=PASS count={len(deployed)} root={runtime_root / 'workspaces'}")
    return 0


def _openclaw_render(
    root: Path,
    runtime_value: str | None,
    output: str | None,
    as_json: bool,
) -> int:
    runtime_root = resolve_runtime_root(runtime_value)
    try:
        patch = build_openclaw_patch(root, runtime_root)
        if output:
            path = write_openclaw_patch(Path(output).expanduser().resolve(), patch)
            if as_json:
                print(json.dumps({"verdict": "PASS", "output": str(path)}, ensure_ascii=False))
            else:
                print(f"OPENCLAW_PATCH={path}")
        else:
            print(json.dumps(patch, indent=2, ensure_ascii=False))
    except (FileNotFoundError, KeyError, OSError, ValueError) as exc:
        if as_json:
            print(json.dumps({"verdict": "FAIL", "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"OPENCLAW_RENDER_RESULT=FAIL error={exc}")
        return 2
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="clawfedora")
    parser.add_argument("--root", help="racine du dépôt")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser("validate", help="valider tous les contrats du dépôt")
    validate.add_argument("--json", action="store_true")

    audit = subparsers.add_parser("audit", help="auditer Fedora 45, GNOME 51 et la B580")
    audit.add_argument("--strict", action="store_true", help="faire échouer les prérequis Fedora")
    audit.add_argument("--json", action="store_true")

    hardware = subparsers.add_parser("hardware", help="contrôle du système ou du GPU")
    hardware.add_argument("--check", choices=("system", "gpu"), required=True)
    hardware.add_argument("--runtime-root")
    hardware.add_argument("--json", action="store_true")

    agents = subparsers.add_parser("agents", help="valider ou déployer les sept workspaces")
    agent_commands = agents.add_subparsers(dest="agents_command", required=True)
    agents_validate = agent_commands.add_parser("validate")
    agents_validate.add_argument("--json", action="store_true")
    agents_deploy = agent_commands.add_parser("deploy")
    agents_deploy.add_argument("--runtime-root")
    agents_deploy.add_argument("--json", action="store_true")

    openclaw = subparsers.add_parser("openclaw", help="outils de configuration OpenClaw")
    openclaw_commands = openclaw.add_subparsers(dest="openclaw_command", required=True)
    render = openclaw_commands.add_parser("render", help="générer le patch OpenClaw")
    render.add_argument("--runtime-root")
    render.add_argument("--output")
    render.add_argument("--json", action="store_true")

    add_project_parser(subparsers)
    add_browser_parser(subparsers)
    add_desktop_parser(subparsers)
    add_portal_parser(subparsers)
    fedora = subparsers.add_parser(
        "fedora-read", help="lectures Fedora allowlistées : plan, approbation unique, reçu",
    )
    fedora_commands = fedora.add_subparsers(dest="fedora_command", required=True)
    fedora_plan = fedora_commands.add_parser("plan", help="montrer la commande et sa portée")
    fedora_plan.add_argument(
        "--action", required=True, choices=("resources", "user-services", "network", "journal"),
    )
    fedora_plan.add_argument("--unit", help="journal : unité de l'atelier")
    fedora_plan.add_argument("--lines", type=int, help="journal : 1 à 200 lignes")
    fedora_plan.add_argument("--runtime-root")
    fedora_run = fedora_commands.add_parser("run", help="exécuter une fois le plan approuvé")
    fedora_run.add_argument("--plan-sha256", required=True)
    fedora_run.add_argument("--runtime-root")
    dashboard = subparsers.add_parser("dashboard", help="suivi local des projets et des ressources")
    dashboard.add_argument("--runtime-root")
    dashboard_mode = dashboard.add_mutually_exclusive_group()
    dashboard_mode.add_argument("--serve", action="store_true")
    dashboard_mode.add_argument("--access-key", action="store_true",
                                help="afficher la clé de la session opérateur dans ce terminal")
    dashboard.add_argument("--port", type=int, default=18890)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    root = _root_from_args(args.root)
    if args.command == "validate":
        return _validate(root, bool(args.json))
    if args.command == "audit":
        return _audit(bool(args.strict), bool(args.json))
    if args.command == "hardware":
        return _hardware(root, str(args.check), args.runtime_root, bool(args.json))
    if args.command == "agents":
        if args.agents_command == "validate":
            return _agents_validate(root, bool(args.json))
        if args.agents_command == "deploy":
            return _agents_deploy(root, args.runtime_root, bool(args.json))
    if args.command == "openclaw" and args.openclaw_command == "render":
        return _openclaw_render(
            root,
            args.runtime_root,
            args.output,
            bool(args.json),
        )
    if args.command == "project":
        return run_project_command(root, args)
    if args.command == "browser-rehearsal":
        return run_browser_command(args)
    if args.command == "desktop-rehearsal":
        return run_desktop_command(args)
    if args.command == "desktop-portal":
        return run_portal_command()
    if args.command == "fedora-read":
        from clawfedora import fedora_readonly

        runtime = resolve_runtime_root(args.runtime_root)
        try:
            if args.fedora_command == "plan":
                raw: dict[str, Any] = {}
                if args.action == "journal":
                    raw = {"unit": args.unit, "lines": args.lines}
                elif args.unit is not None or args.lines is not None:
                    raise ValueError("--unit et --lines réservés au journal")
                value = fedora_readonly.plan(runtime, str(args.action), raw)
            else:
                value = fedora_readonly.run(runtime, str(args.plan_sha256))
        except (OSError, ValueError) as exc:
            print(f"FEDORA_READ_RESULT=REFUSED error={exc}")
            return 2
        print(json.dumps(value, ensure_ascii=False))
        return 0 if value.get("state", "DONE") == "DONE" else 2
    if args.command == "dashboard":
        from clawfedora.dashboard import serve, snapshot

        runtime = resolve_runtime_root(args.runtime_root)
        try:
            if args.access_key:
                from clawfedora.operator_access import read_key

                print(read_key(args.port))
            elif args.serve:
                require_storage(runtime, load_settings(root))
                serve(root, runtime, args.port)
            else:
                print(json.dumps(snapshot(root, runtime), ensure_ascii=False))
        except (OSError, ValueError) as exc:
            print(f"DASHBOARD_RESULT=FAIL error={exc}")
            return 2
        return 0
    parser.error(f"commande non supportée: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
