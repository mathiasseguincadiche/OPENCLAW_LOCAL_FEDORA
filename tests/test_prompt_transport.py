"""G01-3: the worker hands each prompt to OpenClaw through a private file, never argv.

The fake CLI below reads ``--message-file`` like the pinned binary does; the native
check (scripts/validation/check_termination_contract.py) repeats the essential cases
against the real binary. Sentinels are fictitious: no real secret is used here.
"""

from __future__ import annotations

import json
import logging
import os
import stat
import subprocess
import threading
import time
import traceback
from pathlib import Path
from typing import Any

import pytest
from test_daily_worker import planned as planned
from test_openclaw_termination import CONTRACT, EXPECTED, RECEIVED, _runner

from clawfedora import project_worker, prompt_transport
from clawfedora.openclaw_reply import TRUNCATED, IncompleteGeneration
from clawfedora.prompt_transport import (
    MESSAGE_FILE_MAX_BYTES,
    PREFIX,
    PromptTransportError,
    message_file,
    remove_leftovers,
)

ROOT = Path(__file__).resolve().parents[1]
SENTINEL = "sentinelle-fictive-g013"
PROMPTS = {
    "normal": f"Produis le livrable demandé. {SENTINEL}",
    "unicode": f"é à ü ß Œ 漢字 Ελληνικά 🚀 ﬁ \u00a0insécable {SENTINEL}",
    "multiline": f"ligne 1\n\n\tindentée\t \nligne finale  \n{SENTINEL}\n\n",
    "json": f'{{"clé": [1, "\\n", "\\"", null], "chemin": "C:\\\\x\\\\y.md"}} {SENTINEL}',
    "code": f"```python\nprint('{SENTINEL}')\n```\n```json\n{{\"a\": 1}}\n```\n",
    "spaces": f"   {SENTINEL} entouré d'espaces   ",
    "carriage": f"windows\r\nfin\r{SENTINEL}",
    # Past the kernel's 128 KiB single-argument limit, which --message could not carry.
    "large": SENTINEL + "\n" + "Paragraphe pédagogique long. " * 6000,
}


