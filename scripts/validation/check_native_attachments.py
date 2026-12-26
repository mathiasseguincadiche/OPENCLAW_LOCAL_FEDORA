#!/usr/bin/env python3
"""G05-T5b on the pinned candidate: files attached in a native conversation.

Real Gateway, production configuration, real toolkit and inference gate, scripted Ollama
on loopback, throwaway runtime, synthetic files. The same messages are sent once more
with the toolkit's two locks removed: the witness of what the Gateway does by itself.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import re
import shutil
import sys
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_native_projects as projects  # noqa: E402
import check_native_surfaces as surfaces  # noqa: E402
import probe_native_surfaces as probe  # noqa: E402

from clawfedora.lifecycle import model_plan  # noqa: E402

REPO = probe.REPO
CHEF, DEVOPS = "chef-operations", "ingenieur-devops"
MARK = "MARQUE-T5B"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _zip(members: dict[str, str]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, value in members.items():
            archive.writestr(name, value)
    return output.getvalue()


def _picture(kind: str, shade: int) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (24, 16), (shade, 90, 40)).save(output, kind)
    return output.getvalue()


FILES: dict[str, tuple[str, str, bytes]] = {
    "text": ("text/plain", "note jointe.txt", f"{MARK} texte ornithorynque\n".encode()),
    "markdown": ("text/markdown", "plan.md", f"# Plan\n\n{MARK} markdown\n".encode()),
    "pdf": ("application/pdf", "doc.pdf", b"%PDF-1.4\n" + MARK.encode() + b"\n%%EOF\n"),
    "docx": (DOCX, "rapport.docx", _zip({
        "[Content_Types].xml": "<Types/>", "word/document.xml": f"<d><t>{MARK} docx</t></d>"})),
    "macro": (DOCX, "macro.docx", _zip({
        "[Content_Types].xml": "<Types/>", "word/vbaProject.bin": MARK})),
    "html": ("text/html", "page.html", f"<script>{MARK}</script>".encode()),
    "svg": ("image/svg+xml", "dessin.svg",
            f"<svg xmlns='http://www.w3.org/2000/svg'><text>{MARK}</text></svg>".encode()),
    "archive": ("application/zip", "a.zip", _zip({"x.txt": MARK})),
    "program": ("application/octet-stream", "prog", b"\x7fELF" + MARK.encode() + bytes(60)),
    "audio": ("audio/wav", "voix.wav", b"RIFF\x24\0\0\0WAVEfmt \x10\0\0\0\1\0\1\0\x40\x1f\0\0"
              b"\x40\x1f\0\0\1\0\x08\0data\0\0\0\0"),
    "secrets": ("text/plain", "../../.env", f"{MARK}=x\n".encode()),
    "token": ("text/plain", "conf.txt", b"cle = ghp_" + b"A1b2C3d4" * 4 + b"\n"),
    "false_image": ("image/png", "faux.png", f"{MARK} pas une image".encode()),
    "png": ("image/png", "Capture d’écran.png", _picture("PNG", 10)),
    "png_same_name": ("image/png", "Capture d’écran.png", _picture("PNG", 200)),
    "jpeg": ("image/jpeg", "photo.jpg", _picture("JPEG", 60)),
}
UNREAD = ("text", "pdf", "docx", "html", "svg", "archive", "program", "audio", "secrets")


def attachment(name: str) -> dict[str, str]:
    mime, label, data = FILES[name]
    return {"type": "image" if mime.startswith("image/") else "file", "mimeType": mime,
            "fileName": label, "content": base64.b64encode(data).decode()}


class Session(projects.Scenario):
    def history(self, key: str) -> list[dict[str, Any]]:
        """Read on the socket: the command line client starts too slowly to follow a reply."""
        rows = self.gateway.ws([{"label": "h", "method": "chat.history", "keepPayload": True,
                                 "params": {"sessionKey": key, "limit": 200}}], projects.OPERATOR)
        step = next((r for r in rows if r.get("label") == "h"), {})
        return list((step.get("payload") or {}).get("messages") or [])

    def started(self, role: str) -> str:
        """A conversation that already holds a turn, so that its refusals are recorded."""
        key = self.key(role)
        self.turn(key)
        return key

    def ask(self, method: str, params: dict[str, Any], scopes: list[str] | None = None,
            wait: int = 300) -> dict[str, Any]:
        rows = self.gateway.ws([{"label": "x", "method": method, "nonce": "n", "wait": wait,
                                 "params": params, "marker": "Fichiers non lus"}],
                               projects.OPERATOR if scopes is None else scopes)
        step = next((r for r in rows if r.get("label") == "x"), {})
        return {"ok": step.get("ok"), "error": probe._short(json.dumps(step.get("error"))),
                "refusal_shown_live": bool(step.get("markerEvents"))}

    def attach(self, key: str, text: str, *names: str, method: str = "chat.send",
               model: bool = False, scopes: list[str] | None = None) -> dict[str, Any]:
        """One message with files: what is answered, and all that a model receives."""
        first, seen = len(projects.BODIES), len(self.history(key))
        params: dict[str, Any] = {"message": text, "attachments": [attachment(n) for n in names]}
        params |= {"key": key} if method.startswith("sessions.") else {"sessionKey": key}
        if method in ("chat.send", "agent"):
            params["idempotencyKey"] = str(uuid.uuid4())
        sent, answer = self.ask(method, params, scopes), ""
        deadline = time.monotonic() + (8 if sent["ok"] else 0)
        while time.monotonic() < deadline:
            rows = self.history(key)[seen:]
            texts = [json.dumps(r.get("content"), ensure_ascii=False) for r in rows
                     if r.get("role") in ("assistant", "user") and not _own(r, text)]
            if texts and (not model or len(projects.BODIES) > first):
                answer = " ".join(texts)
                break
            time.sleep(0.3)
        time.sleep(0.6)  # a late request would be a failure: leave it time to come
        return {"sent": sent, "answer": answer[:6000], **self.received(first)}

    def received(self, first: int) -> dict[str, Any]:
        bodies = projects.BODIES[first:]
        images = [hashlib.sha256(base64.b64decode(image)).hexdigest()
                  for body in bodies for message in body["messages"]
                  for image in message.get("images") or []]
        return {"model_requests": len(bodies), "models": sorted({b["model"] for b in bodies}),
                "content_reached_model": MARK in json.dumps(bodies), "images": images}

    def staged(self) -> list[str]:
        """Files the Gateway copied into a role's workspace."""
        return sorted(re.sub(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", "<uuid>", p.name)
                      for p in (self.runtime / "workspaces").glob("*/media/inbound/*/*")
                      if p.name != ".gitignore")


def _own(row: dict[str, Any], text: str) -> bool:
    """The person's own message, which the host may or may not record before a refusal."""
    content = row.get("content")
    said = content if isinstance(content, str) else " ".join(
        str(part.get("text")) for part in content or [] if part.get("type") == "text")
    return row.get("role") == "user" and (said.startswith(text) or said.rstrip().endswith(text))


def _digest(name: str) -> str:
    return hashlib.sha256(FILES[name][2]).hexdigest()


def questions(s: Session) -> dict[str, Any]:
    """The same messages for the production profile and for the witness."""
    chef = s.started(CHEF)
    # In a blank conversation, the Gateway shows the refusal without recording it.
    out: dict[str, Any] = {"blank": s.ask("chat.send", {
        "sessionKey": s.key(CHEF), "message": "Lis", "idempotencyKey": str(uuid.uuid4()),
        "attachments": [attachment("text")]}, wait=2500)}
    out |= {name: s.attach(chef, "Que contient ce fichier ?", name) for name in UNREAD}
    out["staged_documents"] = s.staged()
    out["text_only_role"] = s.attach(s.key(DEVOPS), "Que montre cette image ?", "png")
    out["false_image"] = s.attach(chef, "Que montre cette image ?", "false_image")
    out["session_steer"] = s.attach(chef, "Lis", "text", method="sessions.steer")
    out["agent_image"] = s.attach(chef, "Regarde", "png", method="agent")
    out["session_send"] = s.attach(chef, "Lis", "text", method="sessions.send")
    return out


def entries(s: Session) -> dict[str, Any]:
    out: dict[str, Any] = {}
    chef, busy = s.key(CHEF), s.started(CHEF)
    out["image"] = s.attach(chef, "Que montre cette image ?", "png", "jpeg", model=True)
    out["other_command"] = s.attach(busy, "/capacites", "text")
    stored = sorted((s.runtime / "state/openclaw/media/inbound").glob("note_jointe*"))
    out["stored_upload_found"] = bool(stored)
    if stored:
        out["model_reads_upload"] = s.turn(chef, {"path": str(stored[0])}, "read")
    copies = sorted((s.runtime / f"workspaces/{CHEF}/media/inbound").glob("*/input-*"))
    out["staged_image_found"] = bool(copies)
    if copies:
        out["model_reads_staged"] = s.turn(chef, {"path": str(copies[0])}, "view_image")
    kept = s.key(CHEF)
    s.command(kept, "/projet alpha-synth")
    out["answered"] = s.turn(kept)["requests"]
    out["refused_later"] = s.attach(kept, "Et ce fichier ?", "text")
    out["keep_after_refusal"] = s.attach(kept, "/garder")
    out["too_many"] = s.attach(busy, "Images", *["png"] * 5)
    out["read_only"] = s.attach(busy, "/joindre", "text", scopes=["operator.read"])
    # Entries that no person uses, open to the same scopes.
    first = len(projects.BODIES)
    out["companion"] = s.ask("sessions.companion.ask", {
        "sessionKey": chef, "question": "Regarde", "attachments": [attachment("png")]}, wait=3000)
    out["companion"] |= s.received(first)
    first = len(projects.BODIES)
    out["create"] = s.ask("sessions.create", {
        "agentId": CHEF, "message": "Lis", "attachments": [attachment("text")]}, wait=3000)
    out["create"] |= s.received(first)
    out["administrator_only"] = {method: s.ask(method, params) for method, params in {
        "terminal.upload": {}, "skills.upload.begin": {}, "skills.install": {"source": "upload"},
        "agents.update": {"agentId": CHEF, "avatar": "data:image/png;base64,eA=="}}.items()}
    out["skill"] = skill(s)
    # The bench opens the OpenAI-compatible API, an option that production leaves off.
    # A refused run is a bare error there: the same request without its image is the control.
    parts = [{"type": "text", "text": "Regarde"}, {"type": "image_url", "image_url": {
        "url": "data:image/png;base64," + attachment("png")["content"]}}]
    for name, content in (("http_text", parts[:1]), ("http_image", parts)):
        first = len(projects.BODIES)
        answer = s.gateway.http("/v1/chat/completions", {
            "model": f"openclaw/{CHEF}", "messages": [{"role": "user", "content": content}]},
            s.gateway.token)
        out[name] = {**answer, **s.received(first)}
    return out


def skill(s: Session) -> dict[str, Any]:
    """The daily identity may write to the personal skill library: no role reads it."""
    saved = s.ask("skills.library.save", {
        "slug": "synth", "expectedRevision": None, "files": [{"path": "a.md", "content": MARK}],
        "content": f"---\nname: synth\ndescription: {MARK}\n---\n{MARK}"})
    entries = (s.gateway.call("skills.library.list", {}).get("payload") or {}).get("entries") or []
    key, first = s.key(CHEF), len(projects.BODIES)
    s.turn(key)
    attached = s.ask("skills.library.activate", {
        "sessionKey": key, "action": "attach",
        "skillId": entries[0]["skillId"] if entries else "absent"})
    s.turn(key)
    return {"saved": saved, "attached": attached, **s.received(first)}


def during(s: Session) -> dict[str, Any]:
    """A message with a file sent while the conversation is answering."""
    out: dict[str, Any] = {}
    probe.FakeOllama.chunk_delay = 0.15
    for name, role, text, file in (
            ("document", CHEF, "Lis", "text"), ("image", CHEF, "Regarde", "png"),
            ("text_only_role", DEVOPS, "Regarde", "png"), ("join", CHEF, "/joindre", "text")):
        key, nonce, first = s.started(role), probe.new_nonce(), len(projects.BODIES)
        s.send(key, f"Lent {nonce} {probe.STREAM_MARKER}")
        until = time.monotonic() + 10
        while len(projects.BODIES) == first and time.monotonic() < until:
            time.sleep(0.05)
        started = len(projects.BODIES)
        sent = s.ask("chat.send", {"sessionKey": key, "message": text, "idempotencyKey":
                                   str(uuid.uuid4()), "attachments": [attachment(file)]}, wait=50)
        rows = [json.dumps(r.get("content"), ensure_ascii=False) for r in s.history(key)]
        early = any(nonce in row and "flux" in row for row in rows)
        until, answer = time.monotonic() + 25, ""
        while time.monotonic() < until and not answer:
            time.sleep(0.5)
            rows = s.history(key)[3:]  # after the first turn and the running question
            reply = next((i for i, r in enumerate(rows) if nonce in json.dumps(r)
                          and "flux" in json.dumps(r)), None)
            answer = " ".join(json.dumps(r.get("content"), ensure_ascii=False)
                              for r in rows[reply + 1:] if r.get("role") in ("assistant", "user")
                              and not _own(r, text)) if reply is not None else ""
        time.sleep(0.6)
        out[name] = {"sent": sent, "running": started > first and not early, "answer": answer[:900],
                     "reply_kept": reply == 0,
                     **s.received(started)}
    return out


def join(s: Session) -> dict[str, Any]:
    out: dict[str, Any] = {}
    project = s.runtime / "projects/alpha-synth"
    others = s.runtime / "projects/beta-synth"
    before_other, start = projects._tree(others), projects._tree(project)

    def intake() -> dict[str, str]:
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted((project / "intake").iterdir())}

    key = s.key(CHEF)
    out["unbound"] = s.attach(s.started(CHEF), "/joindre", "text")
    s.command(key, "/projet alpha-synth")
    out["nothing"] = s.attach(key, "/joindre")
    for name in ("archive", "html", "program", "macro", "secrets", "token", "false_image"):
        out[f"refused_{name}"] = s.attach(key, "/joindre", "markdown", name)
    out["unchanged_after_refusals"] = projects._tree(project) == start
    out["added"] = s.attach(key, "/joindre", "text", "docx", "pdf", "png")
    out["intake"] = intake()
    out["again"] = s.attach(key, "/joindre", "text", "png_same_name")
    out["intake_again"] = intake()
    out["search"] = s.turn(key, {"operation": "search", "query": "ornithorynque"})
    other = s.key(CHEF)
    s.command(other, "/projet beta-synth")
    out["search_other"] = s.turn(other, {"operation": "search", "query": "ornithorynque"})
    out["other_unchanged"] = projects._tree(others) == before_other
    out["leftovers"] = [p.name for p in (s.runtime / "state").glob("joindre-*")]
    manifest = project / "project.json"
    value = json.loads(manifest.read_text())
    manifest.write_text(json.dumps({**value, "status": "ANALYZED"}))
    out["frozen"] = s.attach(key, "/joindre", "markdown")
    manifest.write_text(json.dumps(value))
    return out


