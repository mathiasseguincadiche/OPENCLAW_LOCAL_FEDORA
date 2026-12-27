#!/usr/bin/env bash
# Rôle       : bibliothèque commune (chemins, stockage /data, versions épinglées, verrou worker).
# Usage      : `source` depuis les scripts ; ne pas l'exécuter directement.
# Effets     : définit des fonctions claw_* ; aucune modification au chargement.
set -Eeuo pipefail

# Node.js for OpenClaw. Fedora 45's default `nodejs` is Node 22, refused by OpenClaw's
# engine; nodejs24 (24.22.3) is accepted. The -bin packages provide plain `node`/`npm`.
# Single source for 00_bootstrap.sh and the Fedora 45 CI job.
# shellcheck disable=SC2034
CLAW_NODE_PACKAGES=(nodejs24 nodejs24-npm nodejs24-bin nodejs24-npm-bin)

claw_repo_root() {
  cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd -P
}

# Use the system standard library even before the managed venv exists.
claw_storage() {
  local python repo_root
  python="$(command -v python3 2>/dev/null)" || {
    echo "ERREUR: python3 requis pour vérifier le stockage." >&2; return 127;
  }
  repo_root="$(claw_repo_root)" || return $?
  "$python" -I -S "$repo_root/src/clawfedora/storage.py" "$@"
}

claw_runtime_root() { claw_storage root; }

# Audit A13: a Live USB session is temporary (packages, accounts and services vanish at
# reboot) while /data would keep a runtime pointing at them. Detected from dracut options,
# as in live_usb_preflight.py. CLAW_PROC_CMDLINE exists for tests only.
claw_is_live_session() {
  local cmdline
  cmdline="$(cat -- "${CLAW_PROC_CMDLINE:-/proc/cmdline}" 2>/dev/null || true)"
  [[ " $cmdline " == *" rd.live.image "* || " $cmdline " == *" root=live:"* ]]
}
claw_mountpoint() { claw_storage mount; }

claw_extract_openclaw_version() {
  local output="${1:-}"
  if [[ "$output" =~ (^|[^0-9])([0-9]{4}\.[0-9]+\.[0-9]+)([^0-9.]|$) ]]; then
    printf '%s\n' "${BASH_REMATCH[2]}"
    return 0
  fi
  return 1
}

claw_extract_ollama_version() {
  local output="${1:-}"
  if [[ "$output" =~ (^|[^0-9.])([0-9]+\.[0-9]+\.[0-9]+)([^0-9.]|$) ]]; then
    printf '%s\n' "${BASH_REMATCH[2]}"
    return 0
  fi
  return 1
}

claw_python() {
  local runtime_root repo_root system_python
  runtime_root="$(claw_runtime_root)" || return $?
  repo_root="$(claw_repo_root)" || return $?

  if [[ -x "$runtime_root/runtime/venv/bin/python" ]]; then
    printf '%s\n' "$runtime_root/runtime/venv/bin/python"
    return 0
  fi
  if [[ -x "$repo_root/.venv/bin/python" ]]; then
    printf '%s\n' "$repo_root/.venv/bin/python"
    return 0
  fi
  if system_python="$(command -v python3 2>/dev/null)" && [[ -n "$system_python" ]]; then
    printf '%s\n' "$system_python"
    return 0
  fi

  echo "ERREUR: aucun Python géré ni python3 système disponible." >&2
  return 127
}

claw_openclaw_state() {
  local runtime_root
  runtime_root="$(claw_runtime_root)" || return $?
  printf '%s/state/openclaw\n' "$runtime_root"
}

# The CLI installed by 15_verified_installer.sh, found even from a fresh terminal whose PATH
# never received ~/.openclaw/bin. Managed locations win over whatever the PATH inherited.
claw_openclaw_bin() {
  local candidate
  for candidate in "$HOME/.openclaw/bin/openclaw" "$HOME/.local/bin/openclaw"; do
    if [[ -x "$candidate" && ! -d "$candidate" ]]; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done
  command -v openclaw 2>/dev/null || return 1
}