@pytest.fixture
def base(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A verified runtime directory of this test; returns its reserved area.

    ``/run/user/<uid>`` is replaced by a private directory under tmp_path, accepted as
    a tmpfs mount point; ``/tmp`` by a sticky directory under tmp_path. Every
    component above them is the real, verified path of tmp_path.
    """
    runtime = tmp_path / "run/user" / str(os.geteuid())
    runtime.mkdir(parents=True)
    runtime.chmod(0o700)
    shared = tmp_path / "tmp"
    shared.mkdir()
    shared.chmod(0o1777)
    monkeypatch.setattr(prompt_transport, "RUN_USER", str(tmp_path / "run/user"))
    monkeypatch.setattr(prompt_transport, "SHARED_TMP", str(shared))
    monkeypatch.setattr(prompt_transport, "_tmpfs_mount", lambda path: path == str(runtime))
    area = runtime / prompt_transport.AREA
    area.mkdir(mode=0o700)
    area.chmod(0o700)
    return area


def sweep(area: Path) -> int:
    descriptor = os.open(area, os.O_RDONLY | os.O_DIRECTORY)
    try:
        return remove_leftovers(descriptor)
    finally:
        os.close(descriptor)


def leftovers(base: Path) -> list[str]:
    return sorted(item.name for item in base.iterdir() if item.name.startswith(PREFIX))


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


# -- the content reaches OpenClaw exactly, through a private file only ---------------
@pytest.mark.parametrize("name", sorted(PROMPTS))
def test_the_worker_hands_the_exact_prompt_through_a_private_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path, name: str,
) -> None:
    runner, repairs, _ = _runner(monkeypatch, tmp_path, "json")
    assert runner("expert-recherche", PROMPTS[name], "s-" + name, schema=CONTRACT) == EXPECTED
    [received] = RECEIVED
    assert received["text"] == PROMPTS[name]  # byte for byte, nothing trimmed
    assert received["file_mode"] == 0o600 and received["dir_mode"] == 0o700
    assert received["owner"] == os.geteuid()
    assert received["path"].parent.parent == base and received["path"].name == "message.txt"
    assert not received["path"].parent.exists()  # removed once the CLI has returned
    assert repairs == [] and leftovers(base) == []


def test_argv_and_environment_never_carry_the_prompt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path,
) -> None:
    runner, _, _ = _runner(monkeypatch, tmp_path, "json")
    launches: list[tuple[list[str], dict[str, str]]] = []
    fake = project_worker.subprocess.run

    def spy(command: list[str], **kwargs: Any) -> Any:
        if command[1] == "agent":
            launches.append((list(command), dict(kwargs["env"])))
            # The file exists, is complete and private before the process starts.
            path = Path(command[command.index("--message-file") + 1])
            assert path.read_text(encoding="utf-8") == PROMPTS["normal"]
            assert mode(path) == 0o600 and mode(path.parent) == 0o700
        return fake(command, **kwargs)

    monkeypatch.setattr(project_worker.subprocess, "run", spy)
    runner("expert-recherche", PROMPTS["normal"], "s-argv", schema=CONTRACT)
    [(command, env)] = launches
    assert "--message" not in command and command.count("--message-file") == 1
    assert SENTINEL not in json.dumps(command) and SENTINEL not in json.dumps(env)
    # The other options keep their place and value.
    assert command[:6] == ["openclaw", "agent", "--agent", "expert-recherche",
                           "--session-id", "s-argv"]
    assert command[-3:] == ["--json", "--timeout", "600"]
    assert not any(SENTINEL in value for value in os.environ.values())


def test_reasoning_option_is_kept_for_the_reasoning_role(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path,
) -> None:
    runner, _, _ = _runner(monkeypatch, tmp_path, "thinking")
    commands: list[list[str]] = []
    fake = project_worker.subprocess.run

    def spy(command: list[str], **kwargs: Any) -> Any:
        commands.append(command)
        return fake(command, **kwargs)

    monkeypatch.setattr(project_worker.subprocess, "run", spy)
    runner("ingenieur-devops", PROMPTS["normal"], "s-think", schema=CONTRACT)
    [agent] = [command for command in commands if command[1] == "agent"]
    thinking = project_worker.role_thinking(ROOT, "ingenieur-devops")
    assert thinking is not None
    assert agent[agent.index("--message-file") + 2:] == [
        "--thinking", thinking, "--json", "--timeout", "600",
    ]


# -- cleanup after every ordinary end, the first error always kept -------------------
@pytest.mark.parametrize("name,failure", [
    ("length_invalid", IncompleteGeneration),
    ("drop", IncompleteGeneration),
    ("empty", IncompleteGeneration),
    ("text", ValueError),  # a normal end with an answer that is not JSON
])
def test_the_file_is_removed_after_every_kind_of_end(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path, name: str,
    failure: type[Exception],
) -> None:
    runner, _, _ = _runner(monkeypatch, tmp_path, name)
    with pytest.raises(failure) as caught:
        runner("expert-recherche", PROMPTS["multiline"], "s-" + name, schema=CONTRACT)
    assert [item["text"] for item in RECEIVED] == [PROMPTS["multiline"]]
    assert leftovers(base) == []
    assert SENTINEL not in "".join(traceback.format_exception(caught.value))
    if name == "length_invalid":
        assert isinstance(caught.value, IncompleteGeneration)
        assert caught.value.reason == TRUNCATED  # still a blocking truncation


@pytest.mark.parametrize("raised", [
    OSError("binaire openclaw absent"), RuntimeError("panne"), KeyboardInterrupt(),
])
def test_a_launch_failure_or_interruption_still_removes_the_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path, raised: BaseException,
) -> None:
    runner, _, _ = _runner(monkeypatch, tmp_path, "json")
    fake = project_worker.subprocess.run
    paths: list[Path] = []

    def fail(command: list[str], **kwargs: Any) -> Any:
        if command[1] != "agent":
            return fake(command, **kwargs)
        paths.append(Path(command[command.index("--message-file") + 1]))
        raise raised

    monkeypatch.setattr(project_worker.subprocess, "run", fail)
    with pytest.raises(type(raised)):
        runner("expert-recherche", PROMPTS["normal"], "s-launch", schema=CONTRACT)
    assert len(paths) == 1 and not paths[0].parent.exists() and leftovers(base) == []


def test_a_cli_timeout_stays_uncertain_and_its_error_never_holds_the_prompt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path,
) -> None:
    runner, _, _ = _runner(monkeypatch, tmp_path, "json")
    fake = project_worker.subprocess.run

    def expire(command: list[str], **kwargs: Any) -> Any:
        if command[1] != "agent":
            return fake(command, **kwargs)
        assert Path(command[command.index("--message-file") + 1]).is_file()
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(project_worker.subprocess, "run", expire)
    with pytest.raises(IncompleteGeneration, match="exécution incertaine") as caught:
        runner("expert-recherche", PROMPTS["normal"], "s-timeout", schema=CONTRACT)
    assert caught.value.reason == "timeout"
    assert caught.value.__cause__ is None and caught.value.__suppress_context__
    assert SENTINEL not in "".join(traceback.format_exception(caught.value))
    assert leftovers(base) == []


def test_a_timed_out_task_is_still_blocked_as_uncertain(
    planned: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path,
) -> None:
    from clawfedora.project_engine import ready_tasks

    runtime, project = planned
    runner, _, _ = _runner(monkeypatch, tmp_path, "json")
    fake = project_worker.subprocess.run

    def expire(command: list[str], **kwargs: Any) -> Any:
        if command[1] != "agent":
            return fake(command, **kwargs)
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr(project_worker.subprocess, "run", expire)
    results = project_worker.run_project_tasks(ROOT, runtime, project, runner=runner)
    assert results[0]["status"] == "FAIL" and results[0]["failure_code"] == "uncertain_execution"
    assert ready_tasks(ROOT, project) == []  # blocked until an approved revision
    assert leftovers(base) == []


# -- a prompt that cannot be prepared safely never starts a process ------------------
def _no_launch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Any, list[Any]]:
    runner, _, _ = _runner(monkeypatch, tmp_path, "json")
    fake = project_worker.subprocess.run
    agents: list[Any] = []

    def run(command: list[str], **kwargs: Any) -> Any:
        if command[1] == "agent":
            agents.append(command)
        return fake(command, **kwargs)

    monkeypatch.setattr(project_worker.subprocess, "run", run)
    return runner, agents


@pytest.mark.parametrize("prompt,match", [
    ("", "vide"), ("  \n\t ", "vide"), ("\ufeffConsigne", "U\\+FEFF"),
    ("demi-paire \ud800", "UTF-8"), ("x" * (MESSAGE_FILE_MAX_BYTES + 1), "4 Mio"),
])
def test_a_prompt_openclaw_would_alter_or_refuse_is_refused_before_launch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path, prompt: str, match: str,
) -> None:
    runner, agents = _no_launch(monkeypatch, tmp_path)
    with pytest.raises(PromptTransportError, match=match) as caught:
        runner("expert-recherche", prompt, "s-refused", schema=CONTRACT)
    assert agents == [] and leftovers(base) == []
    # A fixed message: the prompt is neither quoted nor chained to the error.
    assert caught.value.__cause__ is None
    assert str(caught.value).startswith("transport du prompt :")
    assert "Consigne" not in str(caught.value) and "demi-paire" not in str(caught.value)


def test_the_limit_is_exactly_the_cli_one() -> None:
    with message_file("é" * (MESSAGE_FILE_MAX_BYTES // 2)) as path:
        assert path.stat().st_size == MESSAGE_FILE_MAX_BYTES


def _is_message(fd: int) -> bool:
    """Only the transport's own file: the os module is shared with the whole worker."""
    try:
        target = os.readlink(f"/proc/self/fd/{fd}")
    except OSError:
        return False
    return PREFIX in target and target.endswith("/message.txt")


@pytest.mark.parametrize("step", ["mkdir", "open", "write", "fstat"])
def test_a_creation_or_write_failure_launches_nothing_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path, step: str,
) -> None:
    runner, agents = _no_launch(monkeypatch, tmp_path)
    module = prompt_transport
    if step == "mkdir":
        original_mkdir = os.mkdir

        def no_space(path: Any, *args: Any, **kwargs: Any) -> None:
            if str(path).startswith(PREFIX):
                raise OSError(28, "ENOSPC")
            original_mkdir(path, *args, **kwargs)

        monkeypatch.setattr(module.os, "mkdir", no_space)
    elif step == "open":
        original_open = os.open

        def refuse(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
            if path == "message.txt":
                raise OSError(13, "EACCES")
            return original_open(path, flags, *args, **kwargs)

        monkeypatch.setattr(module.os, "open", refuse)
    elif step == "write":
        original_write = os.write

        def full(fd: int, data: Any) -> int:
            if _is_message(fd):
                raise OSError(28, "ENOSPC")
            return original_write(fd, data)

        monkeypatch.setattr(module.os, "write", full)
    else:
        original = os.fstat

        def short(fd: int) -> os.stat_result:
            info = original(fd)
            if _is_message(fd):  # the written file: pretend a short write
                values = list(info)
                values[stat.ST_SIZE] = 1
                return os.stat_result(values)
            return info

        monkeypatch.setattr(module.os, "fstat", short)
    with pytest.raises(PromptTransportError, match="transport du prompt") as caught:
        runner("expert-recherche", PROMPTS["normal"], "s-" + step, schema=CONTRACT)
    assert agents == [] and leftovers(base) == []
    assert SENTINEL not in "".join(traceback.format_exception(caught.value))


def test_there_is_no_fallback_to_the_message_option() -> None:
    source = Path(project_worker.__file__).read_text(encoding="utf-8")
    assert '"--message",' not in source and '"--message"' not in source
    assert source.count('"--message-file"') == 1


# -- a cleanup failure never hides the first error, nor fails a finished turn --------
def test_a_cleanup_failure_keeps_the_truncation_and_logs_no_content(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    runner, _, _ = _runner(monkeypatch, tmp_path, "length_invalid")
    original_rmdir = os.rmdir

    def busy(path: Any, *args: Any, **kwargs: Any) -> None:
        if PREFIX in str(path):
            raise OSError(16, "EBUSY")
        original_rmdir(path, *args, **kwargs)

    monkeypatch.setattr(prompt_transport.os, "rmdir", busy)
    with caplog.at_level(logging.WARNING), pytest.raises(IncompleteGeneration) as caught:
        runner("expert-recherche", PROMPTS["normal"], "s-busy", schema=CONTRACT)
    assert caught.value.reason == TRUNCATED and caught.value.__context__ is None
    assert "non supprimé (EBUSY)" in caplog.text and SENTINEL not in caplog.text
    # The file itself is gone; only the empty private directory is left for later.
    [left] = leftovers(base)
    assert list((base / left).iterdir()) == [] and mode(base / left) == 0o700


def test_a_cleanup_failure_after_a_valid_turn_never_replays_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    runner, _, _ = _runner(monkeypatch, tmp_path, "json")
    original_unlink = os.unlink

    def denied(path: Any, *args: Any, **kwargs: Any) -> None:
        if path == "message.txt" and "dir_fd" in kwargs:
            raise OSError(1, "EPERM")
        original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(prompt_transport.os, "unlink", denied)
    with caplog.at_level(logging.WARNING):
        assert runner("expert-recherche", PROMPTS["normal"], "s-ok", schema=CONTRACT) == EXPECTED
    assert len(RECEIVED) == 1 and SENTINEL not in caplog.text
    assert "non supprimé (EPERM)" in caplog.text
    [left] = leftovers(base)
    assert mode(base / left / "message.txt") == 0o600  # still private until the next call


# -- several invocations never share or overwrite a file -----------------------------
def test_successive_and_concurrent_calls_never_collide(base: Path) -> None:
    with message_file("premier") as first, message_file("second") as second:
        assert first != second and first.parent != second.parent
        assert first.read_text() == "premier" and second.read_text() == "second"
    seen: dict[int, tuple[Path, bool]] = {}
    barrier = threading.Barrier(12)

    def call(index: int) -> None:
        with message_file(f"appel {index} {SENTINEL}") as path:
            barrier.wait(timeout=10)
            seen[index] = (path, path.read_text() == f"appel {index} {SENTINEL}")

    threads = [threading.Thread(target=call, args=(index,)) for index in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len({path for path, _ in seen.values()}) == 12
    assert all(exact for _, exact in seen.values()) and leftovers(base) == []


# -- the location is verified from /, never trusted from the environment ------------
def test_the_runtime_directory_is_used_and_environment_variables_are_ignored(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path,
) -> None:
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir(mode=0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(elsewhere))
    monkeypatch.setenv("TMPDIR", str(elsewhere))
    with message_file("contenu") as path:
        assert path.parent.parent == base and mode(base) == 0o700
    assert list(elsewhere.iterdir()) == []


def _fallback(tmp_path: Path) -> Path:
    return tmp_path / "tmp" / f"{prompt_transport.AREA}-{os.geteuid()}"


@pytest.mark.parametrize("kind", [
    "not_tmpfs", "open_runtime", "writable_parent", "intermediate_link", "final_link",
])
def test_an_untrusted_runtime_path_falls_back_to_the_sticky_tmp(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path, kind: str,
) -> None:
    runtime = base.parent
    target = tmp_path / "target"
    (target / "user" / runtime.name).mkdir(parents=True)
    (target / "user" / runtime.name).chmod(0o700)
    if kind == "not_tmpfs":
        monkeypatch.setattr(prompt_transport, "_tmpfs_mount", lambda _path: False)
    elif kind == "open_runtime":
        runtime.chmod(0o755)
    elif kind == "writable_parent":
        runtime.parent.chmod(0o777)  # another account could swap /run/user/<uid>
    elif kind == "intermediate_link":
        (tmp_path / "linked").symlink_to(target)
        linked = tmp_path / "linked/user"
        monkeypatch.setattr(prompt_transport, "RUN_USER", str(linked))
        monkeypatch.setattr(prompt_transport, "_tmpfs_mount",
                            lambda path: path == f"{linked}/{runtime.name}")
    else:
        moved = tmp_path / "run/user-real"
        runtime.rename(moved)
        runtime.symlink_to(target / "user" / runtime.name)
    with message_file("contenu") as path:
        assert path.parent.parent == _fallback(tmp_path)
        assert mode(path.parent.parent) == 0o700 and mode(path) == 0o600
    # Nothing was ever written through the untrusted path.
    assert list((target / "user" / runtime.name).iterdir()) == []


def test_a_path_owned_by_another_account_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path,
) -> None:
    uid = os.geteuid()
    monkeypatch.setattr(prompt_transport.os, "geteuid", lambda: uid + 1 if uid else 4242)
    other = tmp_path / "run/user" / str(prompt_transport.os.geteuid())
    other.mkdir()
    other.chmod(0o700)
    monkeypatch.setattr(prompt_transport, "_tmpfs_mount", lambda path: path == str(other))
    # The components belong to the real test user, not to the pretended one: refused
    # on the path (ordinary user) or, when the test runs as root (trusted as owner of
    # system directories), on the reserved area that root would create.
    with pytest.raises(PromptTransportError, match="aucun répertoire|non privé"), \
            message_file("x"):
        pass
    assert not (other / prompt_transport.AREA).exists()


@pytest.mark.parametrize("kind", ["open_tmp", "relative"])
def test_without_any_trusted_directory_nothing_is_written(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path, kind: str,
) -> None:
    monkeypatch.setattr(prompt_transport, "_tmpfs_mount", lambda _path: False)
    if kind == "open_tmp":
        (tmp_path / "tmp").chmod(0o777)  # world-writable without the sticky bit
    else:
        monkeypatch.setattr(prompt_transport, "SHARED_TMP", "tmp")
    with pytest.raises(PromptTransportError, match="aucun répertoire"), message_file("x"):
        pass
    assert not _fallback(tmp_path).exists()


@pytest.mark.parametrize("kind", ["link", "open", "file"])
def test_a_reserved_area_taken_or_weakened_by_someone_else_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path, kind: str,
) -> None:
    monkeypatch.setattr(prompt_transport, "_tmpfs_mount", lambda _path: False)
    area = _fallback(tmp_path)
    decoy = tmp_path / "decoy"
    decoy.mkdir(mode=0o700)
    if kind == "link":
        area.symlink_to(decoy)
    elif kind == "open":
        area.mkdir()
        area.chmod(0o755)
    else:
        area.write_text("x")
    with pytest.raises(PromptTransportError, match="réservé"), message_file("x"):
        pass
    assert list(decoy.iterdir()) == []


@pytest.mark.skipif(os.geteuid() != 0, reason="changer de propriétaire exige root")
def test_a_reserved_area_of_another_account_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path,
) -> None:
    monkeypatch.setattr(prompt_transport, "_tmpfs_mount", lambda _path: False)
    area = _fallback(tmp_path)
    area.mkdir(mode=0o700)
    os.chown(area, 4242, 4242)
    with pytest.raises(PromptTransportError, match="non privé"), message_file("x"):
        pass