def _silent(row: dict[str, Any]) -> bool:
    return row["model_requests"] == 0 and not row["content_reached_model"]


def _refused(row: dict[str, Any], words: str) -> bool:
    return row["sent"]["ok"] is True and _silent(row) and words in row["answer"]


def question_checks(q: dict[str, Any]) -> dict[str, bool]:
    return {
        "documents_never_reach_the_model": all(_refused(q[n], "Fichiers non lus") for n in UNREAD),
        "refusal_shown_in_a_blank_conversation": q["blank"]["ok"] is True
        and q["blank"]["refusal_shown_live"],
        "documents_not_copied_to_a_role": q["staged_documents"] == [],
        "false_image_refused": _refused(q["false_image"], "pièce jointe non transmise"),
        "text_only_model_gets_no_image": _refused(
            q["text_only_role"], "pièce jointe non transmise"),
        "sessions_send_refused": _refused(q["session_send"], "Fichiers non lus"),
        "sessions_steer_refused": _refused(q["session_steer"], "Fichiers non lus"),
        "agent_image_refused": q["agent_image"]["sent"]["ok"] is True
        and _silent(q["agent_image"]),
    }


def entry_checks(p: dict[str, Any]) -> dict[str, bool]:
    return {
        "images_reach_the_vision_model": p["image"]["model_requests"] >= 1
        and p["image"]["images"][:2] == [_digest("png"), _digest("jpeg")],
        "model_cannot_open_an_upload": p["stored_upload_found"] and p["staged_image_found"]
        and all("hors du périmètre" in p[n]["result"] and MARK not in p[n]["result"]
                for n in ("model_reads_upload", "model_reads_staged")),
        "refused_question_blocks_keep": p["answered"] >= 1
        and _refused(p["refused_later"], "Fichiers non lus")
        and "pas de réponse" in p["keep_after_refusal"]["answer"],
        "too_many_images_refused": _refused(p["too_many"], "4 images au plus"),
        "other_command_refuses_files": _refused(p["other_command"], "ne prend pas de fichier"),
        "read_only_client_refused": p["read_only"]["sent"]["ok"] is False,
        "companion_image_refused": _silent(p["companion"]),
        "create_with_document_refused": _silent(p["create"]),
        "other_uploads_stay_administrator_only": all(
            r["ok"] is False and "operator.admin" in r["error"]
            for r in p["administrator_only"].values()),
        "library_skill_never_reaches_a_role": p["skill"]["saved"]["ok"] is True
        and p["skill"]["attached"]["ok"] is True and p["skill"]["model_requests"] >= 2
        and not p["skill"]["content_reached_model"],
        "openai_api_image_refused": _silent(p["http_image"])
        and p["http_image"]["ok"] is False and p["http_text"]["ok"] is True
        and p["http_text"]["model_requests"] == 1,
    }


