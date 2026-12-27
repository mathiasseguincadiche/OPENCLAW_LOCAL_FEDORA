#!/usr/bin/env bash
# G05-T6a : pièces du relais local, partagées par 28_relay.sh et 10_uninstall.sh.
# À charger après lib/runtime.sh. Aucune action au chargement.

CLAW_RELAY_ETC=/etc/clawfedora-relay
CLAW_RELAY_NET=/usr/local/libexec/clawfedora-relay-net
CLAW_RELAY_SYSTEMD=/etc/systemd/system
CLAW_RELAY_UNITS=(clawfedora-relay.service clawfedora-relay-net.service)
CLAW_RELAY_PORTS=(18790 18791)

claw_relay_py() {
  local repo_root python
  repo_root="$(claw_repo_root)" || return $?
  python="$(claw_python)" || return $?
  PYTHONPATH="$repo_root/src${PYTHONPATH:+:$PYTHONPATH}" "$python" -m clawfedora.relay "$@"
}

# The patch holds a secret: it goes through a pipe, never through a file or an argument.
# The Gateway is stopped meanwhile: running, it restarts by itself at the first change of
# authentication and the next patch finds nobody. It is started again even after a failure.
claw_relay_gateway() {
  local runtime="$1" cli action patch failed=0
  shift
  cli="$(claw_openclaw_bin)" || return 2
  claw_require_own_gateway || return 2
  systemctl --user stop openclaw-gateway.service || return 1
  for action in "$@"; do
    { patch="$(claw_relay_py "$action" "$runtime")" &&
      printf '%s' "$patch" | claw_agent_exec "$runtime" "$cli" config patch --stdin >/dev/null; } || {
      failed=1
      break
    }
  done
  systemctl --user start openclaw-gateway.service || failed=1
  return "$failed"
}

# With a relay, OpenClaw wants the CLI of this account approved once as a device; the worker
# and the terminal use it. Our own call names the exact request, and the approval is done
# with the Gateway stopped, the way OpenClaw offers when nobody can approve yet.
claw_relay_pair_cli() {
  local runtime="$1" cli answer request="" _
  cli="$(claw_openclaw_bin)" || return 2
  for _ in {1..30}; do
    answer="$(claw_agent_exec "$runtime" "$cli" gateway call clawfedora.pair --json 2>/dev/null || true)"
    request="$(claw_relay_py pairing <<<"$answer" 2>/dev/null || true)"
    [[ -z "$request" ]] || break
    sleep 2
  done
  case "$request" in
    paired) return 0 ;;
    "") echo "ERREUR: le Gateway ne répond pas après le changement d'authentification" >&2; return 1 ;;
  esac
  systemctl --user stop openclaw-gateway.service || return 1
  claw_agent_exec "$runtime" "$cli" devices approve "$request" --json >/dev/null || return 1
  systemctl --user start openclaw-gateway.service
}

# The CLI finds the credential in the private configuration, as the worker does.
claw_relay_gateway_answers() {
  local runtime="$1" cli _
  cli="$(claw_openclaw_bin)" || return 2
  for _ in {1..30}; do
    if claw_agent_exec "$runtime" "$cli" gateway call health --json >/dev/null 2>&1; then
      return 0
    fi
    sleep 2
  done
  echo "ERREUR: le Gateway ne répond pas après le changement d'authentification" >&2
  return 1
}

# Both addresses answer, and refuse a visitor without a password.
claw_relay_answers() {
  local url code _
  for url in http://10.77.0.2:18790/ http://10.77.0.3:18791/; do
    code=000
    for _ in {1..20}; do
      code="$(curl --noproxy '*' -s -o /dev/null -m 5 -w '%{http_code}' "$url" || true)"
      [[ "$code" == 000 ]] || break
      sleep 0.5
    done
    [[ "$code" == 401 ]] || { echo "ERREUR: $url a répondu $code au lieu de 401" >&2; return 1; }
  done
}

# The way through: Caddy, the private network and the rule. The password page alone would
# answer even if SELinux or the firewall kept Caddy away from the Gateway.
claw_relay_reaches_gateway() {
  local url code _
  for url in http://10.77.0.2:18790/healthz http://10.77.0.3:18791/healthz; do
    for _ in {1..10}; do
      code="$(curl --noproxy '*' -s -o /dev/null -m 5 -w '%{http_code}' "$url" || true)"
      [[ "$code" != 200 ]] || break
      sleep 1
    done
    [[ "$code" == 200 ]] || {
      echo "ERREUR: le relais ne joint pas le Gateway ($url : $code); voir SELinux et le pare-feu" >&2
      return 1
    }
  done
}

claw_relay_install_accounts() {
  local name
  for name in quotidien admin; do
    sudo install -o root -g caddy -m 0640 -- "$1/$name.auth" "$CLAW_RELAY_ETC/$name.auth" || return 1
  done
}