def test_only_a_tmpfs_mount_point_counts_as_a_runtime_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    table = tmp_path / "mountinfo"
    table.write_text(
        "30 1 0:27 / /run/user/1000 rw,nosuid,nodev shared:5 - tmpfs tmpfs rw,mode=700\n"
        "31 1 8:1 / /run/user/1001 rw - ext4 /dev/sda1 rw\n"
        "32 1 0:28 / /run/user rw - tmpfs tmpfs rw\n", encoding="utf-8",
    )
    monkeypatch.setattr(prompt_transport, "MOUNTINFO", str(table))
    assert prompt_transport._tmpfs_mount("/run/user/1000")
    assert not prompt_transport._tmpfs_mount("/run/user/1001")  # not tmpfs
    assert not prompt_transport._tmpfs_mount("/run/user/1002")  # not a mount point
    monkeypatch.setattr(prompt_transport, "MOUNTINFO", str(tmp_path / "absent"))
    assert not prompt_transport._tmpfs_mount("/run/user/1000")


def test_the_file_is_private_even_under_a_permissive_umask(base: Path) -> None:
    previous = os.umask(0)
    try:
        with message_file("contenu") as path:
            assert mode(path) == 0o600 and mode(path.parent) == 0o700
    finally:
        os.umask(previous)


