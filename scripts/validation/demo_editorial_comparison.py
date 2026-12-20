"""Generate private synthetic R14 pairs without model calls or qualification."""
from __future__ import annotations

import argparse
import ctypes
import errno
import hashlib
import json
import os
import re
import secrets
import stat
import tempfile
from contextlib import suppress
from pathlib import Path
from typing import Any

from clawfedora.document_review import BLOCKERS
from clawfedora.editorial_comparison import CRITERIA, briefs, evaluate, prepare

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path("docs/editorial-demo/r14-synthetic.json")
CASE_NAME = re.compile(r"[a-z][a-z0-9-]{0,39}")
CONDITION_KEYS = {"model", "generation", "sources", "collaboration"}
_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_READ_FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
_NEW_FILE = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def _write(path: Path, raw: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(raw)
    path.chmod(0o600)


def _source(repo: Path) -> tuple[dict[str, Any], dict[str, Any], bytes]:
    raw = (repo / SOURCE).read_bytes()
    payload = json.loads(raw.decode("utf-8"))
    available = briefs(repo)
    if (
        not isinstance(payload, dict)
        or set(payload) != {"schema", "assessment", "conditions", "cases"}
        or payload["schema"] != 1
        or payload["assessment"] != "SYNTHETIC_FICTITIOUS_PAIRS_NOT_QUALIFIED"
        or not isinstance(payload["conditions"], dict)
        or set(payload["conditions"]) != CONDITION_KEYS
        or not isinstance(payload["cases"], dict)
        or set(payload["cases"]) != set(available)
    ):
        raise ValueError("source de démonstration R14 invalide")
    if any(
        not isinstance(value, str) or not value.strip() or len(value) > 2000
        for value in payload["conditions"].values()
    ):
        raise ValueError("conditions comparables à documenter")
    for definition in available.values():
        if not isinstance(definition, dict) or any(
            not isinstance(definition.get(key), str) or not definition[key].strip()
            for key in ("brief", "kind", "support")
        ):
            raise ValueError("briefs comparatifs invalides")
    return payload, available, raw


def _sections(case: str, value: Any) -> list[dict[str, Any]]:
    expected = [1, 2, 3] if case == "dossier-long" else [1]
    if not CASE_NAME.fullmatch(case) or not isinstance(value, dict) or set(value) != {"sections"}:
        raise ValueError("cas de démonstration R14 invalide")
    rows = value["sections"]
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("sections de démonstration R14 invalides")
    if [row.get("section") for row in rows] != expected:
        raise ValueError("sections de démonstration R14 incomplètes")
    for row in rows:
        if set(row) != {"section", "baseline", "candidate"}:
            raise ValueError("paire de démonstration R14 invalide")
        for label in ("baseline", "candidate"):
            text = row[label]
            if not isinstance(text, str) or not 0 < len(text.encode("utf-8")) <= 12_000:
                raise ValueError("texte de démonstration R14 invalide")
    return rows


def _pair(
    repo: Path,
    output: Path,
    case: str,
    section: dict[str, Any],
    conditions: bytes,
    brief: str,
) -> dict[str, Any]:
    number = section["section"]
    folder = output / f"{case}-{number:02d}"
    folder.mkdir(mode=0o700)
    folder.chmod(0o700)
    baseline = section["baseline"].encode("utf-8")
    candidate = section["candidate"].encode("utf-8")
    _write(folder / "conditions.json", conditions)
    _write(folder / "baseline.md", baseline)
    _write(folder / "candidate.md", candidate)
    pair = {
        "schema": 1,
        "case": case,
        "section": number,
        "brief_sha256": _digest(brief.encode("utf-8")),
        "baseline_commit": "a" * 40,
        "candidate_commit": "b" * 40,
        "conditions_sha256": _digest(conditions),
        "baseline_sha256": _digest(baseline),
        "candidate_sha256": _digest(candidate),
    }
    _write(folder / "pair.json", _json(pair))
    prepared = prepare(repo, folder)
    _write(folder / "prepared.json", _json(prepared))
    review = {
        "schema": 1,
        "pair_sha256": prepared["pair_sha256"],
        "independent_review_declared": False,
        "criteria": {key: {"verdict": "NOT_EVALUATED", "evidence": None} for key in CRITERIA},
        "blockers": {key: {"verdict": "NOT_EVALUATED", "evidence": None} for key in BLOCKERS},
    }
    _write(folder / "review.json", _json(review))
    evaluation = evaluate(repo, folder)
    _write(folder / "evaluation.json", _json(evaluation))
    if (
        prepared["assessment"] != "PAIRED_COMPARISON_PREPARED_NOT_QUALIFIED"
        or evaluation["assessment"] != "DECLARED_REVIEW_INCOMPLETE"
        or evaluation["editorial_score"] is not None
        or evaluation["publication_approved"]
    ):
        raise ValueError("démonstration R14 inattendue")
    return {
        "case": case,
        "section": number,
        "pair_sha256": prepared["pair_sha256"],
        "baseline_sha256": prepared["baseline_sha256"],
        "candidate_sha256": prepared["candidate_sha256"],
        "prepared_assessment": prepared["assessment"],
        "evaluation_assessment": evaluation["assessment"],
    }


def _validate_output(repo: Path, output: Path) -> None:
    if any(path.is_symlink() for path in (output, *output.parents)):
        raise ValueError("chemin de réception lié interdit")
    try:
        inside = output.resolve().is_relative_to(repo.resolve())
    except (OSError, RuntimeError) as exc:
        raise ValueError("chemin de réception invalide") from exc
    if inside:
        raise ValueError("sortie R14 hors du dépôt Git requise")
    if any((path / ".git").exists() for path in (output, *output.parents)):
        raise ValueError("sortie R14 hors d'un dépôt Git requise")
    _assert_absent(output)


def _open_directory(name: str, parent: int) -> int:
    try:
        return os.open(name, _DIRECTORY, dir_fd=parent)
    except OSError as exc:
        if exc.errno in {errno.ELOOP, errno.ENOTDIR}:
            raise ValueError("chemin de réception lié interdit") from exc
        raise


def _identity(descriptor: int) -> tuple[int, int]:
    info = os.fstat(descriptor)
    return info.st_dev, info.st_ino


def _assert_chain(path: Path, descriptors: list[int]) -> None:
    current = os.open("/", _DIRECTORY)
    try:
        for index, part in enumerate(path.parts[1:], 1):
            following = _open_directory(part, current)
            try:
                if _identity(following) != _identity(descriptors[index]):
                    raise ValueError("chemin de réception modifié")
            finally:
                os.close(current)
                current = following
    finally:
        os.close(current)


def _assert_absent(output: Path) -> None:
    try:
        output.lstat()
    except FileNotFoundError:
        return
    raise FileExistsError(errno.EEXIST, "sortie R14 déjà existante", str(output))


def _assert_published(output: Path, expected: tuple[int, int]) -> None:
    try:
        info = output.lstat()
    except OSError as exc:
        raise ValueError("chemin de réception modifié") from exc
    if not stat.S_ISDIR(info.st_mode) or (info.st_dev, info.st_ino) != expected:
        raise ValueError("chemin de réception modifié")


def _copy_tree(source: Path, destination: int) -> None:
    with os.scandir(source) as entries:
        for entry in entries:
            info = entry.stat(follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode):
                os.mkdir(entry.name, 0o700, dir_fd=destination)
                child = _open_directory(entry.name, destination)
                try:
                    _copy_tree(Path(entry.path), child)
                    os.fchmod(child, stat.S_IMODE(info.st_mode))
                finally:
                    os.close(child)
            elif stat.S_ISREG(info.st_mode):
                source_fd = os.open(entry.path, _READ_FILE)
                try:
                    target_fd = os.open(
                        entry.name, _NEW_FILE, 0o600, dir_fd=destination,
                    )
                    try:
                        while True:
                            chunk = os.read(source_fd, 1024 * 1024)
                            if not chunk:
                                break
                            view = memoryview(chunk)
                            while view:
                                view = view[os.write(target_fd, view):]
                        os.fchmod(target_fd, stat.S_IMODE(info.st_mode))
                    finally:
                        os.close(target_fd)
                finally:
                    os.close(source_fd)
            else:
                raise ValueError("préparation R14 non régulière")


def _read_at(parent: int, name: str) -> bytes:
    descriptor = os.open(name, _READ_FILE, dir_fd=parent)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError("préparation R14 non régulière")
        chunks = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                return b"".join(chunks)
            chunks.append(chunk)
    finally:
        os.close(descriptor)


def _tree_hashes(parent: int, prefix: str = "") -> dict[str, str]:
    rows: dict[str, str] = {}
    for name in os.listdir(parent):
        info = os.stat(name, dir_fd=parent, follow_symlinks=False)
        relative = f"{prefix}{name}"
        if stat.S_ISDIR(info.st_mode):
            child = _open_directory(name, parent)
            try:
                rows.update(_tree_hashes(child, f"{relative}/"))
            finally:
                os.close(child)
        elif stat.S_ISREG(info.st_mode):
            rows[relative] = _digest(_read_at(parent, name))
        else:
            raise ValueError("préparation R14 non régulière")
    return rows


def _verify_publication(parent: int, report: dict[str, Any], report_raw: bytes) -> None:
    expected = report.get("files")
    if not isinstance(expected, dict) or "report.json" in expected:
        raise ValueError("inventaire R14 invalide")
    actual = _tree_hashes(parent)
    report_hash = actual.pop("report.json", None)
    if report_hash is None or actual != expected:
        raise ValueError("inventaire R14 divergent")
    if _read_at(parent, "report.json") != report_raw or report_hash != _digest(report_raw):
        raise ValueError("report.json R14 divergent")


def _clear_directory(descriptor: int) -> None:
    for name in os.listdir(descriptor):
        info = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
        if stat.S_ISDIR(info.st_mode):
            child = _open_directory(name, descriptor)
            try:
                _clear_directory(child)
            finally:
                os.close(child)
            os.rmdir(name, dir_fd=descriptor)
        else:
            os.unlink(name, dir_fd=descriptor)


def _remove_at(parent: int, name: str, expected: tuple[int, int]) -> None:
    with suppress(OSError, ValueError):
        info = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISDIR(info.st_mode) or (info.st_dev, info.st_ino) != expected:
            return
        descriptor = _open_directory(name, parent)
        try:
            _clear_directory(descriptor)
        finally:
            os.close(descriptor)
        os.rmdir(name, dir_fd=parent)


def _rename_noreplace(source: str, target: str, source_fd: int, target_fd: int) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    function = getattr(libc, "renameat2", None)
    if function is None:
        raise OSError(errno.ENOSYS, "renameat2 indisponible")
    function.argtypes = [
        ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint,
    ]
    function.restype = ctypes.c_int
    result = function(
        source_fd, os.fsencode(source), target_fd, os.fsencode(target), 1,
    )
    if result != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), target)