# Run the pinned CLI/SDK with exactly the same environment boundary as the worker.
# Runtime and command are explicit; the Python launcher is stdlib-only (G02-1).
claw_agent_exec() {
  local repo_root
  repo_root="$(claw_repo_root)" || return $?
  python3 -I -S "$repo_root/src/clawfedora/agent_environment.py" "$@"
}

# Migrate only the exact file capability granted by the old managed profile.
# Callers supply a canonical, system-installed Ollama binary (never a PATH alias
# or a user-controlled file). Unexpected capabilities belong to the operator.
# Empty output means no file capability; the only supported legacy value is exact.
claw_ollama_read_capability() {
  local binary="$1" caps
  caps="$(getcap -n "$binary" 2>&1)" || return 2
  if [[ -n "$caps" && "$caps" != "$binary cap_perfmon=ep" ]]; then
    echo "ERREUR: capacités de fichier Ollama non gérées sur $binary; vérifier avec getcap" >&2
    return 2
  fi
  printf '%s' "$caps"
}

claw_ollama_revoke_legacy_capability() {
  local binary="$1" caps
  caps="$(claw_ollama_read_capability "$binary")" || return 2
  [[ -n "$caps" ]] || return 0
  sudo setcap -r "$binary" || return 2
  caps="$(claw_ollama_read_capability "$binary")" || return 2
  [[ -z "$caps" ]] || {
    echo "ERREUR: anciennes capacités Ollama toujours présentes sur $binary" >&2
    return 2
  }
}

# Check the actual unit, not the exit status of a unit-file listing.
claw_ollama_require_unit() {
  local state
  state="$(systemctl show ollama.service -p LoadState --value)" || return 2
  [[ "$state" == loaded ]]
}

