#!/bin/bash
# G05-T2b (CA-573-03), validation only, synthetic data: run COMMAND as USER in a fresh
# network namespace that holds only loopback and a veth to a second namespace "px",
# where the TEST-ONLY proxy stand-in (native_probe/identity_proxy.py) runs as USER.
# The Gateway may bind the host side (10.77.0.1); only px (10.77.0.2) is its proxy.
# Requires root (namespaces, veth); changes nothing outside the private namespaces.
# usage: sudo run_identity_netns.sh USER COMMAND [ARGS...]
# Passed to COMMAND: HOME, LANG, PATH, NODE_PATH, PLAYWRIGHT_BROWSERS_PATH,
# OPENCLAW_SCHEMA_PARALLEL_PATH and G05_PROXY_CFG (random passwords, mode 0600).
set -Eeuo pipefail
if [[ $# -lt 2 || $EUID -ne 0 ]]; then
  echo "usage: sudo $0 USER COMMAND [ARGS...]" >&2
  exit 2
fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export G05_ID_USER="$1" G05_ID_HERE="$HERE"
shift
# shellcheck disable=SC2016  # expanded by the inner shell, inside the namespaces
exec unshare --net --mount --propagation private -- bash -Eeuo pipefail -c '
work="$(mktemp -d)"; chown "$G05_ID_USER" "$work"; chmod 700 "$work"
cfg="$work/proxy.json"
python3 -I - "$cfg" <<PY
import json, secrets, sys
routes = [{"user": "quotidien", "port": 18790, "password": secrets.token_hex(24)},
          {"user": "admin", "port": 18791, "password": secrets.token_hex(24)}]
with open(sys.argv[1], "w", encoding="utf-8") as handle:
    json.dump({"listen_host": "10.77.0.2", "upstream_host": "10.77.0.1",
               "upstream_port": 18789, "routes": routes}, handle)
PY
chown "$G05_ID_USER" "$cfg"; chmod 600 "$cfg"
ip link set lo up
mkdir -p /run/netns; mount -t tmpfs none /run/netns
ip netns add px
ip link add vh type veth peer name vp
ip link set vp netns px
ip addr add 10.77.0.1/30 dev vh; ip link set vh up
ip netns exec px ip addr add 10.77.0.2/30 dev vp
ip netns exec px ip link set vp up; ip netns exec px ip link set lo up
ip netns exec px setpriv --reuid "$G05_ID_USER" --regid "$G05_ID_USER" --clear-groups \
  --no-new-privs /usr/bin/python3 -I "$G05_ID_HERE/native_probe/identity_proxy.py" "$cfg" \
  > "$work/proxy.log" 2>&1 &
for _ in $(seq 50); do grep -q ready "$work/proxy.log" 2>/dev/null && break; sleep 0.1; done
status=0
setpriv --reuid "$G05_ID_USER" --regid "$G05_ID_USER" --clear-groups --no-new-privs \
  env -i HOME="${HOME:-/nonexistent}" LANG=C.UTF-8 PATH="$PATH" NODE_PATH="${NODE_PATH:-}" \
  PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-}" \
  OPENCLAW_SCHEMA_PARALLEL_PATH="${OPENCLAW_SCHEMA_PARALLEL_PATH:-}" \
  G05_PROXY_CFG="$cfg" "$@" || status=$?
kill %1 2>/dev/null || true
rm -rf "$work"
exit $status' bash "$@"