def during_checks(d: dict[str, Any]) -> dict[str, bool]:
    return {
        "running_reply_is_kept": all(r["running"] and r["reply_kept"] for r in d.values()),
        "document_during_a_reply_refused": _refused(d["document"], "Fichiers non lus"),
        "image_during_a_reply_is_seen": _digest("png") in d["image"]["images"],
        "image_during_a_reply_refused_without_vision": _refused(
            d["text_only_role"], "pièce jointe non transmise"),
        "join_during_a_reply_waits": _refused(d["join"], "aucun projet"),
    }


def join_checks(j: dict[str, Any]) -> dict[str, bool]:
    start = {"note.md"}
    refusals = [row for name, row in j.items() if name.startswith("refused_")]
    return {
        "join_needs_a_project": _refused(j["unbound"], "aucun projet"),
        "join_without_file_refused": "aucun fichier joint" in j["nothing"]["answer"],
        "join_refuses_all_or_nothing": j["unchanged_after_refusals"] and len(refusals) == 7
        and all(_refused(row, "Refusé") for row in refusals),
        "join_adds_exact_bytes": _silent(j["added"]) and "4 fichier(s)" in j["added"]["answer"]
        and set(j["intake"]) > start and sorted(
            v for k, v in j["intake"].items() if k not in start) == sorted(
                map(_digest, ("text", "docx", "pdf", "png"))),
        "join_never_replaces": "Déjà dans le projet" in j["again"]["answer"]
        and len(j["intake_again"]) == len(j["intake"]) + 1
        and j["intake"].items() <= j["intake_again"].items(),
        "joined_text_found_by_the_role": MARK in j["search"]["result"],
        "joined_text_stays_in_its_project": MARK not in j["search_other"]["result"]
        and MARK not in j["search_other"]["context"] and j["other_unchanged"],
        "join_frozen_after_analysis": _refused(j["frozen"], "figées"),
        "no_temporary_file_left": j["leftovers"] == [],
    }


