from __future__ import annotations

import io
import json
import threading
from http.client import HTTPConnection
from pathlib import Path
from typing import Any

import pytest
from docx import Document
from pypdf import PdfReader
from test_daily_worker import planned as planned
from test_guided_learning import reviewer

from clawfedora.agent_tools import invoke
from clawfedora.agents import deploy_workspaces
from clawfedora.chat_artifacts import native_bytes
from clawfedora.chat_gateway import make_server
from clawfedora.document_exports import EXPORT_PREFIX, export, output_bytes
from clawfedora.file_artifacts import produce, read_artifact
from clawfedora.learning import checkpoints, initialize, submit
from clawfedora.odt_documents import extract_text
from clawfedora.project_common import read_json, write_json
from clawfedora.project_worker import _collect, _resolve_tool_files, run_project_tasks

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (
    "# Déploiement OPS\n\nVérifier la stratégie et le retour arrière.\n\n"
    "| Outil | Rôle |\n|---|---|\n| Git | Versionner |\n\n```bash\nprintf 'test'\n```\n"
)


def test_actual_document_formats_share_content_and_are_reproducible() -> None:
    for kind in ("pdf", "docx", "odt", "txt"):
        raw = export(SOURCE, kind)
        assert export(SOURCE, kind) == raw
        if kind == "pdf":
            document = PdfReader(io.BytesIO(raw))
            assert len(document.pages) == 1
            assert "Déploiement OPS" in document.pages[0].extract_text()
            assert "Versionner" in document.pages[0].extract_text()
        elif kind == "docx":
            docx = Document(io.BytesIO(raw))
            assert docx.paragraphs[0].style.name == "Heading 1"
            assert docx.tables[0].cell(1, 1).text == "Versionner"
        elif kind == "odt":
            assert "Déploiement OPS" in extract_text(raw)
            assert "Versionner" in extract_text(raw)
        else:
            assert "# Déploiement" not in raw.decode()
            assert "Git | Versionner" in raw.decode()


def test_untrusted_markdown_is_literal_without_external_reads(monkeypatch: Any) -> None:
    import socket

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("network fetch forbidden")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    source = '# Guide\n\n![secret](file:///etc/passwd)\n\n<img src="http://127.0.0.1/secret">\n'
    for kind in ("pdf", "docx", "odt", "txt"):
        assert export(source, kind)
    with pytest.raises(ValueError):
        export("a" * 60001, "pdf")


def test_artifact_references_bind_role_task_source_and_real_bytes(tmp_path: Path) -> None:
    deploy_workspaces(ROOT, tmp_path)
    role = "redacteur-pedagogique"
    workspace = tmp_path / "workspaces" / role
    result = invoke(
        tmp_path,
        role,
        workspace,
        "clawfedora_artifact",
        {
            "format": "markdown",
            "filename": "fiche-ops.md",
            "content": SOURCE,
            "exports": ["pdf", "docx", "odt", "txt"],
        },
    )
    response = {
        "files": {f"deliverables/guide/guide.{ext}": ref for ext, ref in result["references"].items()}
    }
    _resolve_tool_files(workspace, set(), {"role": role}, response)
    project = tmp_path / "project"
    project.mkdir()
    task = {"id": "guide", "role": role, "expected_outputs": list(response["files"])}
    _collect(ROOT, project, task, response)
    assert PdfReader(project / "deliverables/guide/guide.pdf").pages[0].extract_text()
    assert Document(project / "deliverables/guide/guide.docx").tables
    assert "Versionner" in extract_text((project / "deliverables/guide/guide.odt").read_bytes())
    assert (project / "deliverables/guide/guide.md").read_text() == SOURCE
    reference = result["references"]["pdf"]
    for before, role_name, files in [
        ({workspace / result["receipt"]}, role, {"deliverables/guide/guide.pdf": reference}),
        (set(), "chef-operations", {"deliverables/guide/guide.pdf": reference}),
        (set(), role, {"deliverables/guide/guide.pdf": reference}),
    ]:
        with pytest.raises(ValueError):
            _resolve_tool_files(workspace, before, {"role": role_name}, {"files": files})
    identifier = reference.split(":")[1]
    for role_name, requested_id, extension in (
        (role, "../" + identifier, "pdf"),
        ("../redacteur-pedagogique", identifier, "pdf"),
        (role, identifier, "../../etc/passwd"),
    ):
        with pytest.raises(ValueError):
            read_artifact(workspace, role_name, requested_id, extension)
    path, _ = read_artifact(workspace, role, identifier, "pdf")
    path.chmod(0o640)
    path.write_bytes(b"fake")
    with pytest.raises(ValueError, match="modifié"):
        read_artifact(workspace, role, identifier, "pdf")


