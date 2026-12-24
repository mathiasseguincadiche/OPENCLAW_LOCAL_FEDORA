"""G05-T5b: files attached in a native conversation (U03, U07; T-12, T-13, T-16, T-22)."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import signal
import subprocess
import sys
import uuid
import zipfile
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from test_native_admission_hook import _run
from test_session_projects import (
    CANARY,
    HEAD,
    KEY,
    WRITE,
    bind,
    drive,
    runtime,
    said,
    session,
    tree,
)

from clawfedora import native_attachments, native_integrations, project_intake
from clawfedora.project_worker import worker_lock

__all__ = ["runtime"]  # the fixture: two indexed projects, alpha and beta
ROOT = Path(__file__).resolve().parents[1]


def zipped(**members: str) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, value in members.items():
            archive.writestr({"types": "[Content_Types].xml", "document": "word/document.xml",
                              "macro": "word/vbaProject.bin"}.get(name, name), value)
    return output.getvalue()


def picture(kind: str = "PNG", shade: int = 1) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (8, 8), (shade, 2, 3)).save(output, kind)
    return output.getvalue()


def upload(runtime: Path, name: str, data: bytes) -> str:
    """As the Gateway stores it: cleaned name, identifier, extension."""
    inbox = runtime / "state/openclaw/media/inbound"
    inbox.mkdir(parents=True, exist_ok=True)
    stem, dot, suffix = name.rpartition(".")
    stored = f"{stem if dot else name}---{uuid.uuid4()}{dot and '.' + suffix}"
    (inbox / stored).write_bytes(data)
    return stored


def join(runtime: Path, *stored: str, **extra: Any) -> str:
    request = {"inbox": str(runtime / "state/openclaw/media/inbound"), "files": list(stored),
               "args": "", **extra}
    return str(native_integrations.handle(
        runtime, ROOT, session(op="joindre", **request))["text"])


def intake(runtime: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in (runtime / "projects/alpha/intake").iterdir()}


def content(runtime: Path) -> dict[str, str]:
    """Names and digests: a rolled back intake rewrites its inventory, identical."""
    return {name: digest for name, (digest, _) in tree(runtime / "projects").items()}


# ------------------------------------------------------- reception by the project

def test_files_enter_the_bound_project_with_their_exact_bytes(runtime: Path) -> None:
    bind(runtime, "alpha")
    beta, before = tree(runtime / "projects/beta"), intake(runtime)
    files = {"note.md": b"# Ornithorynque\n", "rapport.docx": zipped(
        types="<T/>", document="<d>Zygomatique</d>"), "écran.png": picture(),
        "photo.jpg": picture("JPEG"), "doc.pdf": b"%PDF-1.4\n%%EOF\n"}
    answer = join(runtime, *(upload(runtime, *item) for item in files.items()))
    assert intake(runtime) == before | files
    assert "5 fichier(s) ajouté(s)" in answer and "jamais une consigne" in answer
    for data in files.values():
        assert hashlib.sha256(data).hexdigest()[:16] in answer
    assert "Ornithorynque" in native_integrations.handle(
        runtime, ROOT, session(op="chercher", args="ornithorynque"))["text"]
    assert tree(runtime / "projects/beta") == beta
    assert not list((runtime / "state").glob("joindre-*"))


def test_a_same_name_never_replaces_and_a_same_content_is_not_added(runtime: Path) -> None:
    bind(runtime, "alpha")
    first, second = picture(shade=1), picture(shade=9)
    join(runtime, upload(runtime, "image.png", first))
    answer = join(runtime, upload(runtime, "image.png", second), upload(runtime, "x.png", first))
    assert "image-2.png" in answer and "Déjà dans le projet" in answer
    kept = intake(runtime)
    assert kept["image.png"] == first and kept["image-2.png"] == second and "x.png" not in kept
    again = join(runtime, upload(runtime, "y.png", first))
    assert "ajouté(s)" not in again and intake(runtime) == kept


@pytest.mark.parametrize(("name", "data", "words"), [
    ("a.zip", zipped(x="y"), "format non accepté"),
    ("prog", b"\x7fELF\0", "format non accepté"),
    ("page.html", b"<script></script>", "format non accepté"),
    ("dessin.svg", b"<svg/>", "format non accepté"),
    ("photo.gif", picture("GIF"), "invalide"),
    ("faux.png", b"pas une image", "image illisible"),
    ("faux.png", picture("JPEG"), "type divergent"),
    ("faux.pdf", b"MZ", "ne correspond pas"),
    ("faux.docx", b"PK rien", "ne correspond pas"),
    ("faux.docx", zipped(x="y"), "ne correspond pas"),
    ("faux.odt", zipped(types="x"), "ne correspond pas"),
    ("macro.docx", zipped(types="x", macro="x"), "macros"),
    ("macro.odt", zipped(mimetype="x", **{"Basic/Standard/M.xml": "Sub"}), "macros"),
    ("script.odt", zipped(mimetype="x", **{"Scripts/python/x.py": "x"}), "macros"),
    ("ancienne.xlsx", zipped(types="x", **{"xl/macrosheets/s.xml": "x"}), "macros"),
    ("binaire.txt", b"a\0b", "ne correspond pas"),
    ("latin.txt", "é".encode("latin-1"), "UTF-8"),
    ("vide.txt", b"", "vide"),
    (".env.txt", b"A=1", "nom de fichier refusé"),
    ("n" * 121 + ".txt", b"A", "nom de fichier refusé"),
    ("cle.txt", b"ghp_" + b"A1b2C3d4" * 4, "secret potentiel")])
def test_a_refused_file_refuses_the_whole_message(runtime: Path, name: str, data: bytes,
                                                  words: str) -> None:
    bind(runtime, "alpha")
    good, before = upload(runtime, "bon.md", b"bon"), content(runtime)
    with pytest.raises(ValueError, match=words):
        join(runtime, good, upload(runtime, name, data))
    assert content(runtime) == before
    assert not list((runtime / "state").glob("joindre-*"))


def test_only_the_stored_uploads_can_be_named(runtime: Path) -> None:
    bind(runtime, "alpha")
    before = tree(runtime / "projects")
    inbox = runtime / "state/openclaw/media/inbound"
    stored = upload(runtime, "note.md", b"note")
    link = f"lien---{uuid.uuid4()}.md"
    (inbox / link).symlink_to(runtime / "projects/beta/project.json")
    pipe = f"tube---{uuid.uuid4()}.md"
    os.mkfifo(inbox / pipe)
    for name in ("../../../x.md", "note.md", f"a/b---{uuid.uuid4()}.md", "", ".", stored + "\n"):
        with pytest.raises(ValueError, match="référence"):
            join(runtime, name)
    with pytest.raises(ValueError, match="fichier ordinaire"):
        join(runtime, pipe)
    for name in (link, f"absent---{uuid.uuid4()}.md"):
        with pytest.raises((OSError, ValueError)):
            join(runtime, name)
    linked = runtime / "autre/media/inbound"
    linked.parent.mkdir(parents=True)
    linked.symlink_to(inbox)
    with pytest.raises(OSError):
        join(runtime, stored, inbox=str(linked))
    copy = runtime / "projects/beta/intake"
    (copy / stored).write_bytes(b"autre dossier")
    before = tree(runtime / "projects")
    for folder in (str(copy), "media/inbound", None):
        with pytest.raises(ValueError, match="dossier de réception"):
            join(runtime, stored, inbox=folder)
    with pytest.raises(ValueError, match="ne prend pas d'argument"):
        join(runtime, stored, args="beta")
    assert tree(runtime / "projects") == before


def test_limits(runtime: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bind(runtime, "alpha")
    before = tree(runtime / "projects")
    stored = [upload(runtime, f"n{i}.md", b"%d" % i * 6) for i in range(11)]
    for files, words in (([], "aucun fichier joint"), (stored, "10 fichiers"),
                         ([stored[0]] * 2, "10 fichiers"), ([1], "illisibles"),
                         ("x", "illisibles")):
        with pytest.raises(ValueError, match=words):
            join(runtime, files=files)
    monkeypatch.setattr(native_attachments, "MAX_TOTAL_BYTES", 11)
    with pytest.raises(ValueError, match="au total"):
        join(runtime, *stored[:2])
    monkeypatch.setattr(native_attachments, "MAX_FILE_BYTES", 5)
    with pytest.raises(ValueError, match="plus de"):
        join(runtime, stored[0])
    assert tree(runtime / "projects") == before


def test_nothing_enters_without_project_during_work_or_after_the_analysis(runtime: Path) -> None:
    stored = upload(runtime, "note.md", b"note")
    with pytest.raises(ValueError, match="aucun projet"):
        join(runtime, stored)
    bind(runtime, "alpha")
    before = tree(runtime / "projects")
    with worker_lock(runtime), pytest.raises(ValueError, match="déjà actif"):
        join(runtime, stored)
    assert tree(runtime / "projects") == before
    manifest = runtime / "projects/alpha/project.json"
    manifest.write_text(json.dumps({**json.loads(manifest.read_text()), "status": "ANALYZED"}))
    with pytest.raises(ValueError, match="figées"):
        join(runtime, stored)
    assert "note.md" not in intake(runtime)


def test_a_failed_reception_keeps_what_the_project_had(runtime: Path,
                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    """Whatever the step that fails, the sources and their extracted texts are intact."""
    project, before = runtime / "projects/alpha", content(runtime)
    assert (project / "context/ingestion/index.json").is_file()
    known = next((project / "intake").iterdir())
    with pytest.raises(ValueError, match="déjà présent"):
        project_intake.append_intake_items(ROOT, runtime, project, [known])
    assert content(runtime) == before
    source = runtime / "neuf.md"
    source.write_text("neuf")

    def broken(target: Path, _: Path) -> Path:
        (target / "context/ingestion").mkdir()
        (target / "context/ingestion/partiel").write_text("x")
        raise ValueError("extraction")

    monkeypatch.setattr(project_intake, "build_ingestion_index", broken)
    with pytest.raises(ValueError, match="extraction"):
        project_intake.append_intake_items(ROOT, runtime, project, [source])
    assert content(runtime) == before


# Every write of an addition, as (module attribute, how many calls pass before the stop).
STOPS = [("write_json", n) for n in range(4)] + [
    ("build_ingestion_index", 0), ("chmod_read_only_files", 0)]


@pytest.mark.parametrize("sig", [signal.SIGKILL, signal.SIGTERM])
@pytest.mark.parametrize(("step", "passed"), STOPS)
def test_an_interrupted_addition_is_undone(runtime: Path, step: str, passed: int,
                                           sig: signal.Signals) -> None:
    """The process dies: at once undone (time limit) or by the next addition (power cut)."""
    bind(runtime, "alpha")
    project, before = runtime / "projects/alpha", content(runtime)
    stored = upload(runtime, "note.md", b"note")
    script = f"""
