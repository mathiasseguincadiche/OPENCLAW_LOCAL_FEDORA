#!/usr/bin/env bash
# Rôle       : Enregistrer, retirer ou lister les jetons GitHub et Notion des conversations OpenClaw.
# Usage      : 27_remote_tokens.sh [status | set NOM | remove NOM]
# Effets     : status : aucun. set : demande le jeton sans l'afficher, fichier privé. remove : supprime ce fichier.
# Prérequis  : runtime géré installé ; utilisateur non root.
# Appelé par : ./menu.sh --action remote-tokens
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd -P)"
# shellcheck source=scripts/linux/lib/runtime.sh
source "$SCRIPT_DIR/lib/runtime.sh"

usage() {
  echo "Usage: 27_remote_tokens.sh [status | set NOM | remove NOM]" >&2
  echo "NOM : github-lecture, github-ecriture, notion-lecture ou notion-ecriture" >&2
  exit 2
}

ACTION="${1:-status}"
case "$ACTION" in
  status) [[ $# -le 1 ]] || usage ;;
  # A token is never an argument: it would stay in the shell history and in the process list.
  set|remove)
    [[ $# -eq 2 ]] || usage
    case "$2" in github-lecture|github-ecriture|notion-lecture|notion-ecriture) ;; *) usage ;; esac
    ;;
  *) usage ;;
esac
((EUID != 0)) || { echo "Compte Fedora normal requis" >&2; exit 2; }

RUNTIME_ROOT="$(claw_runtime_root)"
claw_require_storage "$RUNTIME_ROOT"
OPENCLAW_LOCAL_FEDORA_ROOT="$RUNTIME_ROOT" \
  PYTHONPATH="$REPO_ROOT/src${PYTHONPATH:+:$PYTHONPATH}" \
  "$(claw_python)" -m clawfedora.remote_tokens "$@"
