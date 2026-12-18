"""Managed file production: fixed formats, generated filenames, provenance and bounded exports."""

from __future__ import annotations

import ast
import hashlib
import importlib.metadata
import json
import re
import tomllib
from pathlib import Path
from typing import Any
from uuid import uuid4

import yaml
from defusedxml.ElementTree import fromstring

from clawfedora.core_config import AGENT_IDS
from clawfedora.document_exports import EXPORT_KINDS, export, export_structured
from clawfedora.document_limits import (
    GENERATION_OUTPUT_BYTES,
    GENERATION_SOURCE_BYTES,
    RenderRefused,
)
from clawfedora.editorial_identity import IDENTITY_ROLES, from_json
from clawfedora.project_common import assert_no_symlinks, now, read_json, sha256_file, write_json

DOCUMENT_FORMATS = {
    "markdown": "md", "text": "txt", "presentation": "json",
    "workbook": "json", "document": "json", "github-document": "json",
    "notion-wiki": "json",
}
STRUCTURED_FORMATS = {
    "presentation": frozenset({"pptx"}),
    "workbook": frozenset({"xlsx"}),
    "document": frozenset({"docx", "pdf", "odt"}),
    "github-document": frozenset({"md"}),
    "notion-wiki": frozenset({"notion"}),
}
TECHNICAL_FORMATS = {
    "yaml": "yaml",
    "json": "json",
    "python": "py",
    "shell": "sh",
    "hcl": "tf",
    "ini": "ini",
    "toml": "toml",
    "xml": "xml",
    "dockerfile": "dockerfile",
    "template": "j2",
}
TECHNICAL_ROLES = {"architecte-solutions", "ingenieur-devops", "ingenieur-securite"}


def formats(role: str) -> dict[str, str]:
    documents = dict(DOCUMENT_FORMATS)
    if role not in IDENTITY_ROLES:
        documents.pop("notion-wiki")
    return (documents | (TECHNICAL_FORMATS if role in TECHNICAL_ROLES else {})
            | ({"identity": "svg"} if role in IDENTITY_ROLES else {}))