# The storage guard already rejects linked ancestors and sensitive directories.
# Resolve again before service preparation; ProtectHome and PrivateTmp hide
# these locations even if they contain an otherwise valid dedicated mount.
claw_ollama_check_model_path() {
  local models
  models="$(realpath -m -- "$1/models/ollama")" || return 2
  case "$models/" in
    /home/*|/root/*|/run/user/*|/tmp/*|/var/tmp/*)
      echo "ERREUR: modèles Ollama incompatibles avec ProtectHome/PrivateTmp: $models; utiliser /data ou un montage dédié accessible" >&2
      return 2 ;;
  esac
}

# Up to 15 probes (<= 2 s each, 1 s apart); bypass inherited curlrc/proxies
# and do not follow redirects. An active unit alone is not API readiness.
claw_ollama_wait_ready() {
  local attempt status
  for ((attempt=1; attempt<=15; attempt++)); do
    if status="$(curl --disable --noproxy '*' --proto '=http' --silent \
        --connect-timeout 1 --max-time 2 --output /dev/null --write-out '%{http_code}' \
        http://127.0.0.1:11434/api/version)" &&
       [[ "$status" == 200 ]] && systemctl is-active --quiet ollama.service; then
      return 0
    fi
    if ((attempt < 15)); then sleep 1 || return 2; fi
  done
  echo "ERREUR: Ollama indisponible sur /api/version après redémarrage (délai expiré)" >&2
  return 2
}

# Transaction limited to the managed drop-in, legacy capability and service
# running state. The caller has already checked the binary and prepared models
# and traversal ACLs; those non-destructive storage changes are retained.
# The drop-in path is a fixed system path in production; tests use a fixture.
claw_ollama_apply_profile() (
  local binary="$1" runtime="$2" drop_in="$3" previous_caps previous_state backup
  local rollback_failed=0 had_drop_in=0 committed=0 armed=0 current_caps stopped=0
  previous_caps="$(claw_ollama_read_capability "$binary")" || exit 2
  previous_state="$(systemctl show ollama.service -p ActiveState --value)" || exit 2
  case "$previous_state" in
    active|inactive) ;;
    *) echo "ERREUR: état Ollama non stable ($previous_state); résoudre avant configuration" >&2
       exit 2 ;;
  esac
  if [[ -L "$drop_in" || ( -e "$drop_in" && ! -f "$drop_in" ) ]]; then
    echo "ERREUR: drop-in Ollama non régulier: $drop_in" >&2
    exit 2
  fi
  if [[ -f "$drop_in" ]]; then had_drop_in=1; fi
  # Root-owned private staging on the same filesystem for atomic replacement.
  backup="$(sudo mktemp -d -- "$(dirname -- "$drop_in")/.claw-ollama.XXXXXXXX")" || exit 2
  # Invoked indirectly by the EXIT trap below, including on failure and signals.
  # The transaction tests exercise the trap rather than calling this function.
  # shellcheck disable=SC2329
  rollback() {
    local rc=$? stop_state=""
    # Keep the interruption status (130/143); any other failure is reported as 2.
    ((rc == 130 || rc == 143)) || rc=2
    # A repeated Ctrl-C/SIGTERM must not abandon a half-restored service. Ignored
    # signals are inherited by sudo/systemctl/curl; the wait stays bounded.
    trap - EXIT
    trap '' INT TERM
    if ((armed && ! committed)); then
      echo "ERREUR: configuration Ollama refusée; retour arrière" >&2
      if sudo systemctl stop ollama.service; then
        stop_state="$(systemctl show ollama.service -p ActiveState --value)" || stop_state=""
        # systemd keeps a failed start in "failed" after stop; clear only that
        # marker, then require a confirmed inactive unit as before.
        if [[ "$stop_state" == failed ]] && sudo systemctl reset-failed ollama.service; then
          stop_state="$(systemctl show ollama.service -p ActiveState --value)" || stop_state=""
        fi
      fi
      if [[ "$stop_state" == inactive ]]; then
        stopped=1
      else
        rollback_failed=1
      fi
      if ((had_drop_in)); then
        sudo cp -a -- "$backup/previous.conf" "$backup/restore.conf" &&
          sudo mv -T -- "$backup/restore.conf" "$drop_in" || rollback_failed=1
      else
        sudo rm -f -- "$drop_in" || rollback_failed=1
      fi
      if current_caps="$(claw_ollama_read_capability "$binary")"; then
        if [[ -n "$previous_caps" && -z "$current_caps" ]]; then
          # Never reintroduce a legacy global capability with an unconfirmed stop.
          if ((stopped)); then
            sudo setcap cap_perfmon+ep "$binary" || rollback_failed=1
          else
            rollback_failed=1
          fi
        fi
        current_caps="$(claw_ollama_read_capability "$binary")" || rollback_failed=1
        [[ "$current_caps" == "$previous_caps" ]] || rollback_failed=1
      else
        rollback_failed=1
      fi
      sudo systemctl daemon-reload || rollback_failed=1
      if [[ "$previous_state" == active ]] && ((rollback_failed == 0)); then
        sudo systemctl restart ollama.service &&
          claw_ollama_wait_ready || rollback_failed=1
      fi
      [[ "$(systemctl show ollama.service -p ActiveState --value)" == "$previous_state" ]] ||
        rollback_failed=1
      if ((rollback_failed)); then
        echo "ERREUR: retour arrière Ollama incomplet; sauvegarde conservée: $backup" >&2
        exit "$rc"
      fi
      echo "OLLAMA_ROLLBACK=PASS (configuration et état actif/arrêté restaurés)" >&2
    fi
    sudo rm -rf -- "$backup" || echo "AVERTISSEMENT: sauvegarde à nettoyer: $backup" >&2
    if ((committed)); then exit 0; fi
    exit "$rc"
  }
  trap rollback EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  if ((had_drop_in)); then sudo cp -a -- "$drop_in" "$backup/previous.conf" || exit 2; fi
  sudo tee "$backup/new.conf" >/dev/null || exit 2
  sudo chmod 0644 "$backup/new.conf" || exit 2
  armed=1
  claw_ollama_revoke_legacy_capability "$binary" || exit 2
  sudo mv -T -- "$backup/new.conf" "$drop_in" || exit 2
  sudo restorecon "$drop_in" || exit 2
  sudo systemctl daemon-reload || exit 2
  claw_ollama_verify_service_hardening "$runtime" || exit 2
  sudo systemctl restart ollama.service || exit 2
  claw_ollama_wait_ready || exit 2
  committed=1
)

# Shared, rendered systemd fragment; model storage remains on the validated mount.
claw_ollama_service_hardening() {
  local runtime="$1"
  cat <<EOF
# CAP_PERFMON is available to this service and its runners, not ordinary CLI users.
CapabilityBoundingSet=
CapabilityBoundingSet=CAP_PERFMON
AmbientCapabilities=
AmbientCapabilities=CAP_PERFMON
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=
ReadWritePaths="/usr/share/ollama" "$runtime/models/ollama"
# Do not hide /dev/dri: Vulkan requires the actual GPU render devices.
EOF
}

# Check the loaded properties (including any subsequent drop-ins) before restart.
# This is not a GPU or process-capability measurement on the target hardware.
claw_ollama_verify_service_hardening() {
  local runtime="$1" property actual
  for property in 'CapabilityBoundingSet=cap_perfmon' 'AmbientCapabilities=cap_perfmon' \
                  'User=ollama' 'NoNewPrivileges=yes' 'ProtectSystem=strict' \
                  'ProtectHome=yes' 'PrivateTmp=yes' 'PrivateDevices=no'; do
    actual="$(systemctl show ollama.service -p "${property%%=*}")" || return 2
    [[ "$actual" == "$property" ]] || {
      echo "ERREUR: durcissement Ollama non effectif: ${property%%=*}" >&2; return 2;
    }
  done
  actual="$(systemctl show ollama.service -p ReadWritePaths --value)" || return 2
  [[ "$actual" == "/usr/share/ollama $runtime/models/ollama" ||
     "$actual" == "$runtime/models/ollama /usr/share/ollama" ]] || {
    echo "ERREUR: périmètre d'écriture Ollama divergent (ReadWritePaths)" >&2; return 2;
  }
}

# Retire only named managed units; leave their definitions and data available for recovery.
claw_retire_units() {
  local unit load active
  for unit in "$@"; do
    if ! load="$(systemctl --user show -p LoadState --value "$unit")"; then
      [[ "$load" == not-found ]] && continue
      return 2
    fi
    [[ "$load" != not-found ]] || continue
    systemctl --user disable --now "$unit" || return 2
    active="$(systemctl --user show -p ActiveState --value "$unit")" || return 2
    case "$active" in
      inactive|failed) ;;
      *) echo "ERREUR: arrêt de $unit non confirmé ($active)" >&2; return 2 ;;
    esac
  done
}

claw_retire_webui() {
  claw_retire_units clawfedora-webui.service clawfedora-webui-bridge.service clawfedora-speech.service
}

# Something still accepts connections on the loopback gateway port.
claw_port_listening() {
  (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null
}

# G05-T6b: the interface used every day ("atelier" or "native"); fails on an altered choice.
claw_daily_py() {
  local repo_root python
  repo_root="$(claw_repo_root)" || return $?
  python="$(claw_python)" || return $?
  PYTHONPATH="$repo_root/src${PYTHONPATH:+:$PYTHONPATH}" "$python" -m clawfedora.daily_surface "$@"
}
claw_atelier_launcher() {
  mkdir -p "$HOME/.local/share/applications" || return 1
  cat > "$HOME/.local/share/applications/clawfedora-atelier.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=Atelier IA Fedora
Comment=Discussions, agents, projets et outils locaux
Exec=xdg-open http://127.0.0.1:18890
Icon=applications-development
Terminal=false
Categories=Development;
DESKTOP
}
# OpenClaw installs, stops or removes its own service only when its state is in ~/.openclaw;
# ours is on the data disk, so it refuses. ClawFedora owns the unit, as OpenClaw documents
# for a custom installation. Alone, this unit starts nothing: the command, the environment
# and the guards all come from openclaw-daily.conf (11_daily_profile.sh configure-gateway).
CLAW_GATEWAY_HEADER="# Géré par ClawFedora (11_daily_profile.sh)"
claw_gateway_unit_managed() {
  [[ -f "$1" && ! -L "$1" && "$(head -n1 -- "$1")" == "$CLAW_GATEWAY_HEADER" ]]
}
claw_gateway_unit() {
  cat <<EOF
$CLAW_GATEWAY_HEADER
[Unit]
Description=OpenClaw Gateway (ClawFedora)
StartLimitBurst=10
StartLimitIntervalSec=300
[Service]
ExecStart=/usr/bin/false
Restart=always
RestartSec=5
RestartPreventExitStatus=78
TimeoutStopSec=330
SuccessExitStatus=0 143
OOMPolicy=continue
KillMode=mixed
Delegate=yes
DelegateSubgroup=gateway
[Install]
WantedBy=default.target
EOF
}

# managed | absent | foreign | unknown. Reads only. systemd says which file it uses: another
# installation may define the same service outside this account's folder.
claw_gateway_owner() {
  local own="$HOME/.config/systemd/user/openclaw-gateway.service" answer used
  answer="$(systemctl --user show -p LoadState -p FragmentPath openclaw-gateway.service 2>/dev/null)" ||
    { echo unknown; return 0; }
  used="$(sed -n 's/^FragmentPath=//p' <<<"$answer")"
  if [[ -e "$own" || -L "$own" ]]; then
    if claw_gateway_unit_managed "$own" && [[ -z "$used" || "$used" -ef "$own" ]]; then
      echo managed
    else
      echo foreign
    fi
  elif grep -qx 'LoadState=not-found' <<<"$answer"; then
    echo absent
  else
    echo foreign
  fi
}
# Call it before the first effect of any command that stops, starts or changes the Gateway.
claw_require_own_gateway() {
  case "$(claw_gateway_owner)" in
    managed|absent) return 0 ;;
    unknown)
      echo "ERREUR: systemd ne répond pas pour ce compte; impossible de savoir à qui est le service openclaw-gateway. Rien n'a été changé" >&2 ;;
    *)
      echo "ERREUR: le service openclaw-gateway de ce compte n'a pas été écrit par ClawFedora. Rien n'a été changé" >&2
      echo "  Le voir : systemctl --user cat openclaw-gateway.service" >&2
      echo "  Que faire : docs/fiches/09-entretenir.md, « Un autre service OpenClaw existe déjà »" >&2 ;;
  esac
  return 2
}

# Stop the managed OpenClaw Gateway, PROVE it is stopped, then remove its service definition.
# A service of another installation is refused before anything: not stopped, not disabled.
# Returns 2 before any removal when the stop cannot be confirmed, so callers must not delete
# anything after a failure.
claw_gateway_can_be_uninstalled() {
  claw_require_own_gateway || return 2
  if [[ "$(claw_gateway_owner)" == absent ]] && claw_port_listening "$1"; then
    echo "ERREUR: port $1 actif sans service OpenClaw géré; arrêt non confirmé. Rien n'a été changé" >&2
    return 2
  fi
}
# Usage: claw_uninstall_gateway STATE_DIR [PORT]   (port: config/platform.yaml default_port)
claw_uninstall_gateway() {
  local state_dir="$1" port="${2:-18789}" unit="openclaw-gateway.service"
  local waited=0
  local wait_limit="${CLAW_GATEWAY_STOP_WAIT:-10}"
  local units="$HOME/.config/systemd/user"
  local drop_in="$units/$unit.d/openclaw-daily.conf"
  [[ "$state_dir" == /*/state/openclaw ]] || {
    echo "ERREUR: état Gateway absolu géré requis; aucune action" >&2
    return 2
  }
  claw_gateway_can_be_uninstalled "$port" || return 2
  if [[ "$(claw_gateway_owner)" == absent ]]; then
    echo "GATEWAY_STOP=ABSENT aucun service OpenClaw géré"
    return 0
  fi
  systemctl --user stop "$unit" || {
    echo "ERREUR: arrêt de $unit refusé par systemd; rien n'a été supprimé" >&2
    return 2
  }
  if systemctl --user is-active --quiet "$unit"; then
    echo "ERREUR: $unit encore actif; rien n'a été supprimé" >&2
    return 2
  fi
  while claw_port_listening "$port"; do
    if ((waited >= wait_limit * 2)); then
      echo "ERREUR: le port $port répond encore après l'arrêt; rien n'a été supprimé" >&2
      return 2
    fi
    sleep 0.5
    waited=$((waited + 1))
  done
  echo "GATEWAY_STOP=CONFIRMED"
  systemctl --user disable "$unit" || {
    echo "ERREUR: définition du Gateway non retirée; service arrêté, données intactes" >&2
    return 2
  }
  rm -f -- "$units/$unit"
  if [[ -f "$drop_in" && ! -L "$drop_in" ]]; then
    rm -f -- "$drop_in"
    rmdir -- "$(dirname -- "$drop_in")" 2>/dev/null || true
  fi
  systemctl --user daemon-reload || true
  echo "GATEWAY_UNINSTALL=PASS"
}