claw_relay_enable() {
  local runtime="$1" accounts="$2" source port unit
  source="$(claw_repo_root)/config/relay" || return 1
  sudo install -d -o root -g caddy -m 0750 "$CLAW_RELAY_ETC" || return 1
  sudo install -d -o root -g root -m 0755 "$(dirname "$CLAW_RELAY_NET")" || return 1
  sudo install -o root -g caddy -m 0640 -- "$source/Caddyfile" "$CLAW_RELAY_ETC/Caddyfile" || return 1
  claw_relay_install_accounts "$accounts" || return 1
  sudo install -o root -g root -m 0755 -- "$source/relay-net.sh" "$CLAW_RELAY_NET" || return 1
  for unit in "${CLAW_RELAY_UNITS[@]}"; do
    sudo install -o root -g root -m 0644 -- "$source/$unit" "$CLAW_RELAY_SYSTEMD/$unit" || return 1
  done
  sudo restorecon -R "$CLAW_RELAY_ETC" "$CLAW_RELAY_NET" "$CLAW_RELAY_SYSTEMD"/clawfedora-relay*.service || return 1
  for port in "${CLAW_RELAY_PORTS[@]}"; do
    claw_relay_port_labelled "$port" ||
      sudo semanage port -a -t http_port_t -p tcp "$port" || return 1
  done
  sudo systemctl daemon-reload || return 1
  # The relay first: until the Gateway trusts it, it opens nothing.
  sudo systemctl enable clawfedora-relay.service || return 1
  sudo systemctl restart clawfedora-relay-net.service clawfedora-relay.service || return 1
  claw_relay_answers || return 1
  claw_relay_gateway "$runtime" patch-on patch-password || return 1
  claw_relay_pair_cli "$runtime" || return 1
  claw_relay_gateway_answers "$runtime" || return 1
  claw_relay_reaches_gateway || return 1
  [[ "$(claw_relay_py state "$runtime")" == on ]]
}

# A failure or an interruption (Ctrl+C, closed terminal) brings the former state back.
claw_relay_enable_or_undo() {
  local undo
  printf -v undo 'claw_relay_undo %q; exit 130' "$1"
  # shellcheck disable=SC2064  # the path is written now
  trap "$undo" INT TERM HUP
  if claw_relay_enable "$1" "$2"; then
    trap - INT TERM HUP
    return 0
  fi
  claw_relay_undo "$1"
  return 1
}

claw_relay_undo() {
  trap '' INT TERM HUP
  echo "Activation impossible ou interrompue : retour à l'état précédent" >&2
  if claw_relay_disable "$1"; then
    echo "RELAY_RESULT=FAIL état précédent rétabli" >&2
  else
    echo "RELAY_RESULT=FAIL retour arrière incomplet; relancer : 28_relay.sh disable --apply" >&2
  fi
}

# Label added by us (semanage lists local additions with -C).
claw_relay_port_labelled() {
  local labels
  labels="$(sudo semanage port -l -C)" || return 1
  awk -v port="$1" '$1 == "http_port_t" && $2 == "tcp" {
    for (i = 3; i <= NF; i++) { sub(/,$/, "", $i); if ($i == port) found = 1 }
  } END { exit !found }' <<<"$labels"
}

claw_relay_present() {
  [[ -e "$CLAW_RELAY_ETC" || -e "$CLAW_RELAY_NET" ||
     -e "$CLAW_RELAY_SYSTEMD/clawfedora-relay.service" ||
     -e "$CLAW_RELAY_SYSTEMD/clawfedora-relay-net.service" ]]
}

# Services, network, labels and files. No data here; the Caddy package stays.
claw_relay_remove() {
  local port unit failed=0
  claw_relay_present || return 0
  for unit in "${CLAW_RELAY_UNITS[@]}"; do
    [[ -e "$CLAW_RELAY_SYSTEMD/$unit" ]] || continue
    sudo systemctl stop "$unit" || failed=1
    [[ "$unit" == clawfedora-relay-net.service ]] || sudo systemctl disable "$unit" || failed=1
  done
  # Never remove the rules' definition while a service may still be running.
  ((failed == 0)) || return 1
  for port in "${CLAW_RELAY_PORTS[@]}"; do
    if claw_relay_port_labelled "$port"; then
      sudo semanage port -d -t http_port_t -p tcp "$port" || failed=1
    fi
  done
  for unit in "${CLAW_RELAY_UNITS[@]}"; do
    sudo rm -f -- "$CLAW_RELAY_SYSTEMD/$unit" || failed=1
  done
  sudo rm -f -- "$CLAW_RELAY_NET" "$CLAW_RELAY_ETC/Caddyfile" \
    "$CLAW_RELAY_ETC/quotidien.auth" "$CLAW_RELAY_ETC/admin.auth" || failed=1
  if sudo test -d "$CLAW_RELAY_ETC"; then
    sudo rmdir -- "$CLAW_RELAY_ETC" || failed=1
  fi
  sudo systemctl daemon-reload || failed=1
  return "$failed"
}

# The Gateway leaves the relay first; the relay is removed even if that failed, because a
# relay without its Gateway opens nothing. Safe to run again. A Gateway of another
# installation is never stopped for it: refused, the relay stays as it was.
claw_relay_disable() {
  local runtime="$1" state failed=0
  claw_require_own_gateway || return 2
  if [[ -e "$runtime/state/openclaw/openclaw.json" ]]; then
    state="$(claw_relay_py state "$runtime")" || state=unreadable
  else
    state=off  # no configuration left: nothing to put back
  fi
  if [[ "$state" == on || "$state" == partial ]]; then
    { claw_relay_gateway "$runtime" patch-off && claw_relay_gateway_answers "$runtime"; } || failed=1
  elif [[ "$state" != off ]]; then
    echo "ERREUR: authentification du Gateway inattendue; elle n'a pas été changée" >&2
    failed=1
  fi
  claw_relay_remove || failed=1
  return "$failed"
}
