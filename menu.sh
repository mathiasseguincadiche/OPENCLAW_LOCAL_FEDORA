#!/usr/bin/env bash
set -Eeuo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
LINUX="$REPO_ROOT/scripts/linux"
# shellcheck source=scripts/linux/lib/runtime.sh
# shellcheck disable=SC1091
source "$LINUX/lib/runtime.sh"

ACTION="status"
APPLY=0
PURGE_DATA=0
CONTEXT=""

usage() {
  cat <<'EOF_USAGE'
Atelier IA local — Infrastructure & OPS · centre de contrôle

Usage: ./menu.sh --action ACTION [--apply] [--purge-data] [--context N]

Sans --apply, une action qui modifie le système affiche seulement ce qu'elle ferait.

Installer et utiliser:
  precheck              Pré-check matériel, OS, disque et dépendances (lecture seule)
  install                Pré-check puis installation complète
  health                 Vérifier les services (rapport détaillé)
  quick-check            Vérification courte : Qwen/Ornith/Gemma, B580, Atelier, projets
  acceptance-atelier     Trois discussions synthétiques et un fichier de recette local
  acceptance-plan        Plan de réception globale, sans essai ni modification
  acceptance-source      Contrats du dépôt, sans test du poste
  acceptance-inspect     Précontrôle du poste installé, sans inférence
  acceptance-32k         Réception des modèles locaux près de 32K (--apply explicite)
  context-probe          Mesurer si le contexte tient sur le GPU, et la vitesse
                         (--context 8192|16384|32768|65536 pour comparer une autre taille)
  gpu-profile-status     Lire le profil GPU configuré (sans inférence)
  gpu-reference          Cache f16, Flash Attention désactivé
  gpu-flash              Candidat Flash Attention + f16
  gpu-q8                 Candidat Flash Attention + q8_0
  atelier-install        Installer l'interface unique native
  atelier-start|atelier-stop|atelier-status  Piloter l'interface Atelier
  atelier-key            Afficher la clé de session (terminal opérateur uniquement)
  terminal               Discuter avec un rôle dans ce terminal (OpenClaw)
  terminal-devices       Appareils qui demandent l'accès, et appareils déjà approuvés
  remote-tokens          Jetons GitHub et Notion : présents ou absents, sans les lire
  relay-status           Relais du navigateur : activé ou non (deux identités séparées)
  relay-enable           L'activer : Caddy, réseau privé, mots de passe (plan sans --apply)
  relay-disable          Revenir au jeton du Gateway, sans supprimer de données
  bascule-status         Interface de tous les jours : Atelier, ou OpenClaw seul
  bascule-enable         OpenClaw seul : archive et sauvegarde vérifiées, Atelier arrêté
  bascule-disable        Revenir à l'Atelier, avec ses discussions
  web-status             Mode Web désiré (ne certifie pas le réseau)
  web-private            Couper la recherche Web des sept rôles, appliquer et vérifier
  web-connected          Réactiver volontairement la recherche Web des rôles
  dashboard              Ouvrir l'atelier Projets dans ce terminal
  gaming                 Libérer le GPU pour jouer
  daily                  Reprendre les services IA

Entretenir:
  backup                 Sauvegarder l'état, les projets et les workspaces
  atelier-history-export Copier les discussions de l'Atelier dans une archive en lecture seule
  atelier-history-check  Contrôler cette archive, sans rien modifier
  uncertain-status       Générations dont la fin n'est pas attestée
  uncertain-recover      Les archiver sans rien relancer (Gateway arrêté, --apply)
  upgrade                Passer aux versions prévues par le dépôt
  night-watch            Veille en lecture seule : versions, disque, preuves (--apply enregistre)
  night-watch-install    Programmer la veille chaque nuit à 03:30 (minuteur utilisateur)
  night-watch-remove     Retirer le minuteur de veille
  night-watch-status     Prochaine exécution de la veille
  repair                 Sauvegarde, reconfiguration et vérification
  uninstall              Désinstaller; --purge-data supprime aussi les données

Diagnostiquer:
  status                 Fichiers de configuration + audit du poste
  validate               Vérifier la cohérence des fichiers de configuration
  audit                  Audit Fedora et B580, non bloquant
  check-system           Contrôle Fedora, GNOME et matériel
  check-gpu              Contrôle B580, pilote xe et Vulkan

Étapes d'installation, utiles séparément pour dépanner:
  bootstrap              Paquets Fedora, dossiers et environnement Python
  models                 Télécharger Qwen, Ornith et Gemma
  agents                 Déployer les consignes des sept rôles
  configure-openclaw     Appliquer la configuration OpenClaw
EOF_USAGE
}

