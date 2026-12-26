"""Synthetic GitHub and Notion on loopback: no account, no network (G05-T5d).

One repository, one page with two blocks. Every request is recorded with the token it
carried. ``on_request`` lets a test change something between two requests.
"""

from __future__ import annotations

import base64
import hashlib
import json
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

REPO = "exemple-synth/depot-synth"
HEAD = "a" * 40
PAGE, BLOCK, OTHER = "1" * 32, "2" * 32, "3" * 32
KINDS = ("github-lecture", "github-ecriture", "notion-lecture", "notion-ecriture")
TOKENS = {kind: f"jeton-synthetique-{kind}" for kind in KINDS}  # like no real token
FILES = {"infra/main.tf": 'terraform { required_version = ">= 1.10" }\n',
         "README.md": "# Dépôt synthétique\n"}


def _sha(text: str) -> str:
    return hashlib.sha1(text.encode(), usedforsecurity=False).hexdigest()


class FakeRemotes:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.head = HEAD
        self.branches: list[str] = []
        self.pulls: list[dict[str, Any]] = []
        self.blobs: dict[str, str] = {}
        self.blocks = {BLOCK: "Texte initial", OTHER: "Autre bloc"}
        self.edited = 0
        self.fail: set[str] = set()  # "METHOD /path/suffix" answered by HTTP 500
        self.on_request: Callable[[str, str], None] | None = None
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args: Any) -> None:
                pass

            def _answer(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                body = json.loads(raw) if raw else {}
                path = self.path.partition("?")[0]
                token = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
                fake.calls.append({"method": self.command, "path": path, "body": body,
                                   "token": next((k for k, v in TOKENS.items() if v == token),
                                                 token and "inconnu")})
                if fake.on_request:
                    fake.on_request(self.command, path)
                try:
                    if any(f"{self.command} {path}".endswith(item) or item == f"{self.command} *"
                           for item in fake.fail):
                        status, answer = 500, {"message": "panne " + token}
                    else:
                        status, answer = 200, fake.answer(self.command, path, body)
                except KeyError:
                    status, answer = 404, {"message": "absent"}
                data = json.dumps(answer).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = _answer

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def writes(self) -> list[dict[str, Any]]:
        return [call for call in self.calls if call["method"] != "GET"]

    def block(self, ident: str) -> dict[str, Any]:
        text = self.blocks[ident]
        return {"id": ident, "type": "paragraph", "archived": False, "has_children": False,
                "last_edited_time": f"2026-12-26T10:{self.edited:02d}:00Z",
                "parent": {"type": "page_id", "page_id": PAGE},
                "paragraph": {"rich_text": [{
                    "type": "text", "plain_text": text, "href": None,
                    "text": {"content": text, "link": None},
                    "annotations": {"bold": False, "color": "default"}}]}}

    def answer(self, method: str, path: str, body: dict[str, Any]) -> dict[str, Any]:
        root = f"/repos/{REPO}"
        if path.startswith("/v1/"):
            _, _, kind, ident, *rest = path.split("/")
            if method == "PATCH" and kind == "blocks":
                self.blocks[ident] = body["paragraph"]["rich_text"][0]["text"]["content"]
                self.edited += 1
                return self.block(ident)
            if method != "GET" or (kind == "pages" and ident != PAGE):
                raise KeyError(path)
            if rest:
                return {"results": [self.block(i) for i in self.blocks], "has_more": False}
            return self.block(ident) if kind == "blocks" else {
                "id": PAGE, "archived": False, "properties": {
                    "nom": {"type": "title", "title": [{"plain_text": "Page synthétique"}]}}}
        if not path.startswith(root):
            raise KeyError(path)
        path = path.removeprefix(root)
        if method == "GET":
            if path.startswith("/git/ref/heads/atelier/"):
                if path.removeprefix("/git/ref/heads/") not in self.branches:
                    raise KeyError(path)
                return {"object": {"sha": HEAD}}
            blobs = {_sha(text): text for text in FILES.values()}
            if path.startswith("/git/blobs/"):
                raw = blobs[path.rpartition("/")[2]].encode()
                return {"encoding": "base64", "content": base64.b64encode(raw).decode()}
            return {"": {"default_branch": "main", "archived": False},
                    "/git/ref/heads/main": {"object": {"sha": self.head}},
                    f"/git/commits/{HEAD}": {"tree": {"sha": "b" * 40}},
                    f"/commits/{HEAD}": {"sha": HEAD, "commit": {"tree": {"sha": "b" * 40}}},
                    f"/git/trees/{'b' * 40}": {"truncated": False, "tree": [
                        {"path": name, "type": "blob", "mode": "100644", "sha": _sha(text),
                         "size": len(text.encode())} for name, text in FILES.items()]},
                    }[path]
        if method != "POST":
            raise KeyError(path)
        if path == "/git/blobs":
            self.blobs[_sha(body["content"])] = body["content"]
            return {"sha": _sha(body["content"])}
        if path == "/git/refs":
            self.branches.append(body["ref"].removeprefix("refs/heads/"))
        if path == "/pulls":
            self.pulls.append(body)
            return {"html_url": f"https://github.com/{REPO}/pull/{len(self.pulls)}",
                    "draft": body["draft"]}
        return {"/git/trees": {"sha": "c" * 40}, "/git/commits": {"sha": "d" * 40},
                "/git/refs": {}}[path]
