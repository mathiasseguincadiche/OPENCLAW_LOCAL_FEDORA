#!/usr/bin/env bash
# Rôle       : Désinstaller l'atelier ; avec --purge-data, supprimer aussi les données.
# Usage      : 10_uninstall.sh [--apply] [--purge-data]
# Effets     : sans --apply : plan seulement. Avec --apply : arrête les services (arrêt vérifié avant toute suppression). --purge-data supprime aussi les données, dont les modèles Ollama (sudo rm -rf).
# Prérequis  : lancer avec le compte Fedora habituel (sudo sert à arrêter Ollama et à supprimer ses modèles) ; copie externe recommandée avant --purge-data.
# Appelé par : ./menu.sh --action uninstall
set -Eeuo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
# shellcheck source=scripts/linux/lib/runtime.sh
source "$REPO_ROOT/scripts/linux/lib/runtime.sh"
# shellcheck source=scripts/linux/lib/relay.sh
source "$REPO_ROOT/scripts/linux/lib/relay.sh"

APPLY=0
PURGE=0
for arg in "$@"; do
  case "$arg" in
    --apply) APPLY=1 ;;
    --purge-data) PURGE=1 ;;
    -h|--help)
      echo "Usage: $0 [--apply] [--purge-data]"
      exit 0
      ;;
    *) echo "ERREUR: argument inconnu: $arg" >&2; exit 2 ;;
  esac
done

RUNTIME_ROOT="$(claw_runtime_root)"
STATE_ROOT="$RUNTIME_ROOT/state/openclaw"
cat <<EOF
UNINSTALL_PLAN runtime=$RUNTIME_ROOT
  service Atelier (et anciens services WebUI/voix s'ils existent): stop verified
  relais du navigateur, s'il est installé: Gateway remis au jeton, services et règle retirés
  gateway service: stop verified, then removed
  veille de nuit et porte d'inférence: stop, then removed
  managed workspaces: remove
  managed venv: remove
  projects/models/proofs: preserve by default
  purge: stops Ollama, removes models/ollama with sudo, then projects/proofs/state/models
  purge-data: $PURGE
EOF

if ((APPLY == 0)); then
  echo "UNINSTALL_DRY_RUN=PASS"
  exit 0
fi

claw_lock_worker
# Before the first effect, relay included: its removal stops and starts the Gateway.
claw_gateway_can_be_uninstalled 18789 || {
  echo "UNINSTALL_RESULT=FAIL Gateway non géré par ClawFedora ou inconnu; services, relais et données intacts" >&2
  exit 2
}
# Stop the former WebUI stack and the native Atelier before any deletion.
if ! claw_retire_webui || ! claw_retire_units clawfedora-dashboard.service; then
  echo "UNINSTALL_RESULT=FAIL arrêt des unités non confirmé; rien n'a été supprimé" >&2
  exit 2
fi
# The relay's system parts need the Gateway configuration and CLI: remove them first.
if claw_relay_present && ! claw_relay_disable "$RUNTIME_ROOT"; then
  echo "UNINSTALL_RESULT=FAIL relais non retiré; données intactes" >&2
  exit 2
fi
# Managed CLI + managed state, stop proven before the first deletion (A02).
claw_uninstall_gateway "$STATE_ROOT" || {
  echo "UNINSTALL_RESULT=FAIL Gateway OpenClaw non arrêté de façon vérifiée; données intactes" >&2
  exit 2
}
# Their command is in the managed venv, removed below: a timer left behind would fail each night.
USER_UNITS="$HOME/.config/systemd/user"
if [[ -e "$USER_UNITS/clawfedora-night-watch.timer" ]]; then
  bash "$REPO_ROOT/scripts/linux/25_night_watch.sh" remove --apply
fi
claw_retire_units clawfedora-inference-gate.service || {
  echo "UNINSTALL_RESULT=FAIL porte d'inférence non arrêtée; données intactes" >&2
  exit 2
}
rm -f "$USER_UNITS/clawfedora-inference-gate.service" "$USER_UNITS/clawfedora-dashboard.service"
systemctl --user daemon-reload || true
rm -f "$HOME/.local/share/applications/clawfedora-atelier.desktop" \
  "$HOME/.local/share/applications/clawfedora-openclaw.desktop"

PYTHON="$(claw_python)"
ops() {
  if "$PYTHON" -c 'import clawfedora' >/dev/null 2>&1; then
    "$PYTHON" -m clawfedora.ops_cli --root "$REPO_ROOT" --runtime-root "$RUNTIME_ROOT" "$@"
  else
    PYTHONPATH="$REPO_ROOT/src${PYTHONPATH:+:$PYTHONPATH}" \
      "$PYTHON" -m clawfedora.ops_cli --root "$REPO_ROOT" --runtime-root "$RUNTIME_ROOT" "$@"
  fi
}

if ((PURGE == 1)); then
  # 1. Every permission checked first, without removing anything (A07). models/ollama
  #    belongs to the ollama service account and is handled by the bounded step 2.
  ops cleanup --check --purge-data --models-by-root
  # 2. Stop Ollama, prove it, then remove exactly this managed directory with sudo.
  MODELS="$RUNTIME_ROOT/models/ollama"
  if systemctl cat ollama.service >/dev/null 2>&1; then
    sudo systemctl stop ollama.service
    if systemctl is-active --quiet ollama.service; then
      echo "UNINSTALL_RESULT=FAIL Ollama encore actif; modèles et données intacts" >&2
      exit 2
    fi
  fi
  if [[ -e "$MODELS" || -L "$MODELS" ]]; then
    [[ -f "$RUNTIME_ROOT/.openclaw-fedora-runtime" && ! -L "$RUNTIME_ROOT/models" && ! -L "$MODELS" && -d "$MODELS" ]] || {
      echo "UNINSTALL_RESULT=FAIL dossier des modèles inattendu: $MODELS; rien n'a été supprimé" >&2
      exit 2
    }
    sudo rm -rf --one-file-system -- "$MODELS"
  fi
  # 3. The user-level purge, checked again by itself before its first removal.
  ops cleanup --apply --purge-data
else
  ops cleanup --apply
fi

echo "UNINSTALL_RESULT=PASS purge_data=$PURGE"