def _assert_at(parent: int, name: str, expected: tuple[int, int]) -> None:
    try:
        info = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except OSError as exc:
        raise ValueError("chemin de réception modifié") from exc
    if not stat.S_ISDIR(info.st_mode) or (info.st_dev, info.st_ino) != expected:
        raise ValueError("chemin de réception modifié")


def _publish(
    work: Path, output: Path, report: dict[str, Any], report_raw: bytes,
) -> None:
    descriptors: list[int] = []
    created: list[tuple[int, str]] = []
    parent = -1
    transaction_name: str | None = None
    transaction_fd = -1
    transaction_identity: tuple[int, int] | None = None
    stage_fd = -1
    stage_identity: tuple[int, int] | None = None
    renamed = False
    keep = False
    try:
        descriptors.append(os.open("/", _DIRECTORY))
        for part in output.parent.parts[1:]:
            try:
                child = _open_directory(part, descriptors[-1])
            except FileNotFoundError:
                os.mkdir(part, 0o700, dir_fd=descriptors[-1])
                created.append((len(descriptors) - 1, part))
                child = _open_directory(part, descriptors[-1])
            descriptors.append(child)
        parent = descriptors[-1]
        _assert_chain(output.parent, descriptors)
        _assert_absent(output)
        while True:
            transaction_name = f".r14-{secrets.token_hex(16)}"
            try:
                os.mkdir(transaction_name, 0o700, dir_fd=parent)
                break
            except FileExistsError:
                continue
        transaction_fd = _open_directory(transaction_name, parent)
        transaction_identity = _identity(transaction_fd)
        os.fchmod(transaction_fd, 0o700)
        os.mkdir("payload", 0o700, dir_fd=transaction_fd)
        stage_fd = _open_directory("payload", transaction_fd)
        stage_identity = _identity(stage_fd)
        os.fchmod(stage_fd, 0o700)
        _copy_tree(work, stage_fd)
        _assert_chain(output.parent, descriptors)
        _assert_at(parent, transaction_name, transaction_identity)
        _assert_at(transaction_fd, "payload", stage_identity)
        _assert_absent(output)
        _verify_publication(stage_fd, report, report_raw)
        _rename_noreplace("payload", output.name, transaction_fd, parent)
        renamed = True
        published_fd = _open_directory(output.name, parent)
        try:
            _verify_publication(published_fd, report, report_raw)
        finally:
            os.close(published_fd)
        _assert_chain(output.parent, descriptors)
        _assert_published(output, stage_identity)
        keep = True
    finally:
        if not keep and parent >= 0 and stage_identity is not None:
            if renamed:
                _remove_at(parent, output.name, stage_identity)
            elif transaction_fd >= 0:
                _remove_at(transaction_fd, "payload", stage_identity)
        if parent >= 0 and transaction_name is not None and transaction_identity is not None:
            _remove_at(parent, transaction_name, transaction_identity)
        if stage_fd >= 0:
            os.close(stage_fd)
        if transaction_fd >= 0:
            os.close(transaction_fd)
        if not keep:
            for index, name in reversed(created):
                with suppress(OSError):
                    os.rmdir(name, dir_fd=descriptors[index])
        for descriptor in reversed(descriptors):
            os.close(descriptor)


