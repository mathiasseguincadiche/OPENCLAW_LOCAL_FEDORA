from __future__ import annotations

import argparse
import json
import os
import subprocess
import tarfile
from pathlib import Path

from clawfedora import ollama_api
from clawfedora.core_config import resolve_runtime_root, root_contract
from clawfedora.lifecycle import (
    PURGE_KEEPS,
    cleanup_managed,
    collect_health,
    create_backup,
    migrate_openclaw_state,
    model_plan,
    restore_backup,
)
from clawfedora.lifecycle_contracts import validate_lifecycle_contracts
from clawfedora.storage import load_settings, require_storage


def _root(value: str | None) -> Path:
    if value:
        return Path(value).expanduser().resolve()
    env = os.environ.get("OPENCLAW_LOCAL_FEDORA_REPO")
    if env:
        return Path(env).expanduser().resolve()
    return Path(__file__).resolve().parents[2]


def _verify_reference_models(repo_root: Path) -> None:
    catalog = root_contract(repo_root, "model_catalog.yaml")["models"]
    identities = ollama_api.model_inventory(
        ollama_api.request_json(ollama_api.ENDPOINT + "/api/tags"), model_plan(repo_root)
    )
    for item in identities:
        expected = catalog[item["alias"]]["reference_digest"]
        if item["digest"].removeprefix("sha256:") != expected:
            raise ValueError(f"digest de référence divergent: {item['runtime_id']}")


