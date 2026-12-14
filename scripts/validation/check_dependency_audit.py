"""Turn a raw dependency audit into a verdict: new serious advisories fail, reviewed ones pass.

Standard library only. ``npm`` reads ``npm audit --json``; ``python`` reads ``pip-audit -f json``.
High and critical npm advisories, and every Python advisory (pip-audit gives no severity),
must appear in config/dependency_audit_exceptions.json with a reason and an expiry date. An
expired exception fails too: a residual risk is re-reviewed, never forgotten. Moderate npm
advisories are reported without failing. An unreadable report always fails (fail closed).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import runpy
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
EXCEPTIONS = ROOT / "config/dependency_audit_exceptions.json"
NPM_LOCK = ROOT / "config/npm-runtime/package-lock.json"
SERIOUS = {"high", "critical"}
RANK = {"info": 0, "low": 1, "moderate": 2, "high": 3, "critical": 4}


def load_exceptions(path: Path = EXCEPTIONS) -> dict[tuple[str, str], dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != 1 or not isinstance(data.get("exceptions"), list):
        raise ValueError("fichier d'exceptions invalide")
    result: dict[tuple[str, str], dict[str, Any]] = {}
    for item in data["exceptions"]:
        if not isinstance(item, dict) or item.get("ecosystem") not in {"npm", "python"}:
            raise ValueError("exception invalide")
        for field in ("id", "package", "reason", "reviewed", "expires", "doc"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                raise ValueError(f"exception incomplète: {field}")
        if dt.date.fromisoformat(item["expires"]) <= dt.date.fromisoformat(item["reviewed"]):
            raise ValueError("expiration antérieure ou égale à la revue")
        if "npm_bundle" in item:
            bundle = item["npm_bundle"]
            fields = {"path", "version", "npm_version", "severity"}
            if (
                item["ecosystem"] != "npm"
                or not isinstance(bundle, dict)
                or set(bundle) != fields
                or any(not isinstance(value, str) or not value for value in bundle.values())
                or not bundle["path"].startswith("node_modules/npm/node_modules/")
                or bundle["severity"] not in SERIOUS
            ):
                raise ValueError("périmètre de dérogation npm invalide")
        if "deployment_blocked" in item and (
            item["deployment_blocked"] is not True or "npm_bundle" not in item
        ):
            raise ValueError("quarantaine : périmètre npm embarqué obligatoire")
        key = (item["ecosystem"], item["id"])
        if key in result:
            raise ValueError(f"exception dupliquée: {item['id']}")
        result[key] = item
    return result


def npm_advisories(report: dict[str, Any]) -> list[dict[str, str]]:
    vulnerabilities = report.get("vulnerabilities")
    if not isinstance(vulnerabilities, dict) or not isinstance(report.get("metadata"), dict):
        raise ValueError("rapport npm audit illisible")
    found: dict[str, dict[str, str]] = {}
    for entry in vulnerabilities.values():
        for via in entry.get("via", []) if isinstance(entry, dict) else []:
            if isinstance(via, dict) and isinstance(via.get("url"), str):
                advisory = via["url"].rstrip("/").rsplit("/", 1)[-1]
                severity = str(via.get("severity", "unknown")).lower()
                # An unknown severity counts as critical: never under-rate an advisory.
                rank = RANK.get(severity, RANK["critical"])
                known = found.get(advisory)
                if known is None or rank > RANK.get(known["severity"], RANK["critical"]):
                    found[advisory] = {
                        "id": advisory, "package": str(via.get("name", "?")),
                        "severity": severity if severity in RANK else "critical",
                        "title": str(via.get("title", ""))[:120],
                    }
    return sorted(found.values(), key=lambda item: item["id"])


def _python_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _python_entries(report: Any) -> list[dict[str, Any]]:
    dependencies = report.get("dependencies") if isinstance(report, dict) else None
    if not isinstance(dependencies, list) or not dependencies:
        raise ValueError("rapport pip-audit illisible ou vide")
    for dependency in dependencies:
        if not isinstance(dependency, dict) or "skip_reason" in dependency:
            raise ValueError("dépendance Python non auditée ou invalide")
        for field in ("name", "version"):
            value = dependency.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"identité Python incomplète: {field}")
        vulns = dependency.get("vulns")
        if not isinstance(vulns, list):
            raise ValueError("liste d'avis Python absente ou invalide")
        for vuln in vulns:
            if (
                not isinstance(vuln, dict)
                or not isinstance(vuln.get("id"), str) or not vuln["id"].strip()
                or not isinstance(vuln.get("fix_versions"), list)
                or any(not isinstance(value, str) for value in vuln["fix_versions"])
            ):
                raise ValueError("avis Python invalide")
    return dependencies


def python_advisories(report: Any) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    for dependency in _python_entries(report):
        for vuln in dependency["vulns"]:
            entry = {
                "id": vuln["id"], "package": _python_name(dependency["name"]),
                # pip-audit reports no severity: every Python advisory is treated as serious.
                "severity": "unrated",
                "title": ", ".join(vuln["fix_versions"])[:120],
            }
            if entry not in found:
                found.append(entry)
    return sorted(found, key=lambda item: item["id"])


def verify_python_coverage(report: Any, root: Path, scanner_exit_code: int) -> int:
    """Compare the exact audited identities to both reviewed constraint files."""
    reader = runpy.run_path(str(ROOT / "scripts/validation/check_python_lock.py"))
    expected: set[tuple[str, str]] = set()
    for filename in ("python-runtime-constraints.txt", "python-build-constraints.txt"):
        expected.update(reader["constraints"](root / "config" / filename).items())
    observed: set[tuple[str, str]] = set()
    records: dict[tuple[str, str], list[Any]] = {}
    for dependency in _python_entries(report):
        key = (_python_name(dependency["name"]), dependency["version"])
        if key in records and records[key] != dependency["vulns"]:
            raise ValueError("résultats Python contradictoires pour une même identité")
        records[key] = dependency["vulns"]
        observed.add(key)
    if observed != expected:
        raise ValueError(
            f"couverture Python divergente: absents={len(expected - observed)} "
            f"inattendus={len(observed - expected)}"
        )
    has_advisories = any(records.values())
    if scanner_exit_code != (1 if has_advisories else 0):
        raise ValueError("code de sortie pip-audit incompatible avec le rapport")
    return len(expected)


def _matches_npm_bundle(
    advisory: dict[str, str], exception: dict[str, Any], report: dict[str, Any] | None,
) -> bool:
    bundle = exception["npm_bundle"]
    if report is None or advisory["severity"] != bundle["severity"]:
        return False
    path = bundle["path"]
    entry = report["vulnerabilities"].get(advisory["package"], {})
    if entry.get("nodes") != [path]:
        return False
    locked = json.loads(NPM_LOCK.read_text(encoding="utf-8"))["packages"]
    package = locked.get(path, {})
    return (
        package.get("inBundle") is True
        and package.get("version") == bundle["version"]
        and locked.get("node_modules/npm", {}).get("version") == bundle["npm_version"]
    )


def verdict(
    ecosystem: str, advisories: list[dict[str, str]],
    exceptions: dict[tuple[str, str], dict[str, Any]], today: dt.date,
    *, npm_report: dict[str, Any] | None = None, allow_quarantine: bool = False,
) -> tuple[bool, list[str]]:
    lines: list[str] = []
    ok = True
    present = set()
    for advisory in advisories:
        serious = ecosystem == "python" or advisory["severity"] in SERIOUS
        key = (ecosystem, advisory["id"])
        present.add(key)
        exception = exceptions.get(key)
        label = f"{advisory['severity']} {advisory['id']} {advisory['package']}"
        if not serious:
            lines.append(f"INFO {label} (modéré : signalé, non bloquant)")
        elif exception is None:
            ok = False
            lines.append(f"NOUVEAU {label} : à analyser — {advisory['title']}")
        elif dt.date.fromisoformat(exception["expires"]) < today:
            ok = False
            lines.append(f"EXPIRÉ {label} : exception du {exception['reviewed']} à revoir")
        elif today < dt.date.fromisoformat(exception["reviewed"]):
            ok = False
            lines.append(f"NON REVU {label} : revue datée du {exception['reviewed']}")
        elif exception["package"] != advisory["package"] or (
            "npm_bundle" in exception and not _matches_npm_bundle(advisory, exception, npm_report)
        ):
            ok = False
            lines.append(f"HORS PÉRIMÈTRE {label} : la dérogation ne couvre pas cette occurrence")
        elif exception.get("deployment_blocked"):
            if not allow_quarantine:
                ok = False
            lines.append(f"QUARANTAINE {label} jusqu'au {exception['expires']} : runtime interdit")
        elif "npm_bundle" in exception:
            lines.append(f"DÉROGATION {label} jusqu'au {exception['expires']} ({exception['doc']})")
        else:
            lines.append(f"REVU {label} jusqu'au {exception['expires']} ({exception['doc']})")
    for key, exception in sorted(exceptions.items()):
        if key[0] == ecosystem and key not in present:
            lines.append(f"CORRIGÉ {exception['id']} : l'exception peut être retirée")
    return ok, lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ecosystem", choices=("npm", "python"))
    parser.add_argument("report", type=Path)
    parser.add_argument("--exceptions", type=Path, default=EXCEPTIONS)
    parser.add_argument("--today", type=dt.date.fromisoformat, default=dt.date.today())
    parser.add_argument(
        "--code-only", action="store_true", help="quarantaine documentée, pas de déploiement",
    )
    parser.add_argument("--locked-root", type=Path, help="vérifier les deux locks Python")
    parser.add_argument("--scanner-exit-code", type=int)
    args = parser.parse_args(argv)
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        advisories = (
            npm_advisories(report) if args.ecosystem == "npm" else python_advisories(report)
        )
        if args.locked_root is not None or args.scanner_exit_code is not None:
            if (
                args.ecosystem != "python" or args.locked_root is None
                or args.scanner_exit_code is None
            ):
                raise ValueError("couverture Python: racine et code de sortie requis ensemble")
            count = verify_python_coverage(report, args.locked_root, args.scanner_exit_code)
            print(f"PYTHON_AUDIT_COVERAGE=PASS identities={count}")
        ok, lines = verdict(
            args.ecosystem,
            advisories,
            load_exceptions(args.exceptions),
            args.today,
            npm_report=report if args.ecosystem == "npm" else None,
            allow_quarantine=args.code_only and args.ecosystem == "npm",
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"DEPENDENCY_AUDIT_RESULT=REFUSED {args.ecosystem}: {exc}")
        return 2
    for line in lines:
        print(line)
    quarantined = any(line.startswith("QUARANTAINE ") for line in lines)
    status = ("PASS_WITH_QUARANTINE" if quarantined else "PASS") if ok else "FAIL"
    print(f"DEPENDENCY_AUDIT_RESULT={status} {args.ecosystem} "
          f"advisories={len(advisories)}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
