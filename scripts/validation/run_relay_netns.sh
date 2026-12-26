#!/bin/bash
# G05-T6a, validation only, synthetic data: run COMMAND as USER in a fresh network and
# mount namespace where the production relay runs: config/relay/relay-net.sh as root, then
# the given Caddy binary as USER, with config/relay/Caddyfile and random passwords hashed
# by clawfedora.relay. Requires root; changes nothing outside the private namespaces.
# Not covered here: systemd units, SELinux, firewalld and Fedora's own Caddy package.
# usage: sudo run_relay_netns.sh USER CADDY PYTHON COMMAND [ARGS...]
set -Eeuo pipefail
if [[ $# -lt 4 || $EUID -ne 0 ]]; then
  echo "usage: sudo $0 USER CADDY PYTHON COMMAND [ARGS...]" >&2
  exit 2
fi
export G05_ID_USER="$1" G05_CADDY="$2" G05_PYTHON="$3"
G05_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export G05_ROOT
shift 3
# shellcheck disable=SC2016  # expanded by the inner shell, inside the namespaces
exec unshare --net --mount --propagation private -- bash -Eeuo pipefail -c '
work="$(mktemp -d)"; chmod 700 "$work"
trap "kill %1 2>/dev/null || true; rm -rf \"$work\"" EXIT
mkdir -p /run/netns; mount -t tmpfs none /run/netns
ip link set lo up
PYTHONPATH="$G05_ROOT/src" "$G05_PYTHON" - "$work" "$G05_CADDY" <<PY
import json, secrets, sys
from pathlib import Path
from clawfedora.relay import write_accounts
work = Path(sys.argv[1])
daily, admin = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
answers = iter((daily, daily, admin, admin))
write_accounts(work, sys.argv[2], ask=lambda _prompt: next(answers))
(work / "passwords.json").write_text(json.dumps({"quotidien": daily, "admin": admin}))
(work / "passwords.json").chmod(0o600)
PY
install -m 0600 "$G05_ROOT/config/relay/Caddyfile" "$work/Caddyfile"
chown -R "$G05_ID_USER" "$work"
"$G05_ROOT/config/relay/relay-net.sh" up
ip netns exec clawrelay setpriv --reuid "$G05_ID_USER" --regid "$G05_ID_USER" --clear-groups \
  --no-new-privs --bounding-set=-all env -i HOME="$work" "$G05_CADDY" run --adapter caddyfile \
  --config "$work/Caddyfile" > "$work/caddy.log" 2>&1 &
for _ in $(seq 100); do
  (exec 3<>/dev/tcp/10.77.0.2/18790) 2>/dev/null && break
  sleep 0.1
done
status=0
setpriv --reuid "$G05_ID_USER" --regid "$G05_ID_USER" --clear-groups --no-new-privs \
  env -i HOME="${HOME:-/nonexistent}" LANG=C.UTF-8 PATH="$PATH" NODE_PATH="${NODE_PATH:-}" \
  PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-}" \
  OPENCLAW_SCHEMA_PARALLEL_PATH="${OPENCLAW_SCHEMA_PARALLEL_PATH:-}" \
  G05_RELAY_PASSWORDS="$work/passwords.json" G05_RELAY_LOG="$work/caddy.log" "$@" || status=$?
exit $status' bash "$@"