def _models(repo_root: Path, apply: bool) -> int:
    plan = model_plan(repo_root)
    if not apply:
        print(json.dumps({"verdict": "PLAN", "models": plan}, indent=2, ensure_ascii=False))
        return 0
    for item in plan:
        completed = subprocess.run(
            ["ollama", "pull", str(item["runtime_id"])],
            check=False,
        )
        if completed.returncode != 0:
            print(f"MODEL_PROVISION_RESULT=FAIL model={item['runtime_id']}")
            return 2
    _verify_reference_models(repo_root)
    print(f"MODEL_PROVISION_RESULT=PASS count={len(plan)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="clawfedora-ops")
    parser.add_argument("--root")
    parser.add_argument("--runtime-root")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate-lifecycle")
    web_access = sub.add_parser("web-access", help="contrôler les outils Web des agents locaux")
    web_access.add_argument("mode", choices=("status", "private", "connected"))
    web_access.add_argument("--apply", action="store_true")
    health = sub.add_parser("health")
    health.add_argument("--probe", action="store_true")
    lock = sub.add_parser(
        "models-lock", help="enregistrer l'empreinte du modèle installé pour détecter tout changement"
    )
    lock.add_argument("--apply", action="store_true")
    migration = sub.add_parser("migrate-state")
    migration.add_argument("--source", required=True)
    migration.add_argument("--apply", action="store_true")
    models = sub.add_parser("models")
    model_action = models.add_mutually_exclusive_group()
    model_action.add_argument("--apply", action="store_true")
    model_action.add_argument("--verify", action="store_true", help="vérifier sans téléchargement")
    backup = sub.add_parser("backup")
    backup.add_argument("--output-dir")
    restore = sub.add_parser("restore")
    restore.add_argument("archive")
    restore.add_argument("destination")
    history = sub.add_parser(
        "atelier-history", help="archiver en lecture seule les discussions de l'Atelier")
    history.add_argument("action", choices=("export", "check"))
    history.add_argument("--backup", type=Path, help="sauvegarde à restaurer pour comparaison")
    cleanup = sub.add_parser("cleanup")
    cleanup.add_argument("--apply", action="store_true")
    cleanup.add_argument("--purge-data", action="store_true")
    cleanup.add_argument("--check", action="store_true",
                         help="vérifier tous les droits sans rien supprimer")
    cleanup.add_argument("--models-by-root", action="store_true",
                         help="models/ollama sera supprimé à part avec sudo (10_uninstall.sh)")
    probe = sub.add_parser(
        "context-probe", help="mesurer si un contexte tient entièrement sur le GPU"
    )
    probe.add_argument("--context", type=int, choices=(8192, 16384, 32768, 65536))
    probe.add_argument("--fill-ratio", type=float, default=0.6)
    probe.add_argument("--verify-near-limit", action="store_true")
    probe.add_argument("--apply", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo_root = _root(args.root)
    runtime_root = resolve_runtime_root(args.runtime_root)
    if getattr(args, "apply", False) or args.command in {
            "backup", "restore", "health", "atelier-history"}:
        try:
            require_storage(runtime_root, load_settings(repo_root))
        except (OSError, ValueError) as exc:
            print(f"STORAGE_RESULT=REFUSED: {exc}")
            return 2
    if args.command == "validate-lifecycle":
        failures, warnings = validate_lifecycle_contracts(repo_root)
        for warning in warnings:
            print(f"WARN {warning}")
        for failure in failures:
            print(f"FAIL {failure}")
        print(f"LIFECYCLE_CONTRACT_RESULT={'PASS' if not failures else 'FAIL'}")
        return 0 if not failures else 2
    if args.command == "web-access":
        from clawfedora.web_access import indicator, private_mode, set_private_mode

        try:
            current = "private" if private_mode(runtime_root) else "connected"
            if args.mode == "status":
                print(
                    f"WEB_ACCESS_DESIRED={current} "
                    "GATEWAY_APPLIED=NOT_VERIFIED RESTART=NOT_VERIFIED"
                )
                print(f"Recherche Web des agents : {indicator(runtime_root)['label']}")
                return 0
            target = args.mode
            if not args.apply:
                print(f"WEB_ACCESS_PLAN current={current} target={target} changed=false")
                return 0
            changed = set_private_mode(runtime_root, target == "private")
            print(
                f"WEB_ACCESS_STAGED={target} changed={str(changed).lower()} "
                "GATEWAY_APPLIED=NOT_VERIFIED RESTART=REQUIRED"
            )
            print(
                "Appliquer ensuite scripts/linux/03_configure_openclaw.sh --apply, "
                "redémarrer openclaw-gateway.service et vérifier sa configuration active."
            )
        except (OSError, ValueError) as exc:
            print(f"WEB_ACCESS_RESULT=REFUSED error={exc}")
            return 2
        return 0
    if args.command == "atelier-history":
        from clawfedora import atelier_history

        try:
            if args.action == "export" and args.backup:
                raise ValueError("--backup ne sert qu'à check")
            result = (atelier_history.export(runtime_root) if args.action == "export"
                      else atelier_history.check(runtime_root, args.backup))
        except (OSError, ValueError, EOFError, tarfile.TarError) as exc:
            print(f"ATELIER_HISTORY=REFUSED: {exc}")
            return 2
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result["verdict"] in {"ARCHIVED", "READY"} else 2
    if args.command == "health":
        if args.probe:
            from clawfedora.project_worker import maintenance_lock

            try:
                with maintenance_lock(runtime_root, allow_gaming=False):
                    report = collect_health(repo_root, runtime_root, probe=True)
            except (OSError, ValueError) as exc:
                print(f"HEALTH_PROBE=REFUSED: {exc}")
                return 2
        else:
            report = collect_health(repo_root, runtime_root, probe=False)
        print(json.dumps(report.payload(), indent=2, ensure_ascii=False))
        return 0 if report.ok else 2
    if args.command == "models-lock":
        from clawfedora.model_identity import adopt_model_lock

        if not args.apply:
            print("MODEL_LOCK_PLAN=explicit-adoption")
            return 0
        from clawfedora.project_worker import maintenance_lock

        try:
            with maintenance_lock(runtime_root, allow_gaming=False):
                _verify_reference_models(repo_root)
                path = adopt_model_lock(runtime_root, model_plan(repo_root))
        except (OSError, ValueError) as exc:
            print(f"MODEL_LOCK_RESULT=REFUSED: {exc}")
            return 2
        print(f"MODEL_LOCK_RESULT=PASS path={path}")
        return 0
    if args.command == "migrate-state":
        if not args.apply:
            print("STATE_MIGRATION_PLAN=copy-and-backup preserve-source=true")
            return 0
        path = migrate_openclaw_state(runtime_root, Path(args.source))
        print(f"STATE_MIGRATION_RESULT=PASS path={path}")
        return 0
    if args.command == "models":
        if args.verify:
            try:
                _verify_reference_models(repo_root)
            except (OSError, ValueError, KeyError) as exc:
                print(f"MODEL_VERIFY_RESULT=FAIL: {exc}")
                return 2
            print("MODEL_VERIFY_RESULT=PASS")
            return 0
        if not args.apply:
            return _models(repo_root, False)
        from clawfedora.project_worker import maintenance_lock

        try:
            with maintenance_lock(runtime_root, allow_gaming=False):
                return _models(repo_root, True)
        except (OSError, ValueError) as exc:
            print(f"MODEL_PROVISION_RESULT=REFUSED: {exc}")
            return 2
    if args.command == "backup":
        from clawfedora.project_worker import maintenance_lock

        output = Path(args.output_dir).expanduser() if args.output_dir else None
        # Projects, state and workspaces from one instant: never during a generation (A04).
        try:
            with maintenance_lock(runtime_root):
                path = create_backup(runtime_root, output)
        except ValueError as exc:
            print(f"BACKUP_RESULT=REFUSED {exc}: attendre la fin de la tâche ou du chat")
            return 2
        print(f"BACKUP_RESULT=PASS path={path}")
        return 0
    if args.command == "restore":
        path = restore_backup(
            Path(args.archive).expanduser(),
            Path(args.destination).expanduser(),
        )
        print(f"RESTORE_RESULT=PASS path={path}")
        return 0
    if args.command == "cleanup":
        if args.check:
            planned = cleanup_managed(
                runtime_root, purge_data=bool(args.purge_data), check_only=True,
                models_by_root=bool(args.models_by_root),
            )
            print(f"CLEANUP_CHECK=PASS targets={len(planned)}")
            return 0
        if not args.apply:
            suffix = ",data" if args.purge_data else ""
            print(f"CLEANUP_PLAN=managed-workspaces,managed-venv{suffix}")
            return 0
        removed = cleanup_managed(runtime_root, purge_data=bool(args.purge_data))
        print(f"CLEANUP_RESULT=PASS removed={len(removed)}")
        if args.purge_data:
            print(f"CLEANUP_KEEPS={PURGE_KEEPS}")
        return 0
    if args.command == "context-probe":
        from clawfedora.context_probe import probe_context
        from clawfedora.core_config import daily_limits
        from clawfedora.project_worker import worker_lock

        context = int(args.context or daily_limits(repo_root)["context_tokens"])
        if not args.apply:
            print(f"CONTEXT_PROBE_PLAN context={context} fill_ratio={args.fill_ratio} "
                  "generation=1 model_reload=possible")
            return 0
        # Same lock as chats and projects: one generation at a time on the GPU.
        with worker_lock(runtime_root):
            measure = probe_context(
                repo_root, context, fill_ratio=args.fill_ratio,
                verify_near_limit=bool(args.verify_near_limit),
            )
        print(json.dumps(measure, indent=2, ensure_ascii=False))
        print(f"CONTEXT_PROBE_RESULT={measure['verdict']} context={context}")
        if args.verify_near_limit:
            print("ACCEPTANCE_32K=" + (
                "PASS" if measure["near_limit_32k_verified"] else "FAIL"
            ))
        return 0 if measure["verdict"] == "FULL_GPU" else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
