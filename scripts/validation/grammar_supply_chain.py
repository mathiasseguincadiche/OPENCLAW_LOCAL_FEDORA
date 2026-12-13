"""F03d: static inventory of the pinned public LanguageTool ZIP and optional OSV lookup."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

from clawfedora.document_grammar_engine import DIGEST, stage_archive

COORDINATE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,199}")
MAVEN_PATH = re.compile(r"META-INF/maven/([^/]+)/([^/]+)/pom\.properties")
NOTICE = re.compile(r"^(?:licen[cs]e|copying|notice|copyright)(?:[._-].*)?$", re.I)
MAX_JAR = 200_000_000
MAX_METADATA = 128_000
MAX_MEMBERS = 100_000
OSV_URL = "https://api.osv.dev/v1/querybatch"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def coordinate(path: str, raw: bytes) -> tuple[str, str, str] | None:
    """Accept literal Maven-generated properties only; never guess from a filename."""
    match = MAVEN_PATH.fullmatch(path)
    if match is None:
        return None
    values: dict[str, str] = {}
    for line in raw.decode("ascii", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "!")):
            continue
        key, separator, value = line.partition("=")
        if not separator or key not in {"groupId", "artifactId", "version"}:
            return None
        if key in values or not COORDINATE.fullmatch(value):
            return None
        values[key] = value
    if set(values) != {"groupId", "artifactId", "version"}:
        return None
    group, artifact, version = (values[key] for key in ("groupId", "artifactId", "version"))
    return (group, artifact, version) if (group, artifact) == match.groups() else None


def is_notice(path: str) -> bool:
    return bool(NOTICE.fullmatch(path.rsplit("/", 1)[-1])) or (
        "third-party-licenses" in path.lower().split("/")
    )


def inspect_jar(raw: bytes) -> dict[str, Any]:
    coords: set[tuple[str, str, str]] = set()
    unresolved: list[str] = []
    notices: list[dict[str, str]] = []
    nested: list[str] = []
    try:
        with ZipFile(io.BytesIO(raw)) as jar:
            entries = jar.infolist()
            if len(entries) > MAX_MEMBERS or len({e.filename for e in entries}) != len(entries):
                raise ValueError("JAR inventory exceeds budget or has duplicate names")
            for entry in entries:
                if entry.is_dir():
                    continue
                name = entry.filename
                if name.lower().endswith(".jar"):
                    nested.append(name)
                elif MAVEN_PATH.fullmatch(name):
                    value = (
                        coordinate(name, jar.read(entry))
                        if entry.file_size <= MAX_METADATA else None
                    )
                    if value is None:
                        unresolved.append(name)
                    else:
                        coords.add(value)
                elif is_notice(name):
                    if entry.file_size <= MAX_METADATA:
                        notices.append({"path": name, "sha256": sha(jar.read(entry))})
                    else:
                        unresolved.append(name)
    except (BadZipFile, ValueError, RuntimeError, NotImplementedError):
        return {
            "state": "UNREADABLE_OR_OVER_BUDGET", "coordinates": [], "notices": [],
            "unresolved_metadata": [], "nested_jars_not_inspected": [],
        }
    return {
        "state": "METADATA_FOUND" if coords else "NO_MAVEN_COORDINATE",
        "coordinates": [list(value) for value in sorted(coords)],
        "notices": sorted(notices, key=lambda row: row["path"]),
        "unresolved_metadata": sorted(unresolved),
        "nested_jars_not_inspected": sorted(nested),
    }


def inventory(path: Path) -> dict[str, Any]:
    """Inspect an already verified outer archive, without extracting or running any JAR."""
    jars: list[dict[str, Any]] = []
    notices: list[dict[str, str]] = []
    uninspected: list[str] = []
    with ZipFile(path) as archive:
        for entry in sorted(archive.infolist(), key=lambda row: row.filename):
            if entry.is_dir():
                continue
            name = entry.filename
            if name.lower().endswith(".jar"):
                if entry.file_size > MAX_JAR:
                    uninspected.append(name)
                    continue
                raw = archive.read(entry)
                jars.append({"path": name, "sha256": sha(raw), **inspect_jar(raw)})
            elif is_notice(name):
                if entry.file_size <= MAX_METADATA:
                    notices.append({"path": name, "sha256": sha(archive.read(entry))})
                else:
                    uninspected.append(name)
    if not jars:
        raise ValueError("no inspected JAR in distribution")
    coords = sorted({tuple(c) for jar in jars for c in jar["coordinates"]})
    return {
        "jars": jars,
        "outer_notices": notices,
        "outer_uninspected": uninspected,
        "coordinates": [list(c) for c in coords],
        "jar_count": len(jars),
        "jars_without_coordinates": sum(not jar["coordinates"] for jar in jars),
        "nested_jars_not_inspected": sum(len(jar["nested_jars_not_inspected"]) for jar in jars),
        "license_review": "REQUIRED",
        "coverage": "PARTIAL_STATIC_METADATA_NOT_A_COMPLETE_SBOM",
    }


def decode_osv(raw: bytes, expected: int) -> list[list[str]]:
    """Refuse truncated, paginated or structurally ambiguous results."""
    data = json.loads(raw)
    if not isinstance(data, dict) or set(data) != {"results"}:
        raise ValueError("unexpected OSV response")
    results = data["results"]
    if not isinstance(results, list) or len(results) != expected:
        raise ValueError("OSV response count differs")
    output: list[list[str]] = []
    for row in results:
        if not isinstance(row, dict) or set(row) - {"vulns"}:
            raise ValueError("OSV response incomplete or paginated")
        vulns = row.get("vulns", [])
        if not isinstance(vulns, list):
            raise ValueError("OSV vulnerability list invalid")
        ids: set[str] = set()
        for vuln in vulns:
            if not isinstance(vuln, dict) or not isinstance(vuln.get("id"), str):
                raise ValueError("OSV vulnerability ID missing")
            identifier = vuln["id"]
            if not COORDINATE.fullmatch(identifier):
                raise ValueError("OSV vulnerability ID invalid")
            ids.add(identifier)
        output.append(sorted(ids))
    return output


def lookup_osv(coords: list[list[str]]) -> dict[str, Any]:
    """Only public Maven coordinates go online; absence of matches is not clearance."""
    findings: list[dict[str, Any]] = []
    status = "COMPLETE_FOR_DISCOVERED_COORDINATES" if coords else "NO_COORDINATES"
    for start in range(0, len(coords), 100):
        batch = coords[start:start + 100]
        query = {"queries": [
            {"package": {"ecosystem": "Maven", "name": f"{g}:{a}"}, "version": v}
            for g, a, v in batch
        ]}
        request = Request(OSV_URL, data=json.dumps(query).encode(), method="POST",
                          headers={"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=30) as response:
                raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise ValueError("OSV response over budget")
            ids = decode_osv(raw, len(batch))
        except (OSError, URLError, ValueError, TypeError, RecursionError):
            status = "INCOMPLETE_QUERY_FAILED"
            break
        findings.extend({"coordinate": c, "advisory_ids": v}
                        for c, v in zip(batch, ids, strict=True))
    return {
        "status": status, "queried_at_utc": datetime.now(UTC).isoformat(),
        "provider": OSV_URL, "queried": len(findings), "discovered": len(coords),
        "coordinates_with_advisories": sum(bool(row["advisory_ids"]) for row in findings),
        "results": findings, "deployment_clearance": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--query-osv", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="grammar-supply-chain-") as directory:
        staged = Path(directory) / "checked.zip"
        size = stage_archive(args.archive.absolute(), staged)
        report = inventory(staged)
    print(json.dumps({
        "schema": 1, "assessment": "SUPPLY_CHAIN_OBSERVATIONS_NOT_DEPLOYMENT_CLEARANCE",
        "archive_sha256": DIGEST, "archive_bytes": size,
        "archive_signature": "NOT_VERIFIED",
        "inventory": report,
        "osv": lookup_osv(report["coordinates"]) if args.query_osv else {"status": "NOT_RUN"},
        "jdk_and_os_vulnerabilities": "NOT_EVALUATED",
        "image_provenance": "NOT_ATTESTED",
        "deployment_clearance": False,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