def _work_report(
    repo: Path,
    work: Path,
    source_raw: bytes,
    sections: list[tuple[str, dict[str, Any], str]],
    conditions: bytes,
) -> dict[str, Any]:
    pairs = []
    for case, section, brief in sections:
        pairs.append(_pair(repo, work, case, section, conditions, brief))
    report = {
        "assessment": "SYNTHETIC_R14_DEMONSTRATIONS_NOT_QUALIFIED",
        "source_sha256": _digest(source_raw),
        "pair_count": len(pairs),
        "pairs": pairs,
        "actual_agent_outputs": False,
        "synthetic_commit_identifiers": True,
        "conditions_attested": False,
        "human_review": "NOT_RUN",
        "native_review": "NOT_RUN",
        "editorial_score": None,
        "publication_approved": False,
    }
    report["files"] = {
        path.relative_to(work).as_posix(): _digest(path.read_bytes())
        for path in sorted(work.rglob("*")) if path.is_file()
    }
    _write(work / "report.json", _json(report))
    return report


def generate(repo: Path, output: Path) -> dict[str, Any]:
    payload, available, source_raw = _source(repo)
    output = Path(os.path.abspath(os.fspath(output)))
    if not output.name:
        raise ValueError("sortie R14 invalide")
    _validate_output(repo, output)
    sections = [
        (case, section, definition["brief"])
        for case, definition in available.items()
        for section in _sections(case, payload["cases"][case])
    ]
    conditions = _json(payload["conditions"])
    with tempfile.TemporaryDirectory(prefix="clawfedora-r14-") as temporary:
        work = Path(temporary)
        report = _work_report(repo, work, source_raw, sections, conditions)
        report_raw = _json(report)
        _validate_output(repo, output)
        _publish(work, output, report, report_raw)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = generate(ROOT, args.output)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"R14_SYNTHETIC_DEMO_REFUSED: {type(exc).__name__}")
        return 2
    print(f"R14_SYNTHETIC_DEMOS pairs={report['pair_count']} assessment={report['assessment']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
