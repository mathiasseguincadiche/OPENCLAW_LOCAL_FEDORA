#!/usr/bin/env bash
# Rôle       : Choisir l'interface de tous les jours : OpenClaw seul (navigateur et terminal), ou l'Atelier.
# Usage      : 29_bascule.sh status | enable [--apply] | disable [--apply]
# Effets     : sans --apply : plan seulement. enable : arrête et désactive l'Atelier, archive ses discussions, sauvegarde, vérifie la sauvegarde. disable : remet l'Atelier. Aucune donnée n'est supprimée.
# Prérequis  : Fedora 45, SELinux Enforcing ; candidat OpenClaw autorisé ; Gateway démarré ; relais du navigateur activé ; compte Fedora habituel.
# Appelé par : ./menu.sh --action bascule-status | bascule-enable | bascule-disable
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=scripts/linux/lib/runtime.sh
source "$SCRIPT_DIR/lib/runtime.sh"
# shellcheck source=scripts/linux/lib/relay.sh
source "$SCRIPT_DIR/lib/relay.sh"
# shellcheck source=scripts/linux/lib/bascule.sh
source "$SCRIPT_DIR/lib/bascule.sh"

usage() { echo "Usage: 29_bascule.sh status | enable [--apply] | disable [--apply]" >&2; exit 2; }

(($# >= 1 && $# <= 2)) || usage
ACTION="$1"
APPLY=0
if (($# == 2)); then
  [[ "$2" == --apply && "$ACTION" != status ]] || usage
  APPLY=1
fi
case "$ACTION" in status|enable|disable) ;; *) usage ;; esac
((EUID != 0)) || { echo "Compte Fedora normal requis" >&2; exit 2; }

RUNTIME_ROOT="$(claw_runtime_root)"

case "$ACTION" in
  status)
    claw_require_storage "$RUNTIME_ROOT"
    printf 'DAILY_SURFACE=%s\n' "$(claw_daily_py state "$RUNTIME_ROOT")"
    printf 'RELAY_GATEWAY=%s\n' "$(claw_relay_py state "$RUNTIME_ROOT")"
    printf 'ATELIER_SERVICE=%s\n' "$(systemctl --user is-active "$CLAW_ATELIER_UNIT" 2>/dev/null || true)"
    exit 0
    ;;
  enable) cat <<'EOF_PLAN'
BASCULE_PLAN enable
  interface     : OpenClaw seul, dans le navigateur (http://10.77.0.2:18790) et le terminal
  Atelier       : service arrêté et désactivé, raccourci retiré ; son code et ses données restent
  discussions   : copiées en archive, sauvegardées, puis relues dans cette sauvegarde
  projets       : inchangés
  condition     : relais du navigateur déjà activé (relay-enable)
  retour        : 29_bascule.sh disable --apply
EOF_PLAN
    ;;
  disable) echo "BASCULE_PLAN disable : Atelier réinstallé et redémarré avec ses discussions ; relais, projets, archive et sauvegardes conservés" ;;
esac
((APPLY == 1)) || { echo "DRY_RUN=PASS"; exit 0; }

claw_require_storage "$RUNTIME_ROOT"
claw_lock_worker

if [[ "$ACTION" == disable ]]; then
  claw_bascule_disable "$RUNTIME_ROOT" || {
    echo "BASCULE_RESULT=FAIL retour incomplet; relancer : 29_bascule.sh disable --apply" >&2
    exit 1
  }
  echo "BASCULE_RESULT=PASS action=disable"
  exit 0
fi

# Every refusal comes before the first change.
# shellcheck disable=SC1091
source /etc/os-release
[[ "$ID" == fedora && "$VERSION_ID" == 45 ]] || { echo "Fedora 45 requis" >&2; exit 2; }
[[ "$(getenforce)" == Enforcing ]] || { echo "SELinux Enforcing requis" >&2; exit 2; }
python3 -I "$(claw_repo_root)/scripts/validation/check_runtime_quarantine.py" --installed
claw_daily_py precheck "$RUNTIME_ROOT"
systemctl --user is-active --quiet openclaw-gateway.service || {
  echo "Gateway arrêté : ./menu.sh --action daily --apply" >&2; exit 2;
}
claw_relay_answers
claw_relay_reaches_gateway

claw_bascule_enable_or_undo "$RUNTIME_ROOT" || exit 1
echo "BASCULE_RESULT=PASS action=enable"
echo "  navigateur : http://10.77.0.2:18790  (identifiant : quotidien)"
echo "  terminal   : ./menu.sh --action terminal"
echo "  archive    : $RUNTIME_ROOT/state/atelier-archive"
echo "  sauvegarde : $CLAW_BASCULE_BACKUP"
echo "  retour     : ./menu.sh --action bascule-disable --apply"
