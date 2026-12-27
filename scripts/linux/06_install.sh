#!/usr/bin/env bash
# Rôle       : Installer l'atelier complet : bootstrap, Ollama, modèle, OpenClaw, agents, configuration et Gateway.
# Usage      : 06_install.sh [--apply] [--enable-linger]
# Effets     : sans --apply : plan seulement (INSTALL_DRY_RUN=PASS). Avec --apply : installe, active ollama (sudo) et le Gateway OpenClaw (service utilisateur).
# Prérequis  : compte Fedora normal (refuse root) ; précontrôle réussi (le menu le relance avant --apply).
# Appelé par : ./menu.sh --action install ; 12_upgrade.sh
set -Eeuo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
LINUX="$REPO_ROOT/scripts/linux"
# shellcheck source=scripts/linux/lib/runtime.sh
source "$LINUX/lib/runtime.sh"
# shellcheck source=scripts/linux/lib/relay.sh
source "$LINUX/lib/relay.sh"

APPLY=0
ENABLE_LINGER=0
for arg in "$@"; do
  case "$arg" in
    --apply) APPLY=1 ;;
    --enable-linger) ENABLE_LINGER=1 ;;
    *) echo "Usage: 06_install.sh [--apply] [--enable-linger]" >&2; exit 2 ;;
  esac
done
OPENCLAW_PIN="$(claw_pin openclaw version)"
OLLAMA_PIN="$(claw_pin ollama version)"
RUNTIME_ROOT="$(claw_runtime_root)"

cat <<EOF
INSTALL_PLAN Fedora=45 GNOME=51 runtime=$RUNTIME_ROOT
  0. pré-check machine sans modification
  1. paquets Fedora, dossier de données et environnement Python
  2. Ollama $OLLAMA_PIN, configuré pour la B580 en Vulkan
  3. OpenClaw $OPENCLAW_PIN exactement
  4. téléchargement des modèles Qwen, Ornith et Gemma
  5. consignes des sept rôles et configuration OpenClaw
  6. service OpenClaw (Gateway) du compte utilisateur
  7. contrôle de santé avec une courte génération
  8. interface Atelier native sur 127.0.0.1:18890, sauf si OpenClaw est la seule interface
EOF

if ((APPLY == 0)); then
  echo "INSTALL_DRY_RUN=PASS"
  exit 0
fi

python3 -I "$REPO_ROOT/scripts/validation/check_runtime_quarantine.py"
"$LINUX/19_preinstall_check.sh"
claw_require_storage "$RUNTIME_ROOT"
if ((EUID == 0)); then
  echo "INSTALL_RESULT=FAIL run as the Fedora desktop user, not root" >&2
  exit 2
fi

claw_require_own_gateway || { echo "INSTALL_RESULT=FAIL service OpenClaw d'une autre installation, ou inconnu" >&2; exit 2; }
# Refuse absent or invalid candidate delivery before installing any packages or services.
DELIVERY="$RUNTIME_ROOT/runtime/downloads/npm-tar8-candidate"
bash "$LINUX/18_npm_closure.sh" --check-prefix
bash "$LINUX/18_npm_closure.sh" --verify-candidate "$DELIVERY"

if [[ -f "$RUNTIME_ROOT/.openclaw-fedora-runtime" ]]; then
  claw_lock_worker
fi
BOOTSTRAP_ARGS=(--apply --runtime-root "$RUNTIME_ROOT")
# Installation state, model storage and projects MUST remain on the mounted disk.
claw_require_storage "$RUNTIME_ROOT"
((ENABLE_LINGER == 0)) || BOOTSTRAP_ARGS+=(--enable-linger)
"$LINUX/00_bootstrap.sh" "${BOOTSTRAP_ARGS[@]}"
# Fresh installation now has a managed marker; upgrade reuses the inherited lock.
claw_lock_worker

OLLAMA_VERSION_TEXT="$(ollama --version 2>/dev/null || true)"
ollama_version="$(claw_extract_ollama_version "$OLLAMA_VERSION_TEXT" || true)"
if [[ "$ollama_version" != "$OLLAMA_PIN" ]]; then
  bash "$LINUX/15_verified_installer.sh" ollama --apply
  export PATH="/usr/local/bin:$PATH"
