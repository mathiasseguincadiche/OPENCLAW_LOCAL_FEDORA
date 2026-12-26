#!/usr/bin/env bash
# Rôle       : Gérer le profil quotidien : configuration Ollama/Gateway, mode jeux (libère le GPU) et reprise.
# Usage      : 11_daily_profile.sh status|configure-ollama|configure-gateway|gaming|daily [--apply]
# Effets     : sans --apply : DRY_RUN seulement. gaming arrête Gateway et Ollama ; daily les relance ; configure-ollama modifie l'unité systemd d'Ollama (sudo).
# Prérequis  : gaming refusé si une génération est en cours.
# Appelé par : ./menu.sh --action gaming | daily
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=scripts/linux/lib/runtime.sh
source "$SCRIPT_DIR/lib/runtime.sh"
ACTION="${1:-status}"
shift || true
APPLY=0
[[ "${1:-}" != "--apply" ]] || APPLY=1
RUNTIME_ROOT="$(claw_runtime_root)"
STATE_ROOT="$(claw_openclaw_state)"
PYTHON="$(claw_python)"
case "$ACTION" in
  status|configure-ollama|configure-gateway|gaming|daily) ;;
  *) echo "Usage: 11_daily_profile.sh status|configure-ollama|configure-gateway|gaming|daily [--apply]" >&2; exit 2 ;;
esac
if [[ "$ACTION" == "status" ]]; then
  [[ ! -e "$RUNTIME_ROOT/state/gaming-mode" ]] && echo "PROFILE=daily" || echo "PROFILE=gaming"
  exit 0
fi
printf 'DAILY_PROFILE_PLAN action=%s root=%s one_model=1 parallel=1 queue=4 context=contract\n' "$ACTION" "$RUNTIME_ROOT"
((APPLY == 1)) || { echo "DRY_RUN=PASS"; exit 0; }
if [[ "$ACTION" == configure-gateway || "$ACTION" == daily ]]; then
  python3 -I "$(claw_repo_root)/scripts/validation/check_runtime_quarantine.py" --installed
fi
claw_require_storage "$RUNTIME_ROOT"
[[ -f "$RUNTIME_ROOT/.openclaw-fedora-runtime" ]] || { echo "ERREUR: runtime non géré" >&2; exit 2; }
claw_lock_worker
case "$ACTION" in
  configure-ollama)
    claw_ollama_check_model_path "$RUNTIME_ROOT"
    claw_ollama_require_unit || { echo "ERREUR: unité ollama.service absente ou non chargée" >&2; exit 2; }
    # Match the B580 in Vulkan enumeration instead of assuming device zero.
    GPU_INDEX="$(vulkaninfo --summary | "$PYTHON" -c '
import re,sys
text=sys.stdin.read()
blocks=re.split(r"GPU(\d+):", text)
indices=[blocks[i] for i in range(1,len(blocks),2) if "B580" in blocks[i+1] and "Intel" in blocks[i+1]]
if len(indices)!=1: raise SystemExit("B580 Vulkan unique non observée")
print(indices[0])
')"
    # Same context as the OpenClaw agents: a different value makes Ollama reload the model.
    CONTEXT_TOKENS="$(PYTHONPATH="$(claw_repo_root)/src${PYTHONPATH:+:$PYTHONPATH}" "$PYTHON" -c '
