#!/usr/bin/env bash
# Rôle       : Passer aux versions prévues par le dépôt : arrêt, sauvegarde, installation, remise en service.
# Usage      : 12_upgrade.sh [--apply]
# Effets     : sans --apply : plan seulement (UPGRADE_DRY_RUN=PASS). Avec --apply : arrête les services, sauvegarde, réinstalle ; en cas d'échec après mutation, tente d'arrêter les services ; vérifier leur état.
# Prérequis  : compte Fedora normal ; aucune génération en cours ; mode jeux désactivé.
# Appelé par : ./menu.sh --action upgrade
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=scripts/linux/lib/runtime.sh
source "$SCRIPT_DIR/lib/runtime.sh"
APPLY=0
case "${1:-}" in
  "") ;;
  --apply) APPLY=1 ;;
  *) echo "Usage: 12_upgrade.sh [--apply]" >&2; exit 2 ;;
esac
(( $# <= 1 )) || { echo "ERREUR: arguments supplémentaires" >&2; exit 2; }
RUNTIME_ROOT="$(claw_runtime_root)"
OPENCLAW_PIN="$(claw_pin openclaw version)"
OLLAMA_PIN="$(claw_pin ollama version)"
printf 'UPGRADE_PLAN runtime=%s openclaw=%s ollama=%s\n' "$RUNTIME_ROOT" "$OPENCLAW_PIN" "$OLLAMA_PIN"
echo "Arrêt des services, sauvegarde cohérente, convergence des versions, migration et health --probe."
((APPLY == 1)) || { echo "UPGRADE_DRY_RUN=PASS"; exit 0; }
((EUID != 0)) || { echo "ERREUR: lancer avec le compte Fedora habituel" >&2; exit 2; }
python3 -I "$(claw_repo_root)/scripts/validation/check_runtime_quarantine.py"
claw_require_storage "$RUNTIME_ROOT"
[[ -f "$RUNTIME_ROOT/.openclaw-fedora-runtime" ]] || { echo "ERREUR: installation gérée absente" >&2; exit 2; }
[[ ! -e "$RUNTIME_ROOT/state/gaming-mode" ]] || { echo "ERREUR: reprendre le profil quotidien avant la migration" >&2; exit 2; }
claw_lock_worker
claw_require_own_gateway
# Refuse an incompatible host before stopping services or creating a backup.
"$SCRIPT_DIR/19_preinstall_check.sh"
bash "$SCRIPT_DIR/18_npm_closure.sh" --check-prefix
bash "$SCRIPT_DIR/18_npm_closure.sh" --verify-candidate "$RUNTIME_ROOT/runtime/downloads/npm-tar8-candidate"
finish() {
  local result=$?
  if ((result != 0)); then
    systemctl --user stop clawfedora-dashboard.service openclaw-gateway.service 2>/dev/null || true
    sudo systemctl stop ollama.service 2>/dev/null || true
    printf 'UPGRADE_RESULT=FAIL arrêt des services tenté, état à vérifier; sauvegardes à vérifier: %s/backups; suivre docs/fiches/09-entretenir.md\n' "$RUNTIME_ROOT" >&2
  fi
}
trap finish EXIT
systemctl --user stop clawfedora-dashboard.service 2>/dev/null || true
systemctl --user stop openclaw-gateway.service
sudo systemctl stop ollama.service
"$SCRIPT_DIR/08_backup_restore.sh" backup
"$SCRIPT_DIR/06_install.sh" --apply
echo "UPGRADE_RESULT=PASS"