def test_code_templates_remain_literal_and_invalid_formats_are_refused(tmp_path: Path) -> None:
    deploy_workspaces(ROOT, tmp_path)
    devops = tmp_path / "workspaces/ingenieur-devops"
    for kind, content in [
        ("json", '{"example":true}\n'),
        ("template", "server={{ hostname }}\n"),
        ("hcl", 'resource "null_resource" "demo" {}\n'),
        ("dockerfile", "FROM scratch\n"),
        ("yaml", "---\na: 1\n---\nb: 2\n"),
        ("shell", "#!/bin/bash\ntouch NEVER_EXECUTED\n"),
    ]:
        before = set((devops / ".clawfedora-tool-evidence").glob("*.json"))
        result = produce(devops, "ingenieur-devops", {"format": kind, "content": content})
        ext, reference = next(iter(result["references"].items()))
        path, _ = read_artifact(devops, "ingenieur-devops", reference.split(":")[1], ext)
        assert path.read_text() == content
        from clawfedora.project_worker import _collect_tool_receipts
        destination = tmp_path / "project"
        destination.mkdir(exist_ok=True)
        _collect_tool_receipts(
            devops, before, destination, "configuration",
            scope="projects/example/configuration/session",
        )
    assert not (devops / "NEVER_EXECUTED").exists()
    for data in (
        {"format": "json", "content": "invalid"},
        {
            "format": "xml",
            "content": '<!DOCTYPE a [<!ENTITY s SYSTEM "file:///etc/passwd">]><a>&s;</a>',
        },
        {"format": "yaml", "content": "a: 1", "exports": ["pdf"]},
    ):
        with pytest.raises(ValueError):
            produce(devops, "ingenieur-devops", data)
    with pytest.raises(ValueError, match="interdit"):
        produce(
            tmp_path / "workspaces/auditeur-qualite",
            "auditeur-qualite",
            {"format": "shell", "content": "true"},
        )
    with pytest.raises(ValueError):
        output_bytes("x.pdf", {"x.pdf": "fake PDF"})
    with pytest.raises(ValueError):
        output_bytes("x.pdf", {"x.pdf": EXPORT_PREFIX + "/etc/passwd"})


