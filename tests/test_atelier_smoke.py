"""The acceptance verifies persisted turns and the bytes of a native tool receipt."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "validation"))
import atelier_smoke  # noqa: E402


@pytest.mark.parametrize("valid_bytes", [True, False])
def test_atelier_smoke_reloads_the_turn_and_artifact(valid_bytes):
    thread_id = "1" * 32
    receipt = "2" * 32
    requests = []
    sent = {}

    def send(path, expected, payload):
        requests.append((path, expected))
        if path == "/api/chat/new":
            return json.dumps({"id": thread_id}).encode()
        if path == "/api/chat/send":
            sent.update(payload)
            return b"{}"
        if path.startswith("/api/chat?"):
            return json.dumps({
                "id": thread_id, "project": None, "pending": None,
                "agent": atelier_smoke.TOOL_ROLE,
                "messages": [
                    {"role": "user", "content": sent["message"]},
                    {"role": "assistant", "content": atelier_smoke.MARKER, "artifacts": [
                        {"format": "txt", "name": atelier_smoke.FILE_NAME, "receipt": receipt},
                    ]},
                ],
            }).encode()
        assert path == f"/api/chat/artifact?id={thread_id}&receipt={receipt}&format=txt"
        return atelier_smoke.MARKER.encode() if valid_bytes else b"unexpected"

    if valid_bytes:
        atelier_smoke.check_turn(atelier_smoke.TOOL_ROLE, send)
    else:
        with pytest.raises(ValueError, match="contenu divergent"):
            atelier_smoke.check_turn(atelier_smoke.TOOL_ROLE, send)
    assert [code for _, code in requests] == [201, 200, 200, 200]