def produce(
    workspace: Path, role: str, data: dict[str, Any], *,
    media_pack: str | None = None, media_scope: str | None = None,
) -> dict[str, Any]:
    kind, content, exports = data.get("format"), data.get("content"), data.get("exports", [])
    if role not in AGENT_IDS or not isinstance(kind, str) or kind not in formats(role):
        raise ValueError("format de fichier interdit pour ce rôle")
    if (
        not isinstance(content, str)
        or not 0 < len(content.encode()) <= GENERATION_SOURCE_BYTES
        or "\x00" in content
    ):
        raise ValueError("contenu UTF-8 non vide, sans NUL, limité à 12000 octets")
    if not isinstance(exports, list) or any(not isinstance(x, str) for x in exports):
        raise ValueError("liste d'exports invalide")
    if kind in STRUCTURED_FORMATS:
        if (
            not exports or len(set(exports)) != len(exports)
            or not set(exports).issubset(STRUCTURED_FORMATS[kind])
        ):
            raise ValueError("exports structurés correspondant au format requis")
    elif (
        len(exports) > len(EXPORT_KINDS)
        or any(x not in EXPORT_KINDS for x in exports)
        or len(set(exports)) != len(exports)
        or (exports and kind != "markdown")
    ):
        raise ValueError("exports pdf/docx/odt/txt uniquement depuis une source Markdown")
    # Jinja/HCL/INI/Dockerfile are preserved, not interpreted as executable configuration.
    try:
        if kind == "json":
            json.loads(content)
        elif kind == "yaml":
            list(yaml.safe_load_all(content))
        elif kind == "python":
            ast.parse(content)
        elif kind == "toml":
            tomllib.loads(content)
        elif kind == "xml":
            fromstring(content, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except Exception as exc:
        raise ValueError(f"syntaxe {kind} invalide") from exc
    extension = formats(role)[kind]
    filename = data.get("filename", "Dockerfile" if kind == "dockerfile" else "document." + extension)
    if (
        not isinstance(filename, str)
        or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", filename)
        or ".." in filename
        or filename in {".", ".."}
    ):
        raise ValueError("nom de fichier simple, sans chemin, requis")
    aliases = {
        "yaml": {".yaml", ".yml"},
        "tf": {".tf", ".tfvars", ".hcl"},
        "ini": {".ini", ".conf", ".cfg", ".service", ".timer"},
        "j2": {".j2", ".tmpl"},
    }
    if Path(filename).suffix.lower() not in aliases.get(extension, {"." + extension}) and not (
        kind == "dockerfile" and filename == "Dockerfile"
    ):
        raise ValueError("nom de fichier incompatible avec le format")
    if kind == "notion-wiki" and (
        role not in IDENTITY_ROLES or not filename.endswith(".notion-source.json")
    ):
        raise ValueError("wiki : architecte/rédacteur et nom .notion-source.json requis")
    if media_pack is not None and (kind not in {"document", "presentation"} or not media_scope):
        raise ValueError("média réservé au document ou à la présentation d’une tâche autorisée")
    generated = {extension: content.encode()}
    if kind == "identity":
        source, svg = from_json(content)
        generated = {"svg": svg.encode(), "json": source.encode()}
    try:
        for output in exports:
            generated[output] = (
                export_structured(content, output, media_pack=media_pack)
                if kind in STRUCTURED_FORMATS
                else export(content, output)
            )
    except RenderRefused:
        raise  # an expected refusal already says what to change
    except Exception as exc:
        raise ValueError("export indisponible ou document hors limites; réduire le document") from exc
    if media_pack is not None:
        generated["media"] = media_pack.encode("utf-8")
    if any(len(value) > GENERATION_OUTPUT_BYTES for value in generated.values()):
        raise ValueError("fichier généré limité à 2 Mo")
    identifier = uuid4().hex
    records = {}
    for ext, value in generated.items():
        download_name = filename
        if ext == "notion":
            download_name = filename.removesuffix(".notion-source.json") + ".notion.json"
        elif ext != extension:
            suffix = ".media.json" if ext == "media" else "." + ext
            download_name = str(Path(filename).with_suffix(suffix))
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", download_name):
            raise ValueError("nom de fichier dérivé limité à 100 caractères")
        records[ext] = {
            "name": f"{identifier}.artifact.{ext}.data",
            "sha256": hashlib.sha256(value).hexdigest(),
            "size": len(value),
            "download_name": download_name,
        }
    # Resolve metadata before creating files; a missing renderer must not leave
    # a partially produced bundle behind.
    versions = {
        name: importlib.metadata.version(name)
        for name in ("reportlab", "python-docx", "markdown-it-py", "python-pptx", "XlsxWriter")
    }
    directory = workspace / ".clawfedora-tool-evidence"
    assert_no_symlinks(directory, label="artefacts")
    directory.mkdir(exist_ok=True)
    directory.chmod(0o750)
    proof = directory / f"{identifier}.json"
    created: list[Path] = []
    try:
        for ext, value in generated.items():
            target = directory / str(records[ext]["name"])
            with target.open("xb") as handle:
                created.append(target)
                handle.write(value)
            target.chmod(0o440)
        # Publish the receipt only after every output is present.
        if proof.exists() or proof.is_symlink():
            raise ValueError("identifiant de reçu déjà utilisé")
        write_json(
            proof,
            {
                "origin": "managed-tool-runner",
                "tool": "clawfedora_artifact",
                "role": role,
                "at": now(),
                "format": kind,
                "artifacts": records,
                "runtime_tested": False,
                "visual_qualification": False,
                "publication_approved": False,
                "source_bytes_verified": False,
                "renderer_versions": versions,
                "source_sha256": hashlib.sha256(content.encode()).hexdigest(),
                **({"media_scope": media_scope, "media_pack_sha256": hashlib.sha256(
                    generated["media"],
                ).hexdigest()} if media_pack is not None else {}),
            },
        )
        created.append(proof)
        proof.chmod(0o440)
    except BaseException:
        for target in reversed(created):
            target.unlink(missing_ok=True)
        raise
    return {
        "references": {ext: f"@tool-file:{identifier}:{ext}" for ext in generated},
        "receipt": proof.relative_to(workspace).as_posix(),
        "source_format": extension,
        "instruction": "Retourner les références comme contenus JSON des chemins attendus. "
        "Pour les exports Markdown, prévoir la source .md dans le même dossier. "
        "Pour document Premium, prévoir JSON et DOCX/PDF/ODT de même nom. "
        "Pour github-document, prévoir JSON et Markdown de même nom ; aucune publication. "
        "Pour notion-wiki, prévoir .notion-source.json et .notion.json, privés. "
        "Pour presentation/workbook, prévoir JSON et PPTX/XLSX de même nom. "
        "Avec média autorisé, inclure la référence media dans le fichier .media.json. "
        "Pour identity, prévoir SVG et JSON de même nom dans le même dossier. "
        "Dans le chat, la passerelle ajoute les liens de téléchargement.",
        "scope": "fichiers produits, code non exécuté, déploiement non testé",
    }


def read_artifact(
    workspace: Path, role: str, identifier: str, extension: str
) -> tuple[Path, dict[str, Any]]:
    if (
        role not in AGENT_IDS
        or len(identifier) != 32
        or any(c not in "0123456789abcdef" for c in identifier)
    ):
        raise ValueError("identité d’artefact invalide")
    for parent in (workspace.parent.parent, workspace.parent, workspace):
        if parent.is_symlink():
            raise ValueError("workspace lié interdit")
    directory = workspace / ".clawfedora-tool-evidence"
    assert_no_symlinks(directory, label="artefact")
    # Select existing managed files by name instead of building paths from download input.
    managed = {path.name: path for path in directory.iterdir() if path.is_file()}
    receipt = managed.get(f"{identifier}.json")
    if receipt is None:
        raise ValueError("reçu d’artefact absent")
    proof = read_json(receipt)
    records = proof.get("artifacts")
    if (
        proof.get("origin") != "managed-tool-runner"
        or proof.get("tool") not in {"clawfedora_artifact", "clawfedora_diagram"}
        or proof.get("role") != role
        or not isinstance(records, dict) or extension not in records
    ):
        raise ValueError("artefact non produit par ce rôle")
    record = records[extension]
    expected = f"{identifier}.artifact.{extension}.data"
    if proof["tool"] == "clawfedora_diagram":
        if role != "architecte-solutions":
            raise ValueError("artefact de schéma réservé à l’architecte")
        expected = f"{identifier}.{extension}"
        permitted = {"svg", "drawio"}
    else:
        kind = proof.get("format")
        if not isinstance(kind, str) or kind not in formats(role):
            raise ValueError("format de reçu interdit pour ce rôle")
        permitted = {formats(role)[kind]}
        if kind in STRUCTURED_FORMATS:
            permitted.update(STRUCTURED_FORMATS[kind])
            if proof.get("media_scope") and kind in {"document", "presentation"}:
                permitted.add("media")
        elif kind == "identity":
            permitted.add("json")
        elif kind == "markdown":
            permitted.update(EXPORT_KINDS)
    if (
        not isinstance(record, dict) or record.get("name") != expected
        or extension not in permitted
        or not isinstance(record.get("sha256"), str)
        or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"])
        or not isinstance(record.get("download_name"), str)
        or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", record["download_name"])
        or ".." in record["download_name"] or record["download_name"] == "."
    ):
        raise ValueError("format ou chemin d’artefact invalide")
    path = managed.get(expected)
    if (
        path is None or path.is_symlink() or path.stat().st_size > 2_000_000
        or (proof["tool"] == "clawfedora_artifact" and (
            type(record.get("size")) is not int or record["size"] != path.stat().st_size
        ))
        or sha256_file(path) != record["sha256"]
    ):
        raise ValueError("artefact modifié ou absent")
    return path, proof
