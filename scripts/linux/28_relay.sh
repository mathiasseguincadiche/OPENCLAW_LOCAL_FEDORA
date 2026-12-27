#!/usr/bin/env bash
# Rôle       : Relais local de la Control UI : une adresse de tous les jours, une adresse administrateur.
# Usage      : 28_relay.sh status | enable [--apply] | disable [--apply] | passwords [--apply]
# Effets     : sans --apply : plan seulement. enable : installe Caddy s'il manque (dnf), deux services système, une règle réseau, deux étiquettes SELinux, change l'authentification du Gateway et le redémarre. disable : retire tout cela, sauf le paquet Caddy.
# Prérequis  : Fedora 45, SELinux Enforcing ; runtime géré installé ; Gateway démarré ; compte Fedora habituel (sudo sert aux services système).
# Appelé par : ./menu.sh --action relay-status | relay-enable | relay-disable
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=scripts/linux/lib/runtime.sh
source "$SCRIPT_DIR/lib/runtime.sh"
# shellcheck source=scripts/linux/lib/relay.sh
source "$SCRIPT_DIR/lib/relay.sh"

usage() { echo "Usage: 28_relay.sh status | enable [--apply] | disable [--apply] | passwords [--apply]" >&2; exit 2; }

(($# >= 1 && $# <= 2)) || usage
ACTION="$1"
APPLY=0
if (($# == 2)); then
  [[ "$2" == --apply && "$ACTION" != status ]] || usage
  APPLY=1
fi
case "$ACTION" in status|enable|disable|passwords) ;; *) usage ;; esac
((EUID != 0)) || { echo "Compte Fedora normal requis" >&2; exit 2; }

RUNTIME_ROOT="$(claw_runtime_root)"

if [[ "$ACTION" == status ]]; then
  claw_require_storage "$RUNTIME_ROOT"
  printf 'RELAY_GATEWAY=%s\n' "$(claw_relay_py state "$RUNTIME_ROOT")"
  printf 'RELAY_SERVICE=%s\n' "$(systemctl is-active clawfedora-relay.service 2>/dev/null || true)"
  exit 0
fi

case "$ACTION" in
  enable) cat <<'EOF_PLAN'
RELAY_PLAN enable
  paquet Fedora : caddy (installé s'il manque)
  root          : /etc/clawfedora-relay, /usr/local/libexec/clawfedora-relay-net, deux services système
  réseau        : 10.77.0.0/29, dans ce poste seulement ; invisible depuis le réseau local
  SELinux       : ports 18790 et 18791 étiquetés http_port_t (SELinux reste Enforcing)
  Gateway       : le jeton est remplacé par le relais et un mot de passe local ; redémarrages
  ce compte     : le terminal OpenClaw et le worker sont approuvés comme appareil administrateur
  retour        : 28_relay.sh disable --apply (aucune donnée supprimée)
EOF_PLAN
    ;;
  disable) echo "RELAY_PLAN disable : Gateway remis au jeton, services, règle réseau et étiquettes retirés ; données et paquet Caddy conservés" ;;
  passwords) echo "RELAY_PLAN passwords : deux nouveaux mots de passe, puis redémarrage du relais" ;;
esac
((APPLY == 1)) || { echo "DRY_RUN=PASS"; exit 0; }

claw_require_storage "$RUNTIME_ROOT"
claw_lock_worker
# passwords only touches the relay itself.
[[ "$ACTION" == passwords ]] || claw_require_own_gateway

if [[ "$ACTION" == disable ]]; then
  claw_relay_disable "$RUNTIME_ROOT" || {
    echo "RELAY_RESULT=FAIL retour arrière incomplet; relancer : 28_relay.sh disable --apply" >&2
    exit 1
  }
  echo "RELAY_RESULT=PASS action=disable"
  if [[ "$(claw_daily_py state "$RUNTIME_ROOT" 2>/dev/null || true)" == native ]]; then
    echo "OpenClaw est la seule interface quotidienne : sans relais, utiliser le terminal," >&2
    echo "ou revenir à l'Atelier : ./menu.sh --action bascule-disable --apply" >&2
  fi
  exit 0
fi

GATEWAY_STATE="$(claw_relay_py state "$RUNTIME_ROOT")"
if [[ "$ACTION" == passwords ]]; then
  [[ "$GATEWAY_STATE" == on ]] || { echo "Relais non activé" >&2; exit 2; }
else
  [[ "$GATEWAY_STATE" == off ]] || {
    echo "Relais déjà activé, ou authentification du Gateway inattendue (état : $GATEWAY_STATE); rien n'a été changé" >&2
    echo "Pour revenir à l'état précédent : 28_relay.sh disable --apply" >&2
    exit 2
  }
  # shellcheck disable=SC1091
  source /etc/os-release
  [[ "$ID" == fedora && "$VERSION_ID" == 45 ]] || { echo "Fedora 45 requis" >&2; exit 2; }
  [[ "$(getenforce)" == Enforcing ]] || { echo "SELinux Enforcing requis" >&2; exit 2; }
  # Every refusal comes before the first change.
  claw_relay_py patch-on "$RUNTIME_ROOT" >/dev/null
  [[ -x /usr/bin/caddy ]] || (umask 022; sudo dnf install -y caddy)
  [[ "$(getsebool httpd_can_network_connect)" == *"--> on" ]] || {
    echo "SELinux interdit à Caddy de joindre le Gateway. Réglage à décider vous-même :" >&2
    echo "  sudo setsebool -P httpd_can_network_connect on" >&2
    exit 2
  }
fi

ACCOUNTS="$(mktemp -d)"
trap 'rm -rf -- "$ACCOUNTS"' EXIT
claw_relay_py accounts "$ACCOUNTS"

if [[ "$ACTION" == passwords ]]; then
  claw_relay_install_accounts "$ACCOUNTS"
  sudo systemctl restart clawfedora-relay.service
  claw_relay_answers || { echo "RELAY_RESULT=FAIL le relais ne répond pas" >&2; exit 1; }
  echo "RELAY_RESULT=PASS action=passwords"
  exit 0
fi

# The installed Caddy must understand this very configuration, before any system change.
install -m 0600 -- "$(claw_repo_root)/config/relay/Caddyfile" "$ACCOUNTS/Caddyfile"
/usr/bin/caddy validate --adapter caddyfile --config "$ACCOUNTS/Caddyfile" >/dev/null 2>&1 || {
  echo "Cette version de Caddy refuse la configuration du relais (2.8 ou plus récente requise); rien n'a été activé" >&2
  exit 2
}

claw_relay_enable_or_undo "$RUNTIME_ROOT" "$ACCOUNTS" || exit 1
echo "RELAY_RESULT=PASS action=enable"
echo "  tous les jours : http://10.77.0.2:18790  (identifiant : quotidien)"
echo "  administrateur : http://10.77.0.3:18791  (identifiant : admin)"