while (($#)); do
  case "$1" in
    --action)
      shift
      [[ $# -gt 0 ]] || { echo "ERREUR: --action exige une valeur" >&2; exit 2; }
      ACTION="$1"
      ;;
    --apply) APPLY=1 ;;
    --purge-data) PURGE_DATA=1 ;;
    --context)
      shift
      [[ $# -gt 0 ]] || { echo "ERREUR: --context exige une valeur" >&2; exit 2; }
      CONTEXT="$1"
      ;;
    -h|--help) usage; exit 0 ;;
    *) echo "ERREUR: argument inconnu: $1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

PYTHON="$(claw_python)"
run_module() {
  local module="$1"
  shift
  if "$PYTHON" -c 'import clawfedora' >/dev/null 2>&1; then
    "$PYTHON" -m "clawfedora.$module" --root "$REPO_ROOT" "$@"
  else
    PYTHONPATH="$REPO_ROOT/src${PYTHONPATH:+:$PYTHONPATH}" \
      "$PYTHON" -m "clawfedora.$module" --root "$REPO_ROOT" "$@"
  fi
}
run_cli() { run_module cli "$@"; }
run_ops() { run_module ops_cli "$@"; }

# Run a script, adding --apply only when it was requested.
with_apply() {
  local script="$1"
  shift
  local -a args=("$@")
  ((APPLY == 0)) || claw_require_storage "$(claw_runtime_root)"
  ((APPLY == 1)) && args+=(--apply)
  "$LINUX/$script" "${args[@]}"
}

