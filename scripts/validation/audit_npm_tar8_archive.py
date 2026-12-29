"""Audit exact package identities from the rebuilt archive, without exceptions."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

NAME = re.compile(r"(?:@[a-z0-9._-]+/)?[a-z0-9._-]+\Z")
VERSION = re.compile(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?\Z")
SEVERITIES = {"info", "low", "moderate", "high", "critical"}


def read_object(path: Path) -> dict[str, Any]:
    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    if path.stat().st_size > 16_000_000:
        raise ValueError("JSON size exceeded")
    data = json.loads(path.read_bytes(), object_pairs_hook=unique)
    if not isinstance(data, dict):
        raise ValueError("JSON object required")
    return data


def package_paths(root: Path) -> list[Path]:
    paths = [root / "package.json"]
    for file in sorted((root / "node_modules").rglob("package.json")):
        parent = file.relative_to(root).parts[:-1]
        direct = len(parent) >= 2 and parent[-2] == "node_modules"
        scoped = len(parent) >= 3 and parent[-3] == "node_modules" and parent[-2].startswith("@")
        if direct or scoped:
            paths.append(file)
    return paths


def inventory(root: Path, lock: dict[str, Any]) -> list[dict[str, str]]:
    packages = lock["packages"]
    rows = []
    for path in package_paths(root):
        if not path.is_file() or path.is_symlink() or path.resolve() != path:
            raise ValueError("manifest must be regular and unlinked")
        manifest = read_object(path)
        name, version = manifest["name"], manifest["version"]
        if not NAME.fullmatch(name) or not VERSION.fullmatch(version):
            raise ValueError("unexpected package identity")
        rel = path.parent.relative_to(root).as_posix()
        key = "" if rel == "." else rel
        entry = packages[key]
        if entry.get("link"):
            entry = packages[entry["resolved"]]
        if entry.get("version") != version or entry.get("name", name) != name:
            raise ValueError(f"archive/lock identity mismatch: {key}")
        if key and key.split("node_modules/")[-1] != name:
            raise ValueError(f"unreviewed alias: {key}")
        rows.append({"path": key or ".", "name": name, "version": version})
    present = {row["path"] for row in rows}
    if not {".", "node_modules/tar"}.issubset(present):
        raise ValueError("missing root or tar")
    for dep in packages[""]["dependencies"]:
        if f"node_modules/{dep}" not in present:
            raise ValueError(f"missing root dependency: {dep}")
    return rows


def payload(rows: list[dict[str, str]]) -> dict[str, list[str]]:
    versions: dict[str, set[str]] = {}
    for row in rows:
        versions.setdefault(row["name"], set()).add(row["version"])
    return {name: sorted(values) for name, values in sorted(versions.items())}


def assess(response: dict[str, Any], requested: dict[str, list[str]]) -> dict[str, Any]:
    if not requested or "npm" not in requested or requested.get("tar") != ["8.1.12"]:
        raise ValueError("audit inventory missing npm or expected tar")
    findings = []
    counts = dict.fromkeys(sorted(SEVERITIES), 0)
    for name, advisories in sorted(response.items()):
        if name not in requested or not isinstance(advisories, list):
            raise ValueError("unexpected registry audit response")
        for item in advisories:
            if not isinstance(item, dict):
                raise ValueError("invalid advisory")
            severity = item.get("severity")
            # The Bulk Advisory API keys the response by package name.
            # Its documented response allows an advisory without an inner name.
            # If supplied, the inner identity must agree with the outer key.
            if not isinstance(severity, str) or severity not in SEVERITIES:
                raise ValueError(f"unknown advisory severity for {name}: {severity!r}")
            if "name" in item and item["name"] != name:
                raise ValueError(f"contradictory advisory identity for {name}")
            if (
                not isinstance(item.get("id"), int)
                or not isinstance(item.get("url"), str)
                or not isinstance(item.get("vulnerable_versions"), str)
                or not item["vulnerable_versions"]
            ):
                raise ValueError("incomplete advisory")
            counts[severity] += 1
            findings.append({
                "name": name,
                "versions_queried": requested[name],
                "id": item["id"],
                "severity": severity,
                "url": item["url"],
                "range": item["vulnerable_versions"],
            })
    passed = not (counts["high"] or counts["critical"])
    return {
        "schema": 1,
        "assessment": "STRICT_ARCHIVE_AUDIT_PASS" if passed else "STRICT_ARCHIVE_AUDIT_BLOCKED",
        "strict_audit": "PASS" if passed else "FAIL",
        "exceptions_applied": 0,
        "packages_queried": len(requested),
        "versions_queried": sum(map(len, requested.values())),
        "counts": counts,
        "findings": findings,
        "deployment_approved": False,
    }


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("inventory", "assess"))
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    evidence = args.evidence
    if args.mode == "inventory":
        rows = inventory(args.source.resolve(), read_object(evidence / "experimental-lock.json"))
        write_json(evidence / "archive-inventory.json", rows)
        write_json(evidence / "bulk-audit-request.json", payload(rows))
        print(f"ARCHIVE_INVENTORY packages={len(rows)}")
        return 0
    report = assess(
        read_object(evidence / "bulk-audit-response.json"),
        read_object(evidence / "bulk-audit-request.json"),
    )
    report["archive_integrity"] = read_object(evidence / "build-report.json")["archive_integrity"]
    write_json(evidence / "strict-archive-audit.json", report)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["strict_audit"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