claw_pin() {
  local section="$1" key="$2" repo_root python
  repo_root="$(claw_repo_root)" || return $?
  python="$(claw_python)" || return $?
  # Runs before bootstrap: parse only the contract's quoted scalar pins with stdlib.
  "$python" -I -S - "$repo_root/config/runtime_versions.yaml" "$section" "$key" <<'PY'
import re, sys
from pathlib import Path
section, key = sys.argv[2:]
text = Path(sys.argv[1]).read_text(encoding="utf-8")
block = re.search(r"(?m)^" + re.escape(section) + r":\n((?:[ \t].*\n|\n)*)", text)
if block is None:
    raise SystemExit("Section de version absente: " + section)
match = re.search(r'(?m)^  ' + re.escape(key) + r': "([^"\n]+)"(?:[ \t]*(?:#.*)?)$', block[1])
if match is None:
    raise SystemExit("Version scalaire citée absente: " + section + "." + key)
print(match[1])
PY
}

claw_lock_worker() {
  local runtime_root lock_path expected_identity inherited_identity previous_umask
  runtime_root="$(claw_runtime_root)" || return $?
  claw_require_storage "$runtime_root" || return $?
  lock_path="$runtime_root/state/worker.lock"
  [[ -f "$runtime_root/.openclaw-fedora-runtime" ]] || { echo "ERREUR: runtime géré requis" >&2; return 2; }
  [[ ! -L "$runtime_root" && ! -L "$runtime_root/state" && ! -L "$lock_path" ]] || { echo "ERREUR: verrou lié interdit" >&2; return 2; }
  (umask 077; mkdir -p "$runtime_root/state")
  [[ ! -e "$lock_path" || -f "$lock_path" ]] || { echo "ERREUR: verrou non régulier" >&2; return 2; }
  expected_identity="$(stat -Lc '%d:%i' "$lock_path" 2>/dev/null || true)"
  inherited_identity="$(stat -Lc '%d:%i' "/proc/$$/fd/9" 2>/dev/null || true)"
  # A migration passes the already-locked descriptor to child installers.
  # flock on that same open description verifies/reuses ownership without deadlock.
  if [[ -z "$expected_identity" || "$expected_identity" != "$inherited_identity" ]]; then
    previous_umask="$(umask)"
    umask 077
    exec 9<>"$lock_path"
    umask "$previous_umask"
  fi
  flock -n 9 || { echo "ERREUR: worker actif (tâche ou discussion active); attendre sa fin avant la maintenance" >&2; return 2; }
  chmod 0600 "$lock_path"
  # G05-T2a (CA-572-01): an admitted OpenClaw run without an attested end leaves its
  # record; maintenance and the gaming profile wait for the operator's recovery.
  if compgen -G "$runtime_root/state/admission/inflight-*.json" >/dev/null; then
    echo "ERREUR: fin de tour OpenClaw incertaine; arrêter le Gateway, attendre qu'Ollama n'ait plus de modèle chargé, puis ./menu.sh --action uncertain-recover --apply" >&2
    return 2
  fi
}

# The guard covers every explicit root, not only the preferred path.
claw_require_storage() {
  local runtime_root="${1:-}"
  if [[ -z "$runtime_root" ]]; then
    runtime_root="$(claw_runtime_root)" || return $?
  fi
  claw_storage check --runtime-root "$runtime_root"
}