def test_guided_feedback_publishes_exact_reviewed_binary_exports(
    planned: tuple[Path, Path],
) -> None:
    runtime, project = planned
    task_path = project / "context/tasks/design-choice.json"
    packet = read_json(task_path)
    packet["task"]["expected_outputs"] = [
        f"deliverables/design-choice/report.{ext}" for ext in ("md", "pdf", "docx", "odt")
    ]
    write_json(task_path, packet)
    initialize(project, "guided")

    def starter(
        role: str, prompt: str, _session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        task = json.loads(prompt.split("\n", 1)[1])
        result = invoke(
            runtime,
            role,
            runtime / "workspaces" / role,
            "clawfedora_artifact",
            {"format": "markdown", "content": SOURCE, "exports": ["pdf", "docx", "odt"]},
        )
        return {
            "files": {p: result["references"][Path(p).suffix[1:]] for p in task["expected_outputs"]},
            "summary": "Compléter les preuves.",
        }

    run_project_tasks(ROOT, runtime, project, runner=starter)
    item = checkpoints(project)[0]
    assert not (project / "deliverables/design-choice/report.pdf").exists()
    files = dict(item["files"])
    files["deliverables/design-choice/report.md"] += "\nLimite : aucun déploiement exécuté.\n"
    submit(
        ROOT,
        runtime,
        project,
        item["task_id"],
        {"files": files, "explanation": "J’ai précisé la limite", "human_approved": True},
    )
    run_project_tasks(ROOT, runtime, project, runner=reviewer)
    assert checkpoints(project)[0]["status"] == "REVIEWED"
    pdf = project / "deliverables/design-choice/report.pdf"
    assert "aucun déploiement exécuté" in PdfReader(pdf).pages[0].extract_text()
    assert pdf.read_bytes() == output_bytes("deliverables/design-choice/report.pdf", files)


def test_chat_hands_verified_files_to_the_atelier_without_links(tmp_path: Path) -> None:
    deploy_workspaces(ROOT, tmp_path)
    token = "a" * 64

    def runner(
        role: str, _prompt: str, _session: str, *, schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        invoke(
            tmp_path,
            role,
            tmp_path / "workspaces" / role,
            "clawfedora_artifact",
            {
                "format": "markdown",
                "filename": "fiche-ops.md",
                "content": SOURCE,
                "exports": ["pdf", "docx", "odt", "txt"],
            },
        )
        return {"text": "Voici le guide.", "finish_reason": "stop"}

    captured: list[dict[str, Any]] = []
    with make_server(ROOT, tmp_path, token, 0, runner=runner) as server:
        server.artifact_sink = captured.extend
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        conn = HTTPConnection("127.0.0.1", server.server_port)
        conn.request(
            "POST",
            "/v1/chat/completions",
            json.dumps(
                {
                    "model": "openclaw/redacteur-pedagogique",
                    "messages": [{"role": "user", "content": "Un guide PDF"}],
                }
            ),
            {"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        )
        response = conn.getresponse()
        assert response.status == 200
        text = json.loads(response.read())["choices"][0]["message"]["content"]
        assert token not in text and "http://" not in text
        assert len(captured) == 5
        pdf = next(item for item in captured if item["format"] == "pdf")
        raw, name = native_bytes(tmp_path, "redacteur-pedagogique", pdf)
        assert raw.startswith(b"%PDF-") and name == "fiche-ops.pdf"
        odt = next(item for item in captured if item["format"] == "odt")
        raw, _ = native_bytes(tmp_path, "redacteur-pedagogique", odt)
        assert "Déploiement OPS" in extract_text(raw)
        with pytest.raises(ValueError):
            native_bytes(tmp_path, "redacteur-pedagogique", {**pdf, "sha256": "0" * 64})
        conn.close()
        server.shutdown()
        thread.join(timeout=5)


def test_professional_exports_preserve_heading_levels_and_quotes() -> None:
    source = (
        "# Architecture de déploiement\n\n"
        "## Prérequis\n\n"
        "> Garder les secrets hors du dépôt.\n\n"
        "### Validation\n\n"
        "```bash\nterraform validate\n```\n"
    )
    docx = Document(io.BytesIO(export(source, "docx")))
    styles = [part.style.name for part in docx.paragraphs]
    assert "Heading 1" in styles
    assert "Heading 2" in styles
    assert "Heading 3" in styles
    assert "Quote" in styles
    assert "No Spacing" in styles
    # G03-1b (N5): the footer names this document, never a fixed workshop identity.
    footer = docx.sections[0].footer.paragraphs[0]
    assert footer.text == "Architecture de déploiement  ·  "
    assert 'w:instr="PAGE"' in footer._p.xml
    assert "Atelier IA local" not in footer.text
    pdf = PdfReader(io.BytesIO(export(source, "pdf")))
    extracted = "\n".join(page.extract_text() for page in pdf.pages)
    assert "Architecture de déploiement" in extracted
    assert "Garder les secrets" in extracted
    assert "terraform validate" in extracted
    assert export(source, "pdf") == export(source, "pdf")
    assert export(source, "docx") == export(source, "docx")


@pytest.mark.parametrize("damage", ["format", "role_format", "size", "bool_size",
                                    "record", "records", "download", "digest"])
def test_artifact_reader_refuses_inconsistent_receipt(
    tmp_path: Path, damage: str,
) -> None:
    role = "redacteur-pedagogique"
    workspace = tmp_path / "workspaces" / role
    workspace.mkdir(parents=True)
    result = produce(workspace, role, {"format": "markdown", "content": SOURCE})
    proof_path = workspace / result["receipt"]
    proof = read_json(proof_path)
    record = proof["artifacts"]["md"]
    if damage == "format":
        proof["format"] = "text"
    elif damage == "role_format":
        proof["format"] = "shell"
    elif damage == "size":
        record["size"] += 1
    elif damage == "bool_size":
        record["size"] = True
    elif damage == "record":
        proof["artifacts"]["md"] = []
    elif damage == "records":
        proof["artifacts"] = None
    elif damage == "download":
        record["download_name"] = "../guide.md"
    else:
        record["sha256"] = None
    write_json(proof_path, proof)
    with pytest.raises(ValueError):
        read_artifact(workspace, role, proof_path.stem, "md")


def test_derived_filename_limit_is_checked_before_publication(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    with pytest.raises(ValueError, match="dérivé"):
        produce(workspace, "redacteur-pedagogique", {
            "format": "markdown", "content": SOURCE,
            "filename": "a" * 97 + ".md", "exports": ["docx"],
        })
    assert not list(workspace.iterdir())


@pytest.mark.parametrize("role, kind", [("unknown", "text"), ("chef-operations", [])])
def test_artifact_rejects_unknown_role_or_malformed_format(
    tmp_path: Path, role: str, kind: Any,
) -> None:
    with pytest.raises(ValueError, match="format"):
        produce(tmp_path, role, {"format": kind, "content": "test"})
    assert not list(tmp_path.iterdir())


def test_failed_bundle_publication_removes_staged_outputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from clawfedora import file_artifacts

    def refuse(*_args: Any, **_kwargs: Any) -> None:
        raise OSError("publication refusée")

    monkeypatch.setattr(file_artifacts, "write_json", refuse)
    with pytest.raises(OSError, match="publication refusée"):
        produce(tmp_path, "redacteur-pedagogique", {
            "format": "markdown", "content": SOURCE, "exports": ["pdf", "docx"],
        })
    assert not list((tmp_path / ".clawfedora-tool-evidence").iterdir())


def test_missing_renderer_metadata_leaves_no_partial_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from clawfedora import file_artifacts

    def refuse(_name: str) -> str:
        raise OSError("métadonnées indisponibles")

    monkeypatch.setattr(file_artifacts.importlib.metadata, "version", refuse)
    with pytest.raises(OSError, match="métadonnées indisponibles"):
        produce(tmp_path, "redacteur-pedagogique", {"format": "text", "content": "test"})
    assert not list(tmp_path.iterdir())