import sys
from pathlib import Path
from clawfedora.core_config import daily_limits
print(daily_limits(Path(sys.argv[1]))["context_tokens"])
' "$(claw_repo_root)")"
    [[ "$CONTEXT_TOKENS" =~ ^[0-9]+$ ]] || { echo "ERREUR: contexte quotidien illisible" >&2; exit 2; }
    # KV quantization is opt-in only: Vulkan/B580 support must be proven first.
    KV_TYPE="${CLAWFEDORA_KV_CACHE_TYPE:-f16}"
    KV_ENV='Environment="OLLAMA_KV_CACHE_TYPE=f16"'
    FLASH_ENV='Environment="OLLAMA_FLASH_ATTENTION=0"'
    case "$KV_TYPE" in
      f16) ;;
      q8_0)
        KV_ENV='Environment="OLLAMA_KV_CACHE_TYPE=q8_0"'
        FLASH_ENV='Environment="OLLAMA_FLASH_ATTENTION=1"'
        ;;
      *) echo "ERREUR: cache KV attendu f16 ou q8_0" >&2; exit 2 ;;
    esac
    # The Ollama *service account* also needs access to /dev/dri/renderD*.
    # Session group changes for TARGET_USER do not grant GPU access to ollama.
    # Restrict this capability to the managed systemd service (no permanent
    # modification of the system account's supplementary groups).
    for gpu_group in render video; do
      getent group "$gpu_group" >/dev/null || {
        echo "ERREUR: groupe GPU Fedora absent: $gpu_group" >&2
        exit 2
      }
    done
    # The managed service uses the dedicated account and the official install paths.
    # Refuse an incompatible custom layout instead of blindly changing another unit
    # or applying a privileged operation to a binary selected by an arbitrary PATH.
    OLLAMA_BIN="$(readlink -f "$(command -v ollama)")"
    case "$OLLAMA_BIN" in
      /usr/local/bin/ollama|/usr/bin/ollama) ;;
      *) echo "ERREUR: binaire Ollama hors des emplacements système gérés" >&2; exit 2 ;;
    esac
    OLLAMA_MODE="$(stat -c %a "$OLLAMA_BIN")"
    if ! [[ -f "$OLLAMA_BIN" && -x "$OLLAMA_BIN" && ! -L "$OLLAMA_BIN" &&
           "$(stat -c %u "$OLLAMA_BIN")" == 0 && "$OLLAMA_MODE" =~ ^[0-7]{3,4}$ ]] ||
       ! (( (8#$OLLAMA_MODE & 022) == 0 )); then
      echo "ERREUR: binaire Ollama système non conforme" >&2; exit 2
    fi
    [[ "$(systemctl show ollama.service -p User --value)" == ollama &&
       "$(getent passwd ollama | cut -d: -f6)" == /usr/share/ollama &&
       -d /usr/share/ollama && ! -L /usr/share/ollama ]] || {
      echo "ERREUR: compte/unité Ollama hors du profil géré; consulter docs/fiches/10-depanner.md" >&2
      exit 2
    }
    # Verify the service actually uses the binary whose file capability is checked.
    OLLAMA_EXEC="$(systemctl show ollama.service -p ExecStart --value)"
    [[ "$OLLAMA_EXEC" == "{ path=$OLLAMA_BIN ; argv[]=$OLLAMA_BIN serve ; "* &&
       "$OLLAMA_EXEC" != *"} {"* ]] || {
      echo "ERREUR: ExecStart Ollama non géré; vérifier l’unité avant migration" >&2; exit 2;
    }
    # Verify the capability before preparing storage/ACLs; no service mutation yet.
    claw_ollama_read_capability "$OLLAMA_BIN" >/dev/null
    # Models belong to the service user; preserve SELinux protections.
    sudo install -d -m 0750 -o ollama -g ollama "$RUNTIME_ROOT/models/ollama"
    sudo restorecon -RF "$RUNTIME_ROOT/models/ollama"
    sudo install -d -m 0755 /etc/systemd/system/ollama.service.d
    # Grant directory traversal only, not access to user projects or secrets.
    parent="$RUNTIME_ROOT"
    mount="$(claw_mountpoint)"
    while [[ "$parent" != "$mount" ]]; do
      sudo setfacl -m u:ollama:--x "$parent"
      parent="$(dirname -- "$parent")"
    done
    sudo setfacl -m u:ollama:--x "$mount" "$RUNTIME_ROOT/models"
    # Render before mutating the unit, so a failed substitution cannot be hidden
    # by a successful here-document consumer.
    OLLAMA_UNITS="$(claw_storage units --runtime-root "$RUNTIME_ROOT")"
    OLLAMA_HARDENING="$(claw_ollama_service_hardening "$RUNTIME_ROOT")"
    claw_ollama_apply_profile "$OLLAMA_BIN" "$RUNTIME_ROOT" \
      /etc/systemd/system/ollama.service.d/openclaw-daily.conf <<EOF
[Unit]
$OLLAMA_UNITS
[Service]
SupplementaryGroups=render video
$OLLAMA_HARDENING
Environment="OLLAMA_HOST=127.0.0.1:11434"
Environment="OLLAMA_MODELS=$RUNTIME_ROOT/models/ollama"
Environment="OLLAMA_VULKAN=1"
Environment="GGML_VK_VISIBLE_DEVICES=$GPU_INDEX"
Environment="OLLAMA_NUM_PARALLEL=1"
Environment="OLLAMA_MAX_LOADED_MODELS=1"
Environment="OLLAMA_MAX_QUEUE=4"
Environment="OLLAMA_CONTEXT_LENGTH=$CONTEXT_TOKENS"
Environment="OLLAMA_KEEP_ALIVE=3m"
Environment="OLLAMA_NO_CLOUD=1"
$KV_ENV
$FLASH_ENV
EOF
    ;;
  configure-gateway)
    REPO_ROOT="$(claw_repo_root)"
    GATEWAY_UNIT="$HOME/.config/systemd/user/openclaw-gateway.service"
    if [[ -e "$GATEWAY_UNIT" || -L "$GATEWAY_UNIT" ]] && ! claw_gateway_unit_managed "$GATEWAY_UNIT"; then
      echo "ERREUR: $GATEWAY_UNIT n'a pas été écrit par ClawFedora; l'examiner et le déplacer d'abord" >&2
      exit 2
    fi
    mkdir -p "$HOME/.config/systemd/user/openclaw-gateway.service.d"
    # G05-T2b (CA-573-01): the Gateway reaches Ollama only through this local gate,
    # which forwards a generation only for the turn the admission helper admitted and
    # whose holder owns the worker lock. Gate stopped: no inference (fail closed).
    cat > "$HOME/.config/systemd/user/clawfedora-inference-gate.service" <<EOF
[Unit]
Description=ClawFedora inference gate (loopback 11435 -> Ollama 11434)
$(claw_storage units --runtime-root "$RUNTIME_ROOT")
PartOf=openclaw-gateway.service
[Service]
$(claw_storage service --runtime-root "$RUNTIME_ROOT")
ExecStart=$RUNTIME_ROOT/runtime/venv/bin/python -I -m clawfedora.inference_gate "$RUNTIME_ROOT"
Restart=on-failure
UMask=0077
NoNewPrivileges=yes
EOF
    cat > "$HOME/.config/systemd/user/openclaw-gateway.service.d/openclaw-daily.conf" <<EOF
[Unit]
$(claw_storage units --runtime-root "$RUNTIME_ROOT")
ConditionPathExists=!$RUNTIME_ROOT/state/gaming-mode
Requires=clawfedora-inference-gate.service
After=clawfedora-inference-gate.service
[Service]
$(claw_storage service --runtime-root "$RUNTIME_ROOT")
ExecStartPre=/usr/bin/python3 -I "$REPO_ROOT/scripts/validation/check_runtime_quarantine.py" --installed
# G05-T2b (CA-573-06): refuse to start a configuration that routes generations around
# the inference gate (other provider, direct Ollama address, foreign model, plugin).
ExecStartPre=$RUNTIME_ROOT/runtime/venv/bin/python -I -m clawfedora.gateway_guard --before-start "$RUNTIME_ROOT"
ExecStart=
ExecStart=/usr/bin/python3 -I -S "$REPO_ROOT/src/clawfedora/agent_environment.py" "$RUNTIME_ROOT" /usr/bin/node "%h/.openclaw/current/node_modules/openclaw/openclaw.mjs" gateway
UnsetEnvironment=OPENCLAW_CONFIG_PATH
Environment="OPENCLAW_STATE_DIR=$STATE_ROOT"
Environment="OPENCLAW_LOCAL_FEDORA_ROOT=$RUNTIME_ROOT"
Environment="OLLAMA_API_KEY=ollama-local"
# G05-T2b (R02, CA-573-02): complementary defence only; the inference gate is the
# control. Local checks (configuration, toolkit attestation by the main process), no RPC, no
# network; fails the start when they show no admission hook.
ExecStartPost=$RUNTIME_ROOT/runtime/venv/bin/python -I -m clawfedora.gateway_guard "$RUNTIME_ROOT" \$MAINPID
TimeoutStartSec=240
UMask=0077
RestartPreventExitStatus=78
EOF
    # Last: without its complement this unit starts nothing.
    claw_gateway_unit > "$GATEWAY_UNIT"
    systemctl --user daemon-reload
    ;;
  gaming)
    # Refuse to interrupt a project mutation; mark before stopping services.
    touch "$RUNTIME_ROOT/state/gaming-mode"
    systemctl --user stop openclaw-gateway.service
    sudo systemctl stop ollama.service
    ;;
  daily)
    sudo systemctl start ollama.service
    rm -f "$RUNTIME_ROOT/state/gaming-mode"
    systemctl --user start openclaw-gateway.service
    ;;
esac
echo "DAILY_PROFILE_RESULT=PASS action=$ACTION"