# -- an interruption while the file is prepared --------------------------------------
@pytest.mark.parametrize("step", ["open_directory", "write"])
def test_an_interruption_during_preparation_cleans_up_and_is_kept(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path, step: str,
) -> None:
    runner, agents = _no_launch(monkeypatch, tmp_path)
    if step == "write":
        original_write = os.write

        def interrupted(fd: int, data: Any) -> int:
            if _is_message(fd):
                raise KeyboardInterrupt
            return original_write(fd, data)

        monkeypatch.setattr(prompt_transport.os, "write", interrupted)
    else:
        original_open = os.open

        def interrupted_open(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
            if str(path).startswith(PREFIX):
                raise KeyboardInterrupt
            return original_open(path, flags, *args, **kwargs)

        monkeypatch.setattr(prompt_transport.os, "open", interrupted_open)
    with pytest.raises(KeyboardInterrupt):
        runner("expert-recherche", PROMPTS["normal"], "s-ctrl-c", schema=CONTRACT)
    assert agents == [] and leftovers(base) == []


def test_a_failed_cleanup_during_preparation_keeps_the_first_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, base: Path,
) -> None:
    runner, agents = _no_launch(monkeypatch, tmp_path)
    original_write, original_unlink = os.write, os.unlink

    def full(fd: int, data: Any) -> int:
        if _is_message(fd):
            raise OSError(28, "ENOSPC")
        return original_write(fd, data)

    def denied(path: Any, *args: Any, **kwargs: Any) -> None:
        if path == "message.txt" and "dir_fd" in kwargs:
            raise OSError(1, "EPERM")
        original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(prompt_transport.os, "write", full)
    monkeypatch.setattr(prompt_transport.os, "unlink", denied)
    with pytest.raises(PromptTransportError, match="ENOSPC") as caught:
        runner("expert-recherche", PROMPTS["normal"], "s-enospc", schema=CONTRACT)
    assert "EPERM" not in str(caught.value) and agents == []
    # The directory stays private, inside the reserved area, for the next call.
    [left] = leftovers(base)
    assert mode(base / left) == 0o700