case "$ACTION" in
  precheck) "$LINUX/19_preinstall_check.sh" ;;
  install)
    ((APPLY == 0)) || "$LINUX/19_preinstall_check.sh"
    with_apply 06_install.sh
    ;;
  health) "$LINUX/07_health.sh" ;;
  quick-check)
    claw_require_storage "$(claw_runtime_root)"
    export PATH="$HOME/.openclaw/bin:$HOME/.local/bin:$PATH"
    PYTHONPATH="$REPO_ROOT/src${PYTHONPATH:+:$PYTHONPATH}" "$PYTHON" \
      "$REPO_ROOT/scripts/validation/quick_smoke.py" --root "$REPO_ROOT" \
      --runtime-root "$(claw_runtime_root)"
    ;;
  acceptance-atelier)
    if ((APPLY == 0)); then
      echo "ACCEPTANCE_ATELIER_PLAN=three-synthetic-discussions local-artifact web-private-required"
      exit 0
    fi
    PYTHONPATH="$REPO_ROOT/src${PYTHONPATH:+:$PYTHONPATH}" "$PYTHON" \
      "$REPO_ROOT/scripts/validation/atelier_smoke.py" --root "$REPO_ROOT" \
      --runtime-root "$(claw_runtime_root)" --apply
    ;;
  acceptance-plan|acceptance-source)
    ((APPLY == 0)) || { echo "ERREUR: aucun --apply pour ce contrôle" >&2; exit 2; }
    args=()
    [[ "$ACTION" != acceptance-source ]] || args+=(--source)
    run_module acceptance_campaign "${args[@]}"
    ;;
  acceptance-inspect)
    ((APPLY == 0)) || { echo "ERREUR: aucun --apply pour ce contrôle" >&2; exit 2; }
    run_module acceptance_campaign --inspect --runtime-root "$(claw_runtime_root)"
    ;;
  acceptance-32k)
    if ((APPLY == 0)); then
      echo "ACCEPTANCE_32K_PLAN=quick-check + near-limit 32768 context, --apply required"
      exit 0
    fi
    claw_require_storage "$(claw_runtime_root)"
    PYTHONPATH="$REPO_ROOT/src${PYTHONPATH:+:$PYTHONPATH}" "$PYTHON" \
      "$REPO_ROOT/scripts/validation/quick_smoke.py" --root "$REPO_ROOT" \
      --runtime-root "$(claw_runtime_root)"
    run_ops --runtime-root "$(claw_runtime_root)" context-probe --context 32768 \
      --fill-ratio 0.90 --verify-near-limit --apply
    ;;
  context-probe)
    args=(--runtime-root "$(claw_runtime_root)" context-probe)
    [[ -z "$CONTEXT" ]] || args+=(--context "$CONTEXT")
    ((APPLY == 1)) && args+=(--apply)
    run_ops "${args[@]}"
    ;;
  night-watch)
    args=(run)
    ((APPLY == 0)) || args+=(--apply)
    bash "$LINUX/25_night_watch.sh" "${args[@]}"
    ;;
  night-watch-install|night-watch-remove|night-watch-status)
    args=("${ACTION#night-watch-}")
    ((APPLY == 0)) || args+=(--apply)
    bash "$LINUX/25_night_watch.sh" "${args[@]}"
    ;;
  gpu-profile-status)
    bash "$LINUX/24_gpu_profiles.sh" status
    ;;
  gpu-reference|gpu-flash|gpu-q8)
    args=("${ACTION#gpu-}")
    ((APPLY == 0)) || args+=(--apply)
    bash "$LINUX/24_gpu_profiles.sh" "${args[@]}"
    ;;
  atelier-key) run_cli dashboard --access-key ;;
  atelier-install|atelier-start|atelier-stop|atelier-status)
    args=("${ACTION#atelier-}")
    ((APPLY == 0)) || { claw_require_storage "$(claw_runtime_root)"; args+=(--apply); }
    bash "$LINUX/21_atelier.sh" "${args[@]}"
    ;;
  terminal) bash "$LINUX/26_terminal.sh" open ;;
  terminal-devices) bash "$LINUX/26_terminal.sh" devices ;;
  remote-tokens) bash "$LINUX/27_remote_tokens.sh" status ;;
  relay-status) bash "$LINUX/28_relay.sh" status ;;
  relay-enable|relay-disable)
    args=("${ACTION#relay-}")
    ((APPLY == 0)) || args+=(--apply)
    bash "$LINUX/28_relay.sh" "${args[@]}"
    ;;
  bascule-status) bash "$LINUX/29_bascule.sh" status ;;
  bascule-enable|bascule-disable)
    args=("${ACTION#bascule-}")
    ((APPLY == 0)) || args+=(--apply)
    bash "$LINUX/29_bascule.sh" "${args[@]}"
    ;;
  atelier-history-export|atelier-history-check)
    run_ops --runtime-root "$(claw_runtime_root)" atelier-history "${ACTION#atelier-history-}"
    ;;
  uncertain-status|uncertain-recover)
    RUNTIME_ROOT="$(claw_runtime_root)"
    claw_require_storage "$RUNTIME_ROOT"
    VERB=status
    if [[ "$ACTION" == uncertain-recover && "$APPLY" == 1 ]]; then VERB=recover; fi
    OPENCLAW_LOCAL_FEDORA_ROOT="$RUNTIME_ROOT" \
      PYTHONPATH="$REPO_ROOT/src${PYTHONPATH:+:$PYTHONPATH}" \
      "$PYTHON" -m clawfedora.native_admission "$VERB"
    ;;
  web-status|web-private|web-connected)
    args=()
    ((APPLY == 0)) || args+=(--apply)
    bash "$LINUX/17_web_access.sh" "${ACTION#web-}" "${args[@]}"
    ;;
  dashboard) claw_require_storage "$(claw_runtime_root)"; run_cli dashboard --serve ;;
  gaming) with_apply 11_daily_profile.sh gaming ;;
  daily) with_apply 11_daily_profile.sh daily ;;
  backup) "$LINUX/08_backup_restore.sh" backup ;;
  upgrade) with_apply 12_upgrade.sh ;;
  repair) with_apply 09_repair.sh ;;
  uninstall)
    args=()
    ((PURGE_DATA == 1)) && args+=(--purge-data)
    with_apply 10_uninstall.sh "${args[@]}"
    ;;
  status)
    run_cli validate
    run_ops validate-lifecycle
    "$LINUX/01_audit_host.sh"
    ;;
  validate)
    run_cli validate
    run_ops validate-lifecycle
    ;;
  audit) "$LINUX/01_audit_host.sh" ;;
  check-system) "$LINUX/04_check_hardware.sh" system ;;
  check-gpu) "$LINUX/04_check_hardware.sh" gpu ;;
  bootstrap) with_apply 00_bootstrap.sh ;;
  models) with_apply 05_provision_models.sh ;;
  agents) "$LINUX/02_deploy_agents.sh" ;;
  configure-openclaw) with_apply 03_configure_openclaw.sh ;;
  *) echo "ERREUR: action inconnue: $ACTION" >&2; usage >&2; exit 2 ;;
esac
