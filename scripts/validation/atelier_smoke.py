"""Operator-only synthetic turns through the real loopback Atelier routes."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from collections.abc import Callable
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from verify_web_config import verify_file

from clawfedora.core_config import role_model
from clawfedora.daily_surface import native_only
from clawfedora.lifecycle import model_plan
from clawfedora.operator_access import authorization, read_key
from clawfedora.storage import load_settings, require_storage

HOST = "127.0.0.1"
PORT = 18890
ORIGIN = f"http://{HOST}:{PORT}"
MARKER = "ATELIER_LOCAL_OK"
ROLES = ("chef-operations", "ingenieur-devops", "redacteur-pedagogique")
TOOL_ROLE = "redacteur-pedagogique"
FILE_NAME = "recette-atelier.txt"
Request = Callable[[str, int, dict[str, str] | None], bytes]


def request(path: str, expected: int, payload: dict[str, str] | None = None) -> bytes:
    client = HTTPConnection(HOST, PORT, timeout=680)
    try:
        if payload is None:
            client.request("GET", path)
        else:
            client.request(
                "POST", path, json.dumps(payload),
                {"Origin": ORIGIN, "Content-Type": "application/json",
                 "Authorization": authorization(read_key(PORT))},
            )
        with client.getresponse() as response:
            if response.status != expected:
                raise ValueError(f"{path.split('?')[0]} : HTTP {response.status}")
            content = response.read(150_001)
            if len(content) > 150_000:
                raise ValueError("Réponse Atelier trop grande")
            return content
    finally:
        client.close()


def document(raw: bytes) -> dict[str, Any]:
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Document Atelier invalide")
    return value


def check_turn(
    role: str, send: Request = request, notify: Callable[[str], None] = print,
) -> None:
    thread = document(send("/api/chat/new", 201, {"agent": role}))
    identifier = thread.get("id")
    if not isinstance(identifier, str) or not re.fullmatch(r"[a-f0-9]{32}", identifier):
        raise ValueError("Identifiant de discussion inattendu")
    notify(f"ATELIER_DISCUSSION role={role} id={identifier}")

    prompt = f"Recette synthétique Atelier. Réponds avec le marqueur {MARKER}."
    if role == TOOL_ROLE:
        prompt += (
            f" Utilise réellement clawfedora_artifact avec format text, filename {FILE_NAME}"
            f" et content {MARKER}. Ce fichier local est demandé et autorisé. "
            "Ne propose aucune autre action."
        )
    send("/api/chat/send", 200, {"id": identifier, "message": prompt})
    saved = document(send("/api/chat?" + urlencode({"id": identifier}), 200, None))
    messages = saved.get("messages")
    if (
        saved.get("id") != identifier
        or saved.get("agent") != role
        or saved.get("project") is not None
        or saved.get("pending") is not None
        or not isinstance(messages, list)
        or len(messages) != 2
        or messages[0] != {"role": "user", "content": prompt}
        or not isinstance(messages[1], dict)
        or messages[1].get("role") != "assistant"
        or not isinstance(messages[1].get("content"), str)
        or MARKER not in messages[1]["content"]
    ):
        raise ValueError(f"Tour Atelier incomplet ou inattendu pour {role}")

    if role == TOOL_ROLE:
        for artifact in messages[1].get("artifacts", []):
            receipt = artifact.get("receipt") if isinstance(artifact, dict) else None
            if (
                isinstance(receipt, str)
                and re.fullmatch(r"[a-f0-9]{32}", receipt)
                and artifact.get("name") == FILE_NAME
                and artifact.get("format") == "txt"
            ):
                query = urlencode({"id": identifier, "receipt": receipt, "format": "txt"})
                if send("/api/chat/artifact?" + query, 200, None).strip() == MARKER.encode():
                    return
        raise ValueError("Fichier synthétique absent ou contenu divergent")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--apply", action="store_true", required=True)
    args = parser.parse_args()
    try:
        require_storage(args.runtime_root, load_settings(args.root))
        if not (args.runtime_root / ".openclaw-fedora-runtime").is_file():
            raise ValueError("Atelier géré requis")
        if native_only(args.runtime_root):
            raise ValueError("Atelier arrêté : OpenClaw est la seule interface quotidienne")
        verify_file(args.runtime_root / "state/openclaw/openclaw.json", private=True)
        for unit in ("openclaw-gateway.service", "clawfedora-dashboard.service"):
            if subprocess.run(
                ["systemctl", "--user", "is-active", "--quiet", unit],
                timeout=5, check=False,
            ).returncode:
                raise ValueError(f"Service inactif : {unit}")
        expected = {item["alias"] for item in model_plan(args.root)}
        assigned = {role: role_model(args.root, role) for role in ROLES}
        if len(assigned) != len(expected) or set(assigned.values()) != expected:
            raise ValueError("Les rôles de recette ne couvrent plus la flotte locale")
        for role, alias in assigned.items():
            check_turn(role)
            print(f"ATELIER_TURN=PASS role={role} model_policy={alias}")
    except (OSError, ValueError, TypeError, HTTPException, subprocess.TimeoutExpired) as exc:
        print(f"ACCEPTANCE_ATELIER=FAIL {exc}")
        return 2
    print("ACCEPTANCE_ATELIER=PASS turns=3 synthetic_artifact=verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
