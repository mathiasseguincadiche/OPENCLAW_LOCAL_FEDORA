#!/usr/bin/env bash
# Rôle       : Ouvrir une conversation OpenClaw dans ce terminal, et approuver ce terminal une fois.
# Usage      : 26_terminal.sh [open [RÔLE] | devices | approve IDENTIFIANT]
# Effets     : open et devices : aucun changement du poste. approve : autorise l'appareil nommé, et lui seul.
# Prérequis  : runtime géré installé ; Gateway démarré ; utilisateur non root.
# Appelé par : ./menu.sh --action terminal | terminal-devices
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=scripts/linux/lib/runtime.sh
source "$SCRIPT_DIR/lib/runtime.sh"

usage() { echo "Usage: 26_terminal.sh [open [RÔLE] | devices | approve IDENTIFIANT]" >&2; exit 2; }

ACTION="${1:-open}"
VALUE="${2:-}"
[[ $# -le 2 ]] || usage
case "$ACTION" in
  open)
    VALUE="${VALUE:-chef-operations}"
    case "$VALUE" in
      chef-operations|architecte-solutions|ingenieur-devops|ingenieur-securite) ;;
      expert-recherche|redacteur-pedagogique|auditeur-qualite) ;;
      *) echo "Rôle inconnu : $VALUE" >&2; exit 2 ;;
    esac
    ;;
  devices) [[ -z "$VALUE" ]] || usage ;;
  # The exact request, never "the latest": another client may have asked meanwhile.
  approve)
    [[ "$VALUE" =~ ^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$ ]] || {
      echo "Identifiant complet de la demande requis (voir : 26_terminal.sh devices)" >&2; exit 2;
    }
    ;;
  *) usage ;;
esac
((EUID != 0)) || { echo "Compte Fedora normal requis" >&2; exit 2; }

RUNTIME_ROOT="$(claw_runtime_root)"
claw_require_storage "$RUNTIME_ROOT"
OPENCLAW="$(claw_openclaw_bin)" || { echo "OpenClaw absent : ./menu.sh --action install" >&2; exit 2; }

# Same environment boundary as the worker. No --local: every turn goes through the Gateway,
# so through the admission and the human approvals.
case "$ACTION" in
  # Relay on: the TUI, unlike the CLI, does not read the local password in the configuration
  # (measured on 2026.12.7, G05-T6b). OpenClaw documents this variable for it.
  open)
    PASSWORD="$(PYTHONPATH="$(claw_repo_root)/src" "$(claw_python)" -m clawfedora.relay \
      local-password "$RUNTIME_ROOT")"
    [[ -z "$PASSWORD" ]] || export OPENCLAW_GATEWAY_PASSWORD="$PASSWORD"
    unset PASSWORD
    claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" tui --session "agent:$VALUE:main"
    ;;
  devices) claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" devices list ;;
  approve) claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" devices approve "$VALUE" ;;
esac