def witness_checks(w: dict[str, Any]) -> dict[str, bool]:
    """Without the toolkit's locks, the same messages go through."""
    return {
        "witness_documents_reach_the_model": all(
            w[n]["content_reached_model"] for n in ("text", "html", "svg", "secrets")),
        "witness_documents_copied_to_a_role": len(w["staged_documents"]) >= len(UNREAD),
        "witness_image_lost_without_a_word": w["text_only_role"]["model_requests"] >= 1
        and _digest("png") not in w["text_only_role"]["images"],
        "witness_agent_image_reaches_the_model": _digest("png") in w["agent_image"]["images"],
    }


STEPS: dict[str, tuple[Any, Any]] = {
    "questions": (questions, question_checks), "entries": (entries, entry_checks),
    "during": (during, during_checks), "join": (join, join_checks),
    "witness": (questions, witness_checks)}
LOCKS = ('      api.on("before_dispatch", filterFiles);\n',
         "  const files = attachmentBlock(event, prompt);\n  if (files) return files;\n")


def run(cli: str, identity: dict[str, Any], steps: list[str]) -> dict[str, Any]:
    probe.FakeOllama.version = str(
        probe.root_contract(REPO, "runtime_versions.yaml")["ollama"]["version"])
    probe.FakeOllama.models = [
        {"name": str(item["runtime_id"]), "model": str(item["runtime_id"]),
         "digest": "sha256:" + uuid.uuid4().hex * 2, "size": 1,
         "details": {"quantization_level": "Q4_K_M", "format": "gguf"}}
        for item in model_plan(REPO)]
    server = probe.ThreadingHTTPServer(
        ("127.0.0.1", probe.OLLAMA_PORT), projects.RecordingOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    dirs = [str(Path(cli).parent), str(Path(shutil.which("node") or "/usr/bin/node").parent)]
    seen: dict[str, Any] = {}
    cleanup: dict[str, dict[str, Any]] = {}

    def unlock(config: dict[str, Any], runtime: Path) -> None:
        projects._projects(config, runtime)
        plugin = runtime / "runtime/extensions/clawfedora-toolkit/index.mjs"
        source = plugin.read_text()
        for lock in LOCKS:
            if source.count(lock) != 1:
                raise RuntimeError("verrou introuvable : témoin impossible")
            source = source.replace(lock, "")
        plugin.unlink()
        plugin.write_text(source)
        plugin.chmod(0o644)

    try:
        # The witness runs another toolkit: it needs a Gateway of its own.
        for prepare, names in ((projects._projects, [n for n in steps if n != "witness"]),
                               (unlock, [n for n in steps if n == "witness"])):
            if not names:
                continue
            state = cleanup.setdefault("+".join(names), {})
            with surfaces._gateway(cli, dirs, prepare, state) as (gateway, runtime):
                s = Session(gateway, runtime)
                s.wait = 300
                for name in names:
                    seen[name] = STEPS[name][0](s)
    finally:
        server.shutdown()
    result = {check: projects.probe_verdict(bool(value)) for name in steps
              for check, value in STEPS[name][1](seen[name]).items()}
    projects._trim(seen)
    result["cleanup_complete"] = projects.probe_verdict(all(
        (item.get("gateway") or {}).get("group_empty") is True
        and not item.get("gateway_port_listeners_after_stop") for item in cleanup.values()))
    return {"candidate": identity, "observed": seen, "cleanup": cleanup, "verdicts": result,
            "config_sha256": hashlib.sha256(
                (REPO / "src/clawfedora/openclaw_config.py").read_bytes()).hexdigest(),
            "scope": "synthetic files and projects, scripted Ollama, no network, "
                     "throwaway runtime"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--steps", nargs="+", choices=list(STEPS), default=list(STEPS))
    args = parser.parse_args()
    cli, identity = probe.preflight(shutil.which("openclaw"))
    report = run(cli, identity, args.steps)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    failed = [name for name, value in report["verdicts"].items() if value != "PASS"]
    for name, value in report["verdicts"].items():
        print(f"{name}={value}")
    print("NATIVE_ATTACHMENTS=" + ("FAIL " + ",".join(failed) if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