# -- leftovers of a stopped process: only inside the reserved area -------------------
def _leftover(area: Path, name: str, *, content: bool = True) -> Path:
    directory = area / (PREFIX + name)
    directory.mkdir(mode=0o700)
    directory.chmod(0o700)
    if content:
        (directory / "message.txt").write_text(SENTINEL)
    return directory


def test_leftovers_of_dead_invocations_are_removed_and_nothing_else(
    monkeypatch: pytest.MonkeyPatch, base: Path, tmp_path: Path,
) -> None:
    dead = _leftover(base, "dead")
    empty = _leftover(base, "empty", content=False)
    foreign = _leftover(base, "foreign")
    (foreign / "autre.txt").write_text("inconnu")
    shared = _leftover(base, "shared")
    shared.chmod(0o750)
    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / "message.txt").write_text("à garder")
    (base / (PREFIX + "link")).symlink_to(victim)
    (base / "autre-dossier").mkdir()
    held = _leftover(base, "held")
    now = time.time()
    monkeypatch.setattr(prompt_transport.time, "time", lambda: now + 120)
    import fcntl

    descriptor = os.open(held, os.O_RDONLY | os.O_DIRECTORY)
    fcntl.flock(descriptor, fcntl.LOCK_EX)
    try:
        assert sweep(base) == 2  # only dead and empty
    finally:
        os.close(descriptor)
    assert not dead.exists() and not empty.exists()
    assert foreign.exists() and shared.exists() and held.exists()
    assert (victim / "message.txt").read_text() == "à garder"
    assert (base / "autre-dossier").exists()


