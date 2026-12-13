"""F03d: static JAR evidence, bounded coordinates and fail-explicit advisory lookup."""
from __future__ import annotations

import io
import json
import runpy
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import pytest

PROBE = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/validation/grammar_supply_chain.py")
)
MAVEN = "META-INF/maven/org.example/widget/pom.properties"
PROPERTIES = b"# generated\ngroupId=org.example\nartifactId=widget\nversion=1.2.3\n"


def make_jar(entries: dict[str, bytes]) -> bytes:
    stream = io.BytesIO()
    with ZipFile(stream, "w") as archive:
        for name, value in entries.items():
            archive.writestr(name, value)
    return stream.getvalue()


def test_inventory_preserves_missing_coordinates_and_nested_gaps(tmp_path: Path) -> None:
    source = tmp_path / "synthetic.zip"
    jar = make_jar({
        MAVEN: PROPERTIES, "META-INF/LICENSE": b"license fixture",
        "nested/unknown.jar": b"not inspected",
    })
    unknown = make_jar({"META-INF/NOTICE.txt": b"notice fixture"})
    with ZipFile(source, "w") as archive:
        archive.writestr("LanguageTool-6.6/libs/widget.jar", jar)
        archive.writestr("LanguageTool-6.6/libs/unknown.jar", unknown)
        archive.writestr("LanguageTool-6.6/libs/broken.jar", b"not a zip")
        archive.writestr("LanguageTool-6.6/third-party-licenses/README.txt", b"fixture")
        archive.writestr("LanguageTool-6.6/COPYING.txt", b"fixture")
    report = PROBE["inventory"](source)
    assert report["jar_count"] == 3
    assert report["coordinates"] == [["org.example", "widget", "1.2.3"]]
    assert report["jars_without_coordinates"] == 2
    assert report["nested_jars_not_inspected"] == 1
    assert len(report["outer_notices"]) == 2
    assert report["jars"][0]["state"] == "UNREADABLE_OR_OVER_BUDGET"
    assert report["jars"][2]["sha256"] == PROBE["sha"](jar)
    assert len(report["jars"][2]["notices"]) == 1
    assert report["license_review"] == "REQUIRED"
    assert report["coverage"] == "PARTIAL_STATIC_METADATA_NOT_A_COMPLETE_SBOM"


@pytest.mark.parametrize("raw", [
    b"groupId=wrong\nartifactId=widget\nversion=1",
    PROPERTIES + b"version=2\n",
    PROPERTIES.replace(b"1.2.3", b"\x00"),
    b"groupId=org.example\nartifactId=widget",
])
def test_coordinate_refuses_ambiguous_properties(raw: bytes) -> None:
    assert PROBE["coordinate"](MAVEN, raw) is None
    assert PROBE["coordinate"](MAVEN, PROPERTIES) == ("org.example", "widget", "1.2.3")


def test_osv_empty_and_found_results_are_distinct() -> None:
    raw = json.dumps({"results": [{}, {"vulns": [
        {"id": "GHSA-fixture", "modified": "fixture"}, {"id": "GHSA-fixture"},
    ]}]}).encode()
    assert PROBE["decode_osv"](raw, 2) == [[], ["GHSA-fixture"]]


@pytest.mark.parametrize("raw", [
    b'{"results":[]}', b'{"results":[{"next_page_token":"next"}]}',
    b'{"results":[{"vulns":[{}]}]}', b'{"results":[null]}',
])
def test_osv_incomplete_response_is_refused(raw: bytes) -> None:
    with pytest.raises(ValueError):
        PROBE["decode_osv"](raw, 1)


def test_osv_transport_failure_is_not_a_clean_scan() -> None:
    lookup = PROBE["lookup_osv"]
    with patch.dict(lookup.__globals__, {"urlopen": lambda *a, **k: _fail()}):
        report = lookup([["org.example", "widget", "1.2.3"]])
    assert report["status"] == "INCOMPLETE_QUERY_FAILED"
    assert report["queried"] == 0
    assert report["discovered"] == 1
    assert report["deployment_clearance"] is False


def _fail() -> None:
    raise OSError("fixture transport failure")