fi
OLLAMA_VERSION_TEXT="$(ollama --version 2>/dev/null || true)"
ollama_version="$(claw_extract_ollama_version "$OLLAMA_VERSION_TEXT" || true)"
[[ "$ollama_version" == "$OLLAMA_PIN" ]] || {
  echo "INSTALL_RESULT=FAIL Ollama pin mismatch: ${OLLAMA_VERSION_TEXT:-absent}" >&2
  exit 2
}
if ! claw_ollama_require_unit; then
  echo "INSTALL_RESULT=FAIL unité ollama.service absente ou non chargée; consulter la fiche 10" >&2
  exit 2
fi
if ! "$LINUX/11_daily_profile.sh" configure-ollama --apply ||
   ! sudo systemctl enable --now ollama.service; then
  echo "INSTALL_RESULT=FAIL configuration/activation Ollama; consulter la fiche 10" >&2
  exit 2
fi

export PATH="$HOME/.openclaw/bin:$HOME/.local/bin:$PATH"
# Exact version alone cannot distinguish the vulnerable and reconstructed closures.
bash "$LINUX/15_verified_installer.sh" openclaw --apply

OPENCLAW_VERSION_TEXT="$(claw_agent_exec "$RUNTIME_ROOT" openclaw --version 2>/dev/null | head -n1 || true)"
OPENCLAW_VERSION="$(claw_extract_openclaw_version "$OPENCLAW_VERSION_TEXT" || true)"
[[ "$OPENCLAW_VERSION" == "$OPENCLAW_PIN" ]] || {
  echo "INSTALL_RESULT=FAIL OpenClaw exact pin mismatch: ${OPENCLAW_VERSION_TEXT:-absent}" >&2
  exit 2
}

PYTHON="$(claw_python)"
# First installation must never import legacy user data without an explicit opt-in.
# Use clawfedora-ops migrate-state --source PATH --apply separately if ever required.
LEGACY_STATE="${XDG_STATE_HOME:-$HOME/.local/state}/openclaw-local"
if [[ -d "$LEGACY_STATE" ]]; then
  echo "INSTALL_INFO: ancien état détecté mais NON importé automatiquement : $LEGACY_STATE" >&2
  echo "INSTALL_INFO: migration uniquement sur décision explicite avec clawfedora-ops migrate-state" >&2
fi
"$LINUX/05_provision_models.sh" --apply
"$PYTHON" -m clawfedora.ops_cli --root "$REPO_ROOT" --runtime-root "$RUNTIME_ROOT" models-lock --apply
"$LINUX/03_configure_openclaw.sh" --apply

# ClawFedora writes the whole user unit: OpenClaw refuses to install its own when the state
# is outside ~/.openclaw. The environment boundary is part of it, before the first start.
"$LINUX/11_daily_profile.sh" configure-gateway --apply
systemctl --user enable --now openclaw-gateway.service
claw_agent_exec "$RUNTIME_ROOT" openclaw gateway status --json >/dev/null

PYTHON="$(claw_python)"
if "$PYTHON" -c 'import clawfedora' >/dev/null 2>&1; then
  "$PYTHON" -m clawfedora.ops_cli --root "$REPO_ROOT" --runtime-root "$RUNTIME_ROOT" health --probe
else
  PYTHONPATH="$REPO_ROOT/src${PYTHONPATH:+:$PYTHONPATH}" \
    "$PYTHON" -m clawfedora.ops_cli --root "$REPO_ROOT" --runtime-root "$RUNTIME_ROOT" health --probe
fi

claw_retire_webui
# G05-T6b: an installation or an upgrade keeps the daily interface that was chosen.
SURFACE="$(claw_daily_py state "$RUNTIME_ROOT")"
if [[ "$SURFACE" == native ]]; then
  echo "ATELIER=RETIRED interface quotidienne : OpenClaw (navigateur et terminal)"
  # An uninstallation removes the relay, not this choice, which belongs to the data.
  if [[ "$(claw_relay_py state "$RUNTIME_ROOT")" != on ]]; then
    echo "ATTENTION: relais inactif, donc pas de navigateur : ./menu.sh --action relay-enable --apply, ou retour à l'Atelier : ./menu.sh --action bascule-disable --apply" >&2
  fi
else
  bash "$LINUX/21_atelier.sh" install --apply
fi
echo "INSTALL_RESULT=PASS"
echo "OLLAMA_VERSION=$ollama_version"
echo "OPENCLAW_VERSION=$OPENCLAW_VERSION"
