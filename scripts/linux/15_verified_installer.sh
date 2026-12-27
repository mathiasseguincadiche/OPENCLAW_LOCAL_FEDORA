#!/usr/bin/env bash
# Rôle       : Installer OpenClaw ou Ollama à la version exacte, après vérification de l'archive.
# Usage      : 15_verified_installer.sh openclaw|ollama [--apply]
# Effets     : sans --apply : plan seulement. Avec --apply : vérifie l'archive (verify_install_artifact.py) ; pour Ollama, extrait dans /usr/local et crée le compte et l'unité systemd (sudo).
# Prérequis  : utilisateur non root ; Internet ; sudo pour Ollama.
# Appelé par : 06_install.sh (via 00_bootstrap.sh)
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=scripts/linux/lib/runtime.sh
source "$SCRIPT_DIR/lib/runtime.sh"
KIND="${1:-}"
MODE="${2:-}"
[[ "$KIND" == openclaw || "$KIND" == ollama ]] || { echo "Usage: 15_verified_installer.sh openclaw|ollama [--apply]" >&2; exit 2; }
[[ -z "$MODE" || "$MODE" == --apply ]] || { echo "Usage: 15_verified_installer.sh openclaw|ollama [--apply]" >&2; exit 2; }
[[ $# -le 2 ]] || { echo "Arguments supplémentaires refusés" >&2; exit 2; }
PIN="$(claw_pin "$KIND" version)"
REPO_ROOT="$(claw_repo_root)"
VERIFY="$REPO_ROOT/scripts/validation/verify_install_artifact.py"
PYTHON="$(claw_python)"
URL="$("$PYTHON" "$VERIFY" url "$KIND" "$PIN")"
echo "VERIFIED_INSTALL_PLAN kind=$KIND exact_version=$PIN source=$URL sha_required=true"
[[ "$MODE" == --apply ]] || { echo "VERIFIED_INSTALL_DRY_RUN=PASS"; exit 0; }
if [[ "$KIND" == openclaw ]]; then
  python3 -I "$REPO_ROOT/scripts/validation/check_runtime_quarantine.py"
fi
((EUID != 0)) || { echo "Installateur vérifié: lancer en utilisateur non root" >&2; exit 2; }
claw_require_storage "$(claw_runtime_root)"
command -v curl >/dev/null || { echo "curl requis" >&2; exit 127; }
[[ "$(uname -m)" == x86_64 ]] || { echo "Architecture x86_64 exigée par le manifeste" >&2; exit 2; }
umask 077
DOWNLOAD_ROOT="$(claw_runtime_root)/runtime/downloads"
install -d -m 0700 "$DOWNLOAD_ROOT"
TMP="$(mktemp -d -p "$DOWNLOAD_ROOT" clawfedora-verified-release-XXXXXXXX)"
trap 'rm -rf -- "$TMP"' EXIT
if [[ "$KIND" == openclaw ]]; then
  # The candidate installer independently verifies the pinned upstream graph,
  # archive and fresh strict audit. No registry npm install or legacy fallback.
  bash "$SCRIPT_DIR/18_npm_closure.sh" --apply
  TOOL="$HOME/.openclaw/bin/openclaw"
  [[ -x "$TOOL" ]] || { echo "CLI candidat OpenClaw introuvable" >&2; exit 2; }
else
  ARCHIVE="$TMP/ollama-linux-amd64.tar.zst"
  curl --fail --location --silent --show-error --proto '=https' --proto-redir '=https' \
    --connect-timeout 15 --max-time 900 --output "$ARCHIVE" "$URL"
  "$PYTHON" "$VERIFY" verify "$KIND" "$PIN" "$ARCHIVE"
  command -v zstd >/dev/null || { echo "zstd requis pour Ollama" >&2; exit 127; }
  command -v sudo >/dev/null || { echo "sudo requis pour Ollama" >&2; exit 127; }
  # Extract into /usr/local (isolated from distribution-owned /usr).
  # sudo keeps the caller's umask when it is stricter than its own: with 077, only root
  # could run Ollama. The mode of existing system directories is left alone.
  umask 022
  sudo tar --zstd --no-same-owner --no-same-permissions --no-overwrite-dir -xf "$ARCHIVE" -C /usr/local
  TOOL="/usr/local/bin/ollama"
  [[ -x "$TOOL" ]] || { echo "Binaire Ollama extrait absent" >&2; exit 2; }
  if ! id ollama >/dev/null 2>&1; then
    sudo useradd -r -s /usr/sbin/nologin -U -m -d /usr/share/ollama ollama
  fi
  # Only create the unit if none is present; never overwrite the operator's unit.
  if ! systemctl cat ollama.service >/dev/null 2>&1; then
    sudo install -d -m 0755 /etc/systemd/system
    # Do not let a freshly created unit start without the managed storage/GPU
    # profile. Use the same hardening fragment as the daily profile; its path
    # exceptions will be reset to the current validated runtime by the drop-in.
    OLLAMA_RUNTIME="$(claw_runtime_root)"
    OLLAMA_HARDENING="$(claw_ollama_service_hardening "$OLLAMA_RUNTIME")"
    OLLAMA_MOUNT="$(claw_storage units --runtime-root "$OLLAMA_RUNTIME")"
    sudo tee /etc/systemd/system/ollama.service >/dev/null <<UNIT
[Unit]
Description=Ollama local model server
After=network-online.target
$OLLAMA_MOUNT
ConditionPathExists=/etc/systemd/system/ollama.service.d/openclaw-daily.conf
[Service]
ExecStart=/usr/local/bin/ollama serve
User=ollama
Group=ollama
$OLLAMA_HARDENING
Restart=on-failure
RestartSec=3
[Install]
WantedBy=multi-user.target
UNIT
    sudo systemctl daemon-reload
  fi
fi
if [[ "$KIND" == openclaw ]]; then
  VERSION_TEXT="$(claw_agent_exec "$(claw_runtime_root)" "$TOOL" --version 2>&1)"
  ACTUAL="$(claw_extract_openclaw_version "$VERSION_TEXT" || true)"
else
  VERSION_TEXT="$("$TOOL" --version 2>&1)"
  ACTUAL="$(claw_extract_ollama_version "$VERSION_TEXT" || true)"
fi
[[ "$ACTUAL" == "$PIN" ]] || { echo "VERSION_MISMATCH: attendu=$PIN détecté=$VERSION_TEXT" >&2; exit 2; }
echo "VERIFIED_INSTALL_RESULT=PASS kind=$KIND exact_version=$PIN"
