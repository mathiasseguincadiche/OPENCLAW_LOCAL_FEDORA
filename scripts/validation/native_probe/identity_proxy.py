"""TEST-ONLY stand-in for a local authenticating reverse proxy (G05-T2b, CA-573-03).

Not a deliverable and never installed: it lets the option C prototype run on the
candidate without choosing the production proxy, which stays a decision (see
docs/validation/G05_T2B_NATIVE_SURFACES.md). It reproduces only the properties the
Gateway relies on in ``trusted-proxy`` mode:

- it listens alone in its own network namespace, the only peer the Gateway trusts;
- one port per identity (daily, admin), each behind HTTP Basic authentication checked
  in constant time; a request without the right credentials gets 401 and goes nowhere;
- it removes every identity, forwarding and authorization header the client sent and
  sets its own (user, client address, protocol), so a client cannot choose its identity.

usage: python -I identity_proxy.py CONFIG.json  (written by run_identity_netns.sh)
"""

from __future__ import annotations

import asyncio
import base64
import hmac
import json
import sys
from typing import Any

STRIP = {"x-clawfedora-user", "x-forwarded-for", "x-forwarded-proto", "x-forwarded-host",
         "forwarded", "x-real-ip", "authorization", "proxy-authorization", "connection",
         "keep-alive"}
MAX_HEAD = 64 * 1024


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        writer.close()


async def _handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter,
                  route: dict[str, Any], upstream: tuple[str, int]) -> None:
    try:
        head = await reader.readuntil(b"\r\n\r\n")
    except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError):
        writer.close()
        return
    lines = head.decode("latin-1").split("\r\n")
    request = lines[0]
    headers = [tuple(part.strip() for part in line.split(":", 1))
               for line in lines[1:] if ":" in line]
    values = {name.lower(): value for name, value in headers}
    expected = "Basic " + base64.b64encode(
        f'{route["user"]}:{route["password"]}'.encode()).decode()
    if not hmac.compare_digest(values.get("authorization", "").encode(), expected.encode()):
        writer.write(b"HTTP/1.1 401 Unauthorized\r\nWWW-Authenticate: Basic realm=\"ClawFedora "
                     + route["user"].encode() + b"\"\r\nContent-Length: 0\r\n"
                     b"Connection: close\r\n\r\n")
        await writer.drain()
        writer.close()
        return
    upgrade = values.get("upgrade", "").lower() == "websocket"
    peer = writer.get_extra_info("peername")[0]
    forwarded = [request] + [f"{name}: {value}" for name, value in headers
                             if name.lower() not in STRIP]
    forwarded += [f"x-clawfedora-user: {route['user']}", f"x-forwarded-for: {peer}",
                  "x-forwarded-proto: http", f"x-forwarded-host: {values.get('host', '')}",
                  "Connection: Upgrade" if upgrade else "Connection: close"]
    up_reader, up_writer = await asyncio.open_connection(*upstream)
    up_writer.write(("\r\n".join(forwarded) + "\r\n\r\n").encode("latin-1"))
    await up_writer.drain()
    await asyncio.gather(_pipe(reader, up_writer), _pipe(up_reader, writer))


async def _main(config: dict[str, Any]) -> None:
    upstream = (str(config["upstream_host"]), int(config["upstream_port"]))
    servers = [
        await asyncio.start_server(
            lambda r, w, route=route: _handle(r, w, route, upstream),
            config["listen_host"], int(route["port"]), limit=MAX_HEAD)
        for route in config["routes"]
    ]
    print("identity proxy ready", flush=True)
    await asyncio.gather(*(server.serve_forever() for server in servers))


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as handle:
        asyncio.run(_main(json.load(handle)))