def test_a_directory_outside_the_reserved_area_is_never_removed(
    monkeypatch: pytest.MonkeyPatch, base: Path, tmp_path: Path,
) -> None:
    # Same layout, same owner, same mode, old and unlocked: but not in the area.
    beside = _leftover(base.parent, "beside")
    in_tmp = _leftover(tmp_path / "tmp", "in-tmp")
    stray = _leftover(tmp_path, "stray")
    now = time.time()
    monkeypatch.setattr(prompt_transport.time, "time", lambda: now + 3600)
    with message_file("suivant"):
        pass
    assert beside.exists() and in_tmp.exists() and stray.exists()
    assert (beside / "message.txt").read_text() == SENTINEL


def test_a_fresh_directory_is_never_taken_for_a_leftover(base: Path) -> None:
    fresh = _leftover(base, "fresh")
    assert sweep(base) == 0 and fresh.exists()


def test_an_active_invocation_keeps_its_file(
    monkeypatch: pytest.MonkeyPatch, base: Path,
) -> None:
    now = time.time()
    with message_file("en cours") as path:
        monkeypatch.setattr(prompt_transport.time, "time", lambda: now + 3600)
        assert sweep(base) == 0
        with message_file("autre appel") as other:  # its own sweep runs here too
            assert other != path
        assert path.read_text() == "en cours"
    assert leftovers(base) == []


def test_a_leftover_is_removed_by_the_next_call(
    monkeypatch: pytest.MonkeyPatch, base: Path,
) -> None:
    _leftover(base, "killed")
    now = time.time()
    monkeypatch.setattr(prompt_transport.time, "time", lambda: now + 120)
    with message_file("suivant") as path:
        assert leftovers(base) == [path.parent.name]
    assert leftovers(base) == []
