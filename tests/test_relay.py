"""G05-T6a: the local relay, off by default and reversible (D-G05-R03, option C).

Pure parts and the shell logic with stub commands: nothing is installed, started or changed
on the host. The real Caddy and the real candidate are in check_native_relay.py.
"""

from __future__ import annotations

import json
import os
import re
import runpy
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from clawfedora import relay
from clawfedora.native_stream import APPROVAL, MARKER

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/relay"
HASH = "$2a$14$" + "a" * 53
TOKEN = "t" * 48
REQUEST = "1877e4f9-be58-46b0-a2ac-e9fd5679b441"


def _merge(target: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Merge semantics documented by ``openclaw config patch``: null deletes."""
    for key, value in patch.items():
        if value is None:
            target.pop(key, None)
        elif isinstance(value, dict):
            target[key] = _merge(dict(target.get(key) or {}), value)
        else:
            target[key] = value
    return target


@pytest.fixture
def runtime(tmp_path: Path) -> Path:
    path = tmp_path / "state/openclaw/openclaw.json"
    path.parent.mkdir(parents=True)
    _write(tmp_path, {"gateway": {"mode": "local", "bind": "loopback",
                                  "controlUi": {"communityInvite": False},
                                  "auth": {"mode": "token", "token": TOKEN}}})
    return tmp_path


def _write(runtime: Path, config: dict[str, Any]) -> None:
    path = runtime / "state/openclaw/openclaw.json"
    path.write_text(json.dumps(config))
    path.chmod(0o600)


def _read(runtime: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((runtime / "state/openclaw/openclaw.json").read_text())
    return data


def _apply(runtime: Path, patch: dict[str, Any]) -> dict[str, Any]:
    config = _merge(_read(runtime), patch)
    _write(runtime, config)
    return config


# ---------------------------------------------------------------- Gateway settings

def test_the_gateway_goes_to_the_relay_and_back(runtime: Path) -> None:
    before = _read(runtime)
    assert relay.state(before) == "off"
    config = _apply(runtime, relay.patch_on(runtime))
    assert relay.state(config) == "partial" and "token" not in config["gateway"]["auth"]
    config = _apply(runtime, relay.patch_password(runtime))
    assert relay.state(config) == "on" and config["gateway"]["bind"] == "loopback"
    assert len(config["gateway"]["auth"]["password"]) == 64
    after = _apply(runtime, relay.patch_off(runtime))
    assert relay.state(after) == "off"
    token = after["gateway"]["auth"].pop("token")
    assert token != before["gateway"]["auth"].pop("token") and len(token) == 64
    assert after == before


def test_the_way_back_is_open_halfway(runtime: Path) -> None:
    _apply(runtime, relay.patch_on(runtime))
    assert relay.state(_apply(runtime, relay.patch_off(runtime))) == "off"


def test_daily_rights_never_include_administration() -> None:
    settings = relay._enabled()
    proxy = settings["auth"]["trustedProxy"]
    daily = settings["auth"]["identityScopes"]["quotidien"]
    assert daily == ["operator.sessions.read", "operator.sessions.write", "operator.approvals",
                     "operator.questions"]
    assert proxy["deviceAutoApprove"]["scopes"] == daily
    assert proxy["allowLoopback"] is False and proxy["allowUsers"] == ["quotidien", "admin"]
    assert proxy["requiredHeaders"] == ["x-forwarded-proto"]
    assert settings["trustedProxies"] == ["10.77.0.2"]


@pytest.mark.parametrize("gateway", [
    {"auth": {"mode": "password", "password": "p" * 40}},
    {"auth": {"mode": "none"}},
    {"auth": {"mode": "token", "token": {"source": "env", "id": "OPENCLAW_GATEWAY_TOKEN"}}},
    {"auth": {"mode": "token", "token": TOKEN, "allowTailscale": True}},
    {"auth": {"mode": "token", "token": TOKEN}, "trustedProxies": ["10.0.0.1"]},
    {"auth": {"mode": "token", "token": TOKEN}, "controlUi": {"allowedOrigins": ["http://x"]}},
    {"auth": {"mode": "trusted-proxy"}},
    {"auth": []},
])
def test_somebody_elses_settings_are_never_touched(runtime: Path, gateway: dict[str, Any]
                                                   ) -> None:
    _write(runtime, {"gateway": gateway})
    assert relay.state(_read(runtime)) == "unknown"
    for make in relay.PATCHES.values():
        with pytest.raises(ValueError, match="rien n'a été changé"):
            make(runtime)


@pytest.mark.parametrize("change", [
    {"auth": {"trustedProxy": {"allowLoopback": True}}},
    {"auth": {"identityScopes": {"quotidien": ["operator.admin"]}}},
    {"auth": {"password": "court"}},
    {"auth": {"token": TOKEN}},
    {"trustedProxies": ["127.0.0.1"]},
    {"controlUi": {"allowedOrigins": ["*"]}},
])
def test_an_altered_relay_setting_is_not_reported_as_on(runtime: Path, change: dict[str, Any]
                                                        ) -> None:
    _apply(runtime, relay.patch_on(runtime))
    _apply(runtime, relay.patch_password(runtime))
    assert relay.state(_apply(runtime, {"gateway": change})) == "unknown"


def test_the_atelier_streaming_blocks_the_relay(runtime: Path) -> None:
    marker = runtime / MARKER
    marker.parent.mkdir(parents=True)
    marker.write_text(APPROVAL + "\n")
    marker.chmod(0o600)
    (runtime / ".openclaw-fedora-runtime").write_text("x")
    with pytest.raises(ValueError, match="streaming de l'Atelier"):
        relay.patch_on(runtime)


def test_a_new_configuration_keeps_the_relay(runtime: Path) -> None:
    """03_configure_openclaw.sh and 17_web_access.sh merge this patch: the relay stays, and
    the patch never names the mode, which would make the CLI drop the local password."""
    from clawfedora.openclaw_config import build_openclaw_patch

    _apply(runtime, relay.patch_on(runtime))
    _apply(runtime, relay.patch_password(runtime))
    patch = build_openclaw_patch(ROOT, runtime)
    assert "auth" not in patch["gateway"]
    assert relay.state(_apply(runtime, patch)) == "on"


# ---------------------------------------------------------------------- passwords

def _caddy(tmp_path: Path, body: str = f"cat > \"$0.in\"; echo '{HASH}'") -> str:
    path = tmp_path / "caddy"
    path.write_text(f'#!/bin/bash\necho "$@" >> "$0.args"\n{body}\n')
    path.chmod(0o755)
    return str(path)


def _ask(*answers: str) -> Any:
    values = iter(answers)
    return lambda _prompt: next(values)


def test_only_hashes_are_written_in_private_files(tmp_path: Path) -> None:
    caddy = _caddy(tmp_path)
    folder = tmp_path / "comptes"
    folder.mkdir()
    relay.write_accounts(folder, caddy, _ask("quotidien-1234", "quotidien-1234",
                                             "administre-1234", "administre-1234"))
    assert (folder / "quotidien.auth").read_text() == f"quotidien {HASH}\n"
    assert (folder / "admin.auth").read_text() == f"admin {HASH}\n"
    assert {p.stat().st_mode & 0o777 for p in folder.iterdir()} == {0o600}
    assert "1234" not in (tmp_path / "caddy.args").read_text()  # never an argument
    assert (tmp_path / "caddy.in").read_text() == "administre-1234\n"


@pytest.mark.parametrize("answers", [
    ("quotidien-1234", "quotidien-1235"),
    ("court", "court", "administre-1234", "administre-1234"),
    ("a" * 73, "a" * 73, "administre-1234", "administre-1234"),
    ("mot de passe été", "mot de passe été", "administre-1234", "administre-1234"),
    (" quotidien-1234", " quotidien-1234", "administre-1234", "administre-1234"),
    ("identique-1234", "identique-1234", "identique-1234", "identique-1234"),
])
def test_a_bad_password_writes_nothing(tmp_path: Path, answers: tuple[str, ...]) -> None:
    folder = tmp_path / "comptes"
    folder.mkdir()
    with pytest.raises(ValueError):
        relay.write_accounts(folder, _caddy(tmp_path), _ask(*answers))
    assert not list(folder.iterdir()) and not (tmp_path / "caddy.args").exists()


@pytest.mark.parametrize("body", ["exit 1", "echo bonjour", f"echo '{HASH}'; exit 1"])
def test_a_caddy_failure_is_told(tmp_path: Path, body: str) -> None:
    folder = tmp_path / "comptes"
    folder.mkdir()
    with pytest.raises(ValueError, match="Caddy"):
        relay.write_accounts(folder, _caddy(tmp_path, body), _ask(
            "quotidien-1234", "quotidien-1234", "administre-1234", "administre-1234"))


def test_the_patch_is_not_shown_on_a_screen(runtime: Path, capsys: pytest.CaptureFixture[str],
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdout.isatty", lambda: True, raising=False)
    assert relay.main(["patch-on", str(runtime)]) == 2
    out = capsys.readouterr()
    assert out.out == "" and "secret" in out.err


# ------------------------------------------------------------------ versioned files

def test_the_relay_files_agree_with_the_gateway_settings() -> None:
    caddy = (CONFIG / "Caddyfile").read_text(encoding="utf-8")
    net = (CONFIG / "relay-net.sh").read_text(encoding="utf-8")
    sites = re.findall(r"^(http://\S+) \{\n\timport identite (\S+) \S+ \d+ (\S+)\n", caddy, re.M)
    # The rights are sent too: over HTTP, a request without them gets every right.
    assert [(url, user, scopes.split(",")) for url, user, scopes in sites] == [
        (relay.DAILY_ORIGIN, "quotidien", relay.IDENTITIES["quotidien"]),
        (relay.ADMIN_ORIGIN, "admin", relay.IDENTITIES["admin"])]
    assert set(re.findall(r"reverse_proxy (\S+)", caddy)) == {"10.77.0.1:18789"}
    # Authentication first, in a ``route`` block that keeps the written order.
    order = [caddy.rindex(word) for word in (
        "\thandle {\n\t\troute {\n\t\t\tbasic_auth", "respond @etranger", "respond @api",
        "import sans_identite", "reverse_proxy", "header_up X-Clawfedora-User {args[0]}")]
    assert order == sorted(order)
    # The only page without a password: read-only, no WebSocket, no claimed identity.
    health = caddy[caddy.index("@sante {"):caddy.index("basic_auth")]
    for line in ("method GET", "path /healthz", "not header Upgrade *", "import sans_identite",
                 "rewrite * /healthz?"):
        assert line in health
    for line in ("admin off", "auto_https off", "request_header -Authorization",
                 "request_header -X-Clawfedora-User", "request_header -X-Openclaw-*",
                 "request_header -X-Occ-*", "header_up X-Openclaw-Scopes {args[3]}"):
        assert line in caddy
    assert "$2" not in caddy  # no hash in the repository
    assert f"ip saddr {relay.RELAY} ip daddr 10.77.0.1 tcp dport 18789 dnat ip to 127.0.0.1" in net
    assert net.index("nft -f -") < net.index("ip link add")  # rules before the link


def test_the_relay_service_has_no_privilege() -> None:
    unit = (CONFIG / "clawfedora-relay.service").read_text(encoding="utf-8")
    for line in ("User=caddy", "NetworkNamespacePath=/run/netns/clawrelay",
                 "NoNewPrivileges=yes", "CapabilityBoundingSet=", "ProtectSystem=strict",
                 "ProtectHome=yes", "BindsTo=clawfedora-relay-net.service",
                 "After=clawfedora-relay-net.service"):
        assert line in unit.splitlines()
    net = (CONFIG / "clawfedora-relay-net.service").read_text(encoding="utf-8")
    assert "[Install]" not in net  # started only for the relay


def test_nothing_else_installs_the_relay() -> None:
    for path in sorted((ROOT / "scripts/linux").glob("*.sh")):
        text = path.read_text(encoding="utf-8")
        if path.name != "28_relay.sh":
            assert "claw_relay_enable" not in text and "28_relay.sh" not in text, path.name


# --------------------------------------------------------------------- shell logic

STUBS = {
    "sudo": 'echo "sudo $*" >> "$LOG"\n'
            '[[ -z "${FAIL:-}" || "$*" != *"$FAIL"* ]] || exit 1\nexec "$@"\n',
    "install": 'args=(); while (($#)); do case "$1" in -o|-g) shift 2;; *) args+=("$1"); '
               'shift;; esac; done; exec /usr/bin/install "${args[@]}"\n',
    "systemctl": 'if [[ "$*" == "--user show "* ]]; then\n'
                 '  echo LoadState=loaded\n'
                 '  echo "FragmentPath=$HOME/.config/systemd/user/openclaw-gateway.service"\n'
                 '  exit 0; fi\n'
                 'echo "systemctl $*" >> "$LOG"\n'
                 '[[ -z "${FAIL:-}" || "systemctl $*" != *"$FAIL"* ]] || exit 1\n',
    "restorecon": "exit 0\n",
    "semanage": 'case "$2" in -l) cat "$LABELS";; '
                '-a) echo "http_port_t  tcp  ${*: -1}" >> "$LABELS";; '
                '-d) sed -i "/ ${*: -1}\\$/d" "$LABELS";; esac\n',
    "curl": 'case "$*" in */healthz*) printf "%s" "${HEALTH:-200}";; '
            '*) printf "%s" "${CODE:-401}";; esac\n',
    "sleep": "exit 0\n",
}
# A CLI with the two behaviours that matter: merge, and the password dropped with the mode.
CLI = '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
path = Path(os.environ["OPENCLAW_STATE_DIR"]) / "openclaw.json"
if sys.argv[1:3] == ["config", "patch"]:
    patch = json.load(sys.stdin)
    if "mode" in patch["gateway"].get("auth", {}) and patch["gateway"]["auth"]["mode"] != "token":
        patch["gateway"]["auth"].pop("password", None)
    def merge(t, p):
        for k, v in p.items():
            if v is None: t.pop(k, None)
            elif isinstance(v, dict): t[k] = merge(dict(t.get(k) or {}), v)
            else: t[k] = v
        return t
    path.write_text(json.dumps(merge(json.loads(path.read_text()), patch)))
elif sys.argv[1:3] == ["gateway", "call"]:
    broken = Path(os.environ["HOME"]) / "gateway-broken"
    relay = json.loads(path.read_text())["gateway"]["auth"]["mode"] == "trusted-proxy"
    if relay and broken.exists():
        sys.exit(1)
    paired = (Path(os.environ["HOME"]) / "paired").exists()
    if relay and not paired:
        print(json.dumps({"ok": False, "error": {"code": "NOT_PAIRED", "message": "device pairing",
                          "details": {"requestId": "REQUEST"}}}))
        sys.exit(1)
    if sys.argv[3] != "health":
        print(json.dumps({"ok": False, "error": {"code": "INVALID_REQUEST",
                          "message": "unknown method: " + sys.argv[3]}}))
        sys.exit(1)
elif sys.argv[1:3] == ["devices", "approve"]:
    if sys.argv[3] != "REQUEST":
        sys.exit(1)
    (Path(os.environ["HOME"]) / "paired").touch()
'''


@pytest.fixture
def host(tmp_path: Path, runtime: Path) -> dict[str, Path]:
    stubs, home = tmp_path / "stubs", tmp_path / "home"
    stubs.mkdir()
    for name, body in STUBS.items():
        (stubs / name).write_text("#!/bin/bash\n" + body)
        (stubs / name).chmod(0o755)
    # The interpreter of these tests, wherever CI installed it, as the system's python3.
    (stubs / "python3").write_text(f'#!/bin/bash\nexec {shlex.quote(sys.executable)} "$@"\n')
    (stubs / "python3").chmod(0o755)
    cli = home / ".openclaw/bin/openclaw"
    cli.parent.mkdir(parents=True)
    cli.write_text(CLI.replace("REQUEST", REQUEST))
    cli.chmod(0o755)
    unit = home / ".config/systemd/user/openclaw-gateway.service"
    unit.parent.mkdir(parents=True)
    unit.write_text(subprocess.run(
        ["bash", "-c", f"source {ROOT}/scripts/linux/lib/runtime.sh; claw_gateway_unit"],
        capture_output=True, text=True, check=True).stdout)
    accounts = tmp_path / "comptes"
    accounts.mkdir()
    for name in ("quotidien", "admin"):
        (accounts / f"{name}.auth").write_text(f"{name} {HASH}\n")
    for name in ("log", "labels"):
        (tmp_path / name).touch()
    (tmp_path / "systemd").mkdir()
    return {"tmp": tmp_path, "home": home, "stubs": stubs, "accounts": accounts,
            "runtime": runtime, "log": tmp_path / "log", "labels": tmp_path / "labels",
            "etc": tmp_path / "etc-relay", "net": tmp_path / "libexec/relay-net",
            "systemd": tmp_path / "systemd"}


def _shell(host: dict[str, Path], call: str, **env: str) -> subprocess.CompletedProcess[str]:
    script = (f"set -Eeuo pipefail; source {ROOT}/scripts/linux/lib/runtime.sh; "
              f"source {ROOT}/scripts/linux/lib/relay.sh; CLAW_RELAY_ETC={host['etc']}; "
              f"CLAW_RELAY_NET={host['net']}; CLAW_RELAY_SYSTEMD={host['systemd']}; {call}")
    return subprocess.run(
        ["bash", "-c", script], capture_output=True, text=True, timeout=120, check=False,
        env={"PATH": f"{host['stubs']}:{os.environ['PATH']}", "HOME": str(host["home"]),
             "LOG": str(host["log"]), "LABELS": str(host["labels"]), **env})


def _enable(host: dict[str, Path], **env: str) -> subprocess.CompletedProcess[str]:
    return _shell(host, f"claw_relay_enable {host['runtime']} {host['accounts']}", **env)


def _disable(host: dict[str, Path], **env: str) -> subprocess.CompletedProcess[str]:
    return _shell(host, f"claw_relay_disable {host['runtime']}", **env)


def _traces(host: dict[str, Path]) -> list[Path]:
    return [p for p in (host["etc"], host["net"], *host["systemd"].iterdir()) if p.exists()]


def test_enable_then_disable_leaves_nothing(host: dict[str, Path]) -> None:
    before = _read(host["runtime"])
    done = _enable(host)
    assert done.returncode == 0, done.stderr
    assert relay.state(_read(host["runtime"])) == "on"
    assert sorted(p.name for p in host["etc"].iterdir()) == [
        "Caddyfile", "admin.auth", "quotidien.auth"]
    assert (host["etc"] / "admin.auth").stat().st_mode & 0o777 == 0o640
    assert host["net"].stat().st_mode & 0o777 == 0o755
    assert host["labels"].read_text().split() == [
        "http_port_t", "tcp", "18790", "http_port_t", "tcp", "18791"]
    log = host["log"].read_text()
    password = _read(host["runtime"])["gateway"]["auth"]["password"]
    assert password not in log + done.stdout + done.stderr
    # The relay answers before the Gateway trusts it.
    assert log.index("restart clawfedora-relay-net") < log.index("--user start openclaw-gateway")

    done = _disable(host)
    assert done.returncode == 0, done.stderr
    after = _read(host["runtime"])
    for config in (before, after):
        config["gateway"]["auth"].pop("token")
    assert after == before and not _traces(host) and host["labels"].read_text() == ""
    assert _disable(host).returncode == 0  # safe to run again


def test_the_account_is_approved_with_the_gateway_stopped(host: dict[str, Path]) -> None:
    assert _enable(host).returncode == 0
    calls = [line for line in host["log"].read_text().splitlines() if "openclaw-gateway" in line]
    assert calls == [f"systemctl --user {verb} openclaw-gateway.service"
                     for verb in ("stop", "start", "stop", "start")]
    assert _disable(host).returncode == 0
    host["log"].write_text("")
    assert _enable(host).returncode == 0  # already approved: no second approval
    assert host["log"].read_text().count("--user stop") == 1  # the patches, nothing else


def test_the_patches_never_meet_a_running_gateway(host: dict[str, Path]) -> None:
    """Running, the Gateway restarts by itself at the first patch and the second finds
    nobody (measured with a real systemd). A refused patch still leaves it started."""
    cli = host["home"] / ".openclaw/bin/openclaw"
    cli.write_text(cli.read_text().replace(
        'if sys.argv[1:3] == ["config", "patch"]:',
        f'last = [l for l in open({str(host["log"])!r}) if "openclaw-gateway" in l][-1:]\n'
        'if sys.argv[1:3] == ["config", "patch"]:\n'
        '    if not last or " stop " not in last[0]: sys.exit("ECONNREFUSED")', 1))
    assert _enable(host).returncode == 0
    assert _disable(host).returncode == 0
    cli.write_text("#!/bin/bash\nexit 1\n")
    host["log"].write_text("")
    assert _enable(host).returncode != 0
    calls = [line for line in host["log"].read_text().splitlines() if "openclaw-gateway" in line]
    assert calls[-1].startswith("systemctl --user start")


def test_the_gateway_of_another_installation_is_never_touched(host: dict[str, Path]) -> None:
    assert _enable(host).returncode == 0
    unit = host["home"] / ".config/systemd/user/openclaw-gateway.service"
    unit.write_text("[Service]\nExecStart=/usr/bin/true\n")
    before = (_read(host["runtime"]), _traces(host))
    host["log"].write_text("")
    for done in (_disable(host),
                 _shell(host, f"claw_relay_gateway {host['runtime']} patch-off")):
        assert done.returncode == 2 and "n'a pas été écrit par ClawFedora" in done.stderr
    assert host["log"].read_text() == ""  # no stop, no start, no removal
    assert (_read(host["runtime"]), _traces(host)) == before


@pytest.mark.parametrize("answer", [
    "", "[]", "{}", '{"ok": true}', '{"error": {"code": "NOT_PAIRED"}}',
    '{"error": {"code": "NOT_PAIRED", "details": {"requestId": "--latest"}}}',
    '{"error": {"code": "UNAUTHORIZED", "message": "unauthorized"}}'])
def test_only_our_own_exact_request_is_approved(answer: str) -> None:
    with pytest.raises(ValueError):
        relay.pairing_request(answer)


def test_a_label_already_there_is_kept_once(host: dict[str, Path]) -> None:
    host["labels"].write_text("http_port_t  tcp  18790\n")
    assert _enable(host).returncode == 0
    assert host["labels"].read_text().count("18790") == 1


@pytest.mark.parametrize("env", [
    {"FAIL": "semanage port -a"}, {"FAIL": "restart clawfedora-relay-net"}, {"CODE": "200"},
    {"CODE": "000"}, {"FAIL": "--user start openclaw-gateway"}, {"HEALTH": "502"},
])
def test_a_failed_activation_can_always_be_undone(host: dict[str, Path], env: dict[str, str]
                                                  ) -> None:
    assert _enable(host, **env).returncode != 0
    assert _disable(host).returncode == 0
    assert relay.state(_read(host["runtime"])) == "off" and not _traces(host)


def test_a_gateway_that_refuses_the_relay_goes_back_to_the_token(host: dict[str, Path]) -> None:
    (host["home"] / "gateway-broken").touch()
    done = _enable(host)
    assert done.returncode != 0 and "ne répond pas" in done.stderr
    assert _disable(host).returncode == 0
    assert relay.state(_read(host["runtime"])) == "off" and not _traces(host)


def test_an_activation_stopped_between_its_two_steps_is_undone(host: dict[str, Path]) -> None:
    _apply(host["runtime"], relay.patch_on(host["runtime"]))
    assert relay.state(_read(host["runtime"])) == "partial"
    assert _disable(host).returncode == 0
    assert relay.state(_read(host["runtime"])) == "off"


def test_a_service_that_does_not_stop_keeps_its_files(host: dict[str, Path]) -> None:
    assert _enable(host).returncode == 0
    assert _disable(host, FAIL="systemctl stop clawfedora-relay.service").returncode != 0
    assert (host["systemd"] / "clawfedora-relay-net.service").exists() and host["net"].exists()
    assert _disable(host).returncode == 0 and not _traces(host)


def test_activation_needs_the_relay_to_reach_the_gateway(host: dict[str, Path]) -> None:
    """The password page alone says nothing of what is behind it."""
    done = _enable(host, HEALTH="502")
    assert done.returncode != 0 and "ne joint pas le Gateway" in done.stderr


@pytest.mark.parametrize("content", [None, "{illisible"])
def test_a_lost_configuration_does_not_keep_the_relay(host: dict[str, Path],
                                                      content: str | None) -> None:
    assert _enable(host).returncode == 0
    path = host["runtime"] / "state/openclaw/openclaw.json"
    path.unlink()
    if content is not None:
        path.write_text(content)
        path.chmod(0o600)
    done = _disable(host)
    # Nothing to put back when the file is gone; an unreadable one is reported.
    assert (done.returncode == 0) is (content is None)
    assert not _traces(host) and host["labels"].read_text() == ""
    assert content is None or path.read_text() == content


@pytest.mark.parametrize("env", [{}, {"FAIL": "restart clawfedora-relay-net"}])
def test_an_interrupted_activation_is_undone(host: dict[str, Path], env: dict[str, str]) -> None:
    (host["stubs"] / "sleep").write_text("#!/bin/bash\nkill -TERM $PPID\n")
    # TERM and not INT: a test suite started in the background ignores INT, bash with it.
    if not env:  # interrupted while the Gateway is awaited, once it already trusts the relay
        (host["home"] / "gateway-broken").touch()
    done = _shell(host, f"claw_relay_enable_or_undo {host['runtime']} {host['accounts']}", **env)
    assert done.returncode == (1 if env else 130), done.stderr
    assert "état précédent rétabli" in done.stderr
    assert relay.state(_read(host["runtime"])) == "off" and not _traces(host)


def test_unexpected_authentication_is_left_alone(host: dict[str, Path]) -> None:
    _write(host["runtime"], {"gateway": {"auth": {"mode": "password", "password": "p" * 40}}})
    before = _read(host["runtime"])
    done = _disable(host)
    assert done.returncode != 0 and "inattendue" in done.stderr
    assert _read(host["runtime"]) == before


@pytest.mark.parametrize("args", [
    (), ("activer",), ("enable", "--force"), ("status", "--apply"), ("enable", "--apply", "x"),
    ("passwords", "motdepasse")])
def test_the_script_refuses_unknown_arguments(args: tuple[str, ...]) -> None:
    done = subprocess.run(["bash", str(ROOT / "scripts/linux/28_relay.sh"), *args],
                          capture_output=True, text=True, timeout=30, check=False)
    assert done.returncode == 2 and "Usage: 28_relay.sh" in done.stderr


def test_every_refusal_comes_before_the_first_change() -> None:
    text = (ROOT / "scripts/linux/28_relay.sh").read_text(encoding="utf-8")
    plan = text.index("DRY_RUN=PASS")
    first = text.index("sudo dnf install")
    for check in ("claw_lock_worker", '"$VERSION_ID" == 45', '"$(getenforce)" == Enforcing',
                  "claw_relay_py patch-on"):
        assert plan < text.index(check) < first, check
    assert "setenforce" not in text and "sudo setsebool" in text
    assert not re.search(r"^\s*sudo setsebool", text, re.M)  # shown, never run


def test_uninstall_removes_the_relay_before_the_gateway() -> None:
    text = (ROOT / "scripts/linux/10_uninstall.sh").read_text(encoding="utf-8")
    assert text.index("UNINSTALL_DRY_RUN=PASS") < text.index("claw_relay_disable") < text.index(
        'claw_uninstall_gateway "$STATE_ROOT"')


# ---------------------------------------------------------------- candidate evidence

@pytest.fixture(scope="module")
def check() -> dict[str, Any]:
    sys.path.insert(0, str(ROOT / "scripts/validation"))
    return runpy.run_path(str(ROOT / "scripts/validation/check_native_relay.py"))


@pytest.fixture
def evidence() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(
        (ROOT / "docs/validation/evidence-g05-2026-12-21/relay-report.json").read_text())
    return data


def test_the_evidence_supports_its_verdicts(check: dict[str, Any], evidence: dict[str, Any]
                                            ) -> None:
    assert check["verdicts"](evidence) == evidence["verdicts"]
    assert set(evidence["verdicts"].values()) == {"PASS"} and len(evidence["verdicts"]) == 22
    text = json.dumps(evidence)
    assert "/home/" not in text and "$2a$" not in text


@pytest.mark.parametrize(("path", "value", "verdict"), [
    ("enabled.connections.loopback_forged_admin.hello_scopes", ["operator.admin"],
     "forged_local_requests_refused"),
    ("enabled.connections.daily.hello_scopes", ["operator.admin"], "daily_without_admin"),
    ("enabled.connections.daily_forged.results.config.patch.ok", True,
     "forged_headers_stay_daily"),
    ("enabled.http.without_password", [401, 200], "own_password_required"),
    ("enabled.http.foreign_origin_post", [403, 200], "other_pages_refused"),
    ("enabled.http.api", [200] * 16, "http_apis_closed"),
    ("enabled.http.stop_session", [404, 404, 404], "http_rights_named"),
    ("enabled.http.stop_session", [403, 403, 403], "http_rights_named"),
    ("enabled.http.health", [[200, "live"], [502, ""]], "gateway_reached_through_the_relay"),
    ("enabled.http.health_abuse", [401, 401, 401, 200], "gateway_reached_through_the_relay"),
    ("enabled.gateway_on_link_address", True, "gateway_stays_on_loopback"),
    ("enabled.paired", "autre", "account_approved_once_by_exact_request"),
    ("enabled.browser_quotidien.secret_in_storage", True, "browser_daily_without_admin"),
    ("enabled.browser_admin.external_hosts", ["exemple.invalid"], "browser_admin"),
    ("enabled.devices.paired_with_admin", 2, "no_browser_device_with_admin"),
    # The credential a browser keeps since 2026.12.21 opens nothing without its password.
    ("enabled.credential.admin.signed_in.issued", False,
     "browser_credential_needs_its_own_password"),
    ("enabled.credential.admin.loopback.scopes", ["operator.admin"],
     "browser_credential_needs_its_own_password"),
    ("enabled.credential.admin.other_identity.refusal", None,
     "browser_credential_needs_its_own_password"),
    ("enabled.credential.admin.loopback.refusal", ["UNAVAILABLE", "PROTOCOL_MISMATCH"],
     "browser_credential_needs_its_own_password"),
    ("enabled.credential.admin.loopback_http.status", 404,
     "browser_credential_needs_its_own_password"),
    ("enabled.credential.quotidien.again.scopes", ["operator.admin"],
     "browser_credential_needs_its_own_password"),
    ("after.credential.admin.loopback.scopes", ["operator.admin"],
     "browser_credential_needs_its_own_password"),
    ("after.changed", ["gateway.auth.token", "gateway.bind"], "rollback"),
    ("after.former_password_refused.hello_scopes", ["operator.admin"], "rollback"),
    ("relay_log_without_secret", False, "relay_log_without_secret"),
])
def test_each_verdict_can_fail(check: dict[str, Any], evidence: dict[str, Any], path: str,
                               value: Any, verdict: str) -> None:
    node: Any = evidence
    keys = path.replace("config.patch", "config|patch").split(".")
    for key in keys[:-1]:
        node = node[key.replace("|", ".")]
    assert keys[-1] in node
    node[keys[-1]] = value
    assert check["verdicts"](evidence)[verdict] == "FAIL"