import os, sys
from clawfedora import native_integrations, project_intake
real, left = project_intake.{step}, [{passed}]
def stop(*args):
    left[0] -= 1
    if left[0] == -1:
        os.kill(os.getpid(), {int(sig)})
    return real(*args)
project_intake.{step} = stop
sys.exit(native_integrations.main())
"""
    request = session(op="joindre", args="", files=[stored],
                      inbox=str(runtime / "state/openclaw/media/inbound"))
    done = subprocess.run([sys.executable, "-c", script], input=json.dumps(request), text=True,
                          capture_output=True, check=False, env={
                              **os.environ, "OPENCLAW_LOCAL_FEDORA_ROOT": str(runtime)})
    assert done.returncode == (-9 if sig == signal.SIGKILL else 3), done.stderr
    if sig == signal.SIGTERM:
        assert content(runtime) == before
    elif project_intake.validate_input_integrity(project):
        assert "interrompu" in project_intake.validate_input_integrity(project)[0]
    assert "1 fichier(s) ajouté(s)" in join(runtime, stored)
    assert project_intake.validate_input_integrity(project) == []
    assert sorted(p.name for p in (project / "context").iterdir() if p.name[0] == ".") == []


def test_a_failed_folder_import_leaves_nothing(runtime: Path,
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    project, before = runtime / "projects/alpha", content(runtime)
    folder = runtime / "GitHub-x"
    folder.mkdir()
    (folder / "a.md").write_text("a")

    def broken(*_: Any) -> None:
        raise ValueError("extraction")

    monkeypatch.setattr(project_intake, "build_ingestion_index", broken)
    with pytest.raises(ValueError, match="extraction"):
        project_intake.append_intake_items(ROOT, runtime, project, [folder])
    assert content(runtime) == before and not (project / "intake/GitHub-x").exists()


def test_a_copy_that_differs_is_said(runtime: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bind(runtime, "alpha")
    received = project_intake.append_intake_items

    def altered(repo: Path, root: Path, project: Path, items: list[Path]) -> Any:
        items[0].write_bytes(b"autre")
        return received(repo, root, project, items)

    monkeypatch.setattr(native_attachments, "append_intake_items", altered)
    with pytest.raises(ValueError, match="diffère"):
        join(runtime, upload(runtime, "note.md", b"note"))


def test_a_failed_index_is_said(runtime: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bind(runtime, "alpha")

    def broken(*_: Any) -> None:
        raise ValueError("index")

    monkeypatch.setattr(native_attachments.knowledge, "build_index", broken)
    answer = join(runtime, upload(runtime, "note.md", b"note"))
    assert "ajouté(s)" in answer and "n'a pas pu être refait" in answer
    assert "note.md" in intake(runtime)


# ------------------------------------------------------- the toolkit's two locks

def received(content: str, *files: dict[str, str], ident: str = "m1", body: str | None = None,
             key: str = KEY) -> list[dict[str, Any]]:
    """The two host events of one message, in the order measured on the candidate."""
    event = {"messageId": ident, "sessionKey": key, "content": content}
    return [{"kind": "hook", "name": "message_received", "event": {**event, "media": list(files)}},
            {"kind": "hook", "name": "before_dispatch",
             "event": {**event, "body": content if body is None else body}}]


def media(mime: str, name: str = "x") -> dict[str, str]:
    return {"path": f"/s/media/inbound/{name}", "contentType": mime, "kind": "document"}


PNG, PDF = media("image/png"), media("application/pdf")


@pytest.mark.parametrize(("words", "files", "refusal"), [
    ("Question", [], None), ("Question", [PNG], None), ("Question", [PNG] * 4, None),
    ("/joindre", [PDF], None), ("  /JOINDRE", [PDF, PNG], None),
    ("Question", [PNG] * 5, "4 images au plus"), ("Question", [PDF], "que des images"),
    ("Question", [PNG, PDF], "que des images"), ("Question", [media("image/svg+xml")], "images"),
    ("Question", [media("constructor")], "images"), ("Question", [{}], "images"),
    ("/capacites", [PNG], "ne prend pas de fichier"), ("/joindrex", [PNG], "ne prend pas"),
    ("Voir /joindre", [PDF], "que des images")])
def test_what_a_message_may_carry(runtime: Path, words: str, files: list[dict[str, str]],
                                  refusal: str | None) -> None:
    _, answer = drive(runtime, received(words, *files))
    if refusal is None:
        assert answer is None
    else:
        assert answer["handled"] is True and refusal in answer["text"]
        assert "Rien n'a été transmis au modèle" in answer["text"]


def test_an_unidentified_file_is_refused(runtime: Path) -> None:
    note = "Q\n[media attached: media://inbound/x]"
    alone = received("Q", body=note)[1]
    other = received("Q", PNG, ident="m2")[0]
    once = received("/capacites", PNG)
    answers = drive(runtime, [other, alone, *once, received("/capacites", body=note)[1]])
    assert "pas pu être identifiées" in answers[1]["text"]
    assert "ne prend pas de fichier" in answers[3]["text"]
    assert "pas pu" in answers[4]["text"]  # what a message announced serves once


def test_a_file_waits_for_the_answer_in_progress(tmp_path: Path) -> None:
    """Measured on the candidate: sent at once, an image is lost and a refusal breaks the
    answer being written. Another conversation does not wait."""
    text = [{"path": "/s/note.txt", "contentType": "text/plain"}]
    message: dict[str, object] = {"action": "message", "mode": "native", "media": text,
                                  "content": "Lis"}
    answered: dict[str, object] = {"action": "answered", "mode": "native", "ms": 400}
    result: dict[str, Any] = _run(tmp_path, [
        {"name": "admitted", "runId": "r1", "mode": "native"},
        {**message, "name": "file"},
        {**message, "name": "elsewhere", "sessionKey": "agent:chef-operations:s2"},
        {"name": "plain", "action": "message", "mode": "native", "content": "Encore"},
        {**answered, "name": "other", "of": "elsewhere"},
        {**answered, "name": "steered", "of": "plain"},
        {**answered, "name": "during", "of": "file"},
        # The next question is admitted: it speaks for itself from there.
        {"name": "next", "runId": "r2", "mode": "native"},
        {"name": "end1", "action": "end", "runId": "r1", "mode": "native"},
        {**answered, "name": "between", "of": "file", "ms": 1500},
        {"name": "end2", "action": "end", "runId": "r2", "mode": "native"},
        # The host still writes the answer just after its end.
        {**answered, "name": "settling", "of": "file", "ms": 300},
        {**answered, "name": "after", "of": "file", "ms": 3000}])
    assert result["settling"]["outcome"] == "waiting"
    assert "Fichiers non lus" in result["other"]["outcome"]["text"]
    assert result["steered"]["outcome"] == {"text": None, "ms": result["steered"]["outcome"]["ms"]}
    assert result["during"]["outcome"] == result["between"]["outcome"] == "waiting"
    assert "Fichiers non lus" in result["after"]["outcome"]["text"]


def test_a_file_waits_for_a_question_not_admitted_yet(tmp_path: Path) -> None:
    image = [{"path": "/s/a.png", "contentType": "image/png"}]
    message: dict[str, object] = {"action": "message", "mode": "native", "content": "Q"}
    answered: dict[str, object] = {"action": "answered", "mode": "native", "of": "image"}
    result: dict[str, Any] = _run(tmp_path, [
        {**message, "name": "question"}, {**message, "name": "image", "media": image},
        {**answered, "name": "before", "ms": 1300},
        {"name": "refused", "runId": "r1", "mode": "refused"},
        {**answered, "name": "after", "ms": 3000}])
    assert result["before"]["outcome"] == "waiting"
    assert result["after"]["outcome"]["text"] is None


def admitted(runtime: Path, prompt: str, *images: tuple[str, bytes]) -> bool:
    """False when the attachment lock refuses; the admission itself is refused anyway."""
    step = {"kind": "hook", "name": "before_agent_run", "ctx": {"runId": "r1"}, "event": {
        "prompt": prompt, "images": [{"type": "image", "mimeType": mime,
                                      "data": base64.b64encode(data).decode()}
                                     for mime, data in images]}}
    answer, = drive(runtime, [step])
    assert answer["outcome"] == "block"
    return "pièce jointe non transmise" not in answer["message"]


ONE = '[media attached: /w/input-a.png (image/png) | media://inbound/a.png "a.png"]\nQuestion'
TWO = ("[media attached: 2 files]\n[media attached 1/2: /w/a (x)]\n"
       "[media attached 2/2: /w/b (x)]\nQuestion")


def test_the_model_gets_every_announced_image_or_nothing(runtime: Path) -> None:
    png, jpeg = ("image/png", picture()), ("image/jpeg", picture("JPEG"))
    assert admitted(runtime, "Question")
    assert admitted(runtime, "Une ligne\n[media attached: x]")  # quoted by a worker's prompt
    assert admitted(runtime, ONE, png) and admitted(runtime, TWO, png, jpeg)
    assert admitted(runtime, ONE, ("image/webp", picture("WEBP")))
    assert not admitted(runtime, ONE)  # a document, or a model without vision
    assert not admitted(runtime, TWO, png)
    assert not admitted(runtime, ONE, png, png)
    assert not admitted(runtime, "Question", png)  # an entry that announces nothing
    assert not admitted(runtime, ONE, ("image/png", b"MZ"))
    assert not admitted(runtime, ONE, ("image/gif", picture("GIF")))
    five = "\n".join(f"[media attached {i}/5: x]" for i in range(1, 6))
    assert not admitted(runtime, five, *[png] * 5)


# --------------------------------------------------- the command, end to end

def typed(runtime: Path, steps: list[dict[str, Any]], events: list[Any] | None = None) -> list[Any]:
    return drive(runtime, steps, {KEY: {"sessionId": "session-0001",
                                        "events": [HEAD, *(events or [])]}})


COMMAND = {"kind": "command", "name": "joindre", "ctx": {**WRITE, "args": ""}}


def stored_file(runtime: Path, name: str, data: bytes) -> dict[str, str]:
    path = runtime / "state/openclaw/media/inbound" / upload(runtime, name, data)
    return {"path": str(path), "contentType": "text/plain"}


def test_the_command_takes_the_files_of_its_own_message_once(runtime: Path) -> None:
    bind(runtime, "alpha")
    mine = stored_file(runtime, "note.md", b"note")
    elsewhere = stored_file(runtime, "autre.md", b"autre")
    answers = typed(runtime, [
        *received("/joindre", elsewhere, ident="m0", key="agent:chef-operations:s2"),
        *received("/joindre", mine), COMMAND, COMMAND])
    assert "note.md" in answers[4]["text"] and "autre.md" not in answers[4]["text"]
    assert "aucun fichier joint" in answers[5]["text"]
    assert "autre.md" not in intake(runtime)


def test_two_joins_at_once_receive_nothing(runtime: Path) -> None:
    bind(runtime, "alpha")
    before = tree(runtime / "projects")
    files = [stored_file(runtime, f"{n}.md", n.encode()) for n in "ab"]
    answers = typed(runtime, [*received("/joindre", files[0]),
                              *received("/joindre", files[1], ident="m2"), COMMAND, COMMAND])
    assert "deux envois simultanés" in answers[4]["text"]
    assert "aucun fichier joint" in answers[5]["text"]
    assert tree(runtime / "projects") == before


def test_joining_needs_a_person_who_may_write(runtime: Path) -> None:
    bind(runtime, "alpha")
    before = tree(runtime / "projects")
    readers = [{**COMMAND, "ctx": {**WRITE, "args": "", "gatewayClientScopes": scopes}}
               for scopes in (["operator.read"], [], None)]
    answers = typed(runtime, [*received("/joindre", stored_file(runtime, "n.md", b"n")), *readers])
    assert all(a["text"].startswith("Commande réservée") for a in answers[2:])
    assert tree(runtime / "projects") == before
    assert CANARY["alpha"] not in json.dumps(answers)


def test_a_question_refused_for_its_files_has_no_answer(runtime: Path) -> None:
    """Its refusal carries the Gateway's own reply key, as a command's answer does."""
    bind(runtime, "alpha")
    model = said("assistant", "Avant")
    model["message"] |= {"provider": "ollama", "model": "m", "stopReason": "stop"}
    asked, reply = said("user", "Et ce fichier ?"), said("assistant", "**Fichiers non lus.**")
    asked["message"]["idempotencyKey"] = "k1:user"
    reply["message"] |= {"provider": "openclaw", "model": "gateway-injected",
                         "idempotencyKey": "k1"}
    keep = {"kind": "command", "name": "garder", "ctx": {**WRITE, "args": ""}}
    answer, = typed(runtime, [keep], [said("user", "Q"), model, asked, reply])
    assert answer["text"].startswith("Refusé : ")
    answer, = typed(runtime, [keep], [said("user", "Q"), model])
    assert "gardée" in answer["text"]
