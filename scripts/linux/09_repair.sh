#!/usr/bin/env bash
# Rôle       : Réparer : sauvegarde, validation, diagnostic OpenClaw, redéploiement, reconfiguration, redémarrage, santé.
# Usage      : 09_repair.sh [--apply]
# Effets     : sans --apply : affiche le plan en sept étapes (REPAIR_DRY_RUN=PASS). Avec --apply : modifie la configuration ; refusé pendant une génération.
# Prérequis  : installation existante ; OpenClaw trouvable (claw_openclaw_bin).
# Appelé par : ./menu.sh --action repair
set -Eeuo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
LINUX="$REPO_ROOT/scripts/linux"
# shellcheck source=scripts/linux/lib/runtime.sh
source "$LINUX/lib/runtime.sh"

APPLY=0
[[ "${1:-}" == "--apply" ]] && APPLY=1
RUNTIME_ROOT="$(claw_runtime_root)"

cat <<EOF
REPAIR_PLAN runtime=$RUNTIME_ROOT
  1. create backup
  2. validate repository/lifecycle contracts
  3. run OpenClaw doctor
  4. redeploy managed agent workspaces
  5. re-render/apply the OpenClaw configuration
  6. restart gateway preserving managed definition
  7. run health
EOF

if ((APPLY == 0)); then
  echo "REPAIR_DRY_RUN=PASS"
  exit 0
fi

python3 -I "$REPO_ROOT/scripts/validation/check_runtime_quarantine.py"

# No repair while a generation runs: the configuration must not change under it (A04).
# The lock is held until the end and reused by the backup and configuration steps.
claw_lock_worker
"$LINUX/08_backup_restore.sh" backup
# Repair revalidates and reinstalls the pinned candidate, never registry npm.
bash "$LINUX/15_verified_installer.sh" openclaw --apply
PYTHON="$(claw_python)"
if "$PYTHON" -c 'import clawfedora' >/dev/null 2>&1; then
  "$PYTHON" -m clawfedora.cli --root "$REPO_ROOT" validate
  "$PYTHON" -m clawfedora.ops_cli --root "$REPO_ROOT" validate-lifecycle
else
  PYTHONPATH="$REPO_ROOT/src${PYTHONPATH:+:$PYTHONPATH}" "$PYTHON" -m clawfedora.cli --root "$REPO_ROOT" validate
  PYTHONPATH="$REPO_ROOT/src${PYTHONPATH:+:$PYTHONPATH}" "$PYTHON" -m clawfedora.ops_cli --root "$REPO_ROOT" validate-lifecycle
fi

# The managed CLI, found even from a fresh terminal whose PATH lacks ~/.openclaw/bin.
python3 -I "$REPO_ROOT/scripts/validation/check_runtime_quarantine.py" --installed
OPENCLAW="$(claw_openclaw_bin)" || { echo "REPAIR_RESULT=FAIL openclaw absent" >&2; exit 2; }
[[ "$OPENCLAW" == "$HOME/.openclaw/bin/openclaw" ]] || exit 2
unset OPENCLAW_CONFIG_PATH
OPENCLAW_STATE_DIR="$(claw_openclaw_state)"
export OPENCLAW_STATE_DIR
export OLLAMA_API_KEY="ollama-local"
"$OPENCLAW" doctor --non-interactive
"$LINUX/02_deploy_agents.sh"
"$LINUX/03_configure_openclaw.sh" --apply
"$LINUX/11_daily_profile.sh" configure-gateway --apply
claw_retire_webui
systemctl --user restart openclaw-gateway.service
"$LINUX/07_health.sh"

echo "REPAIR_RESULT=PASS"
