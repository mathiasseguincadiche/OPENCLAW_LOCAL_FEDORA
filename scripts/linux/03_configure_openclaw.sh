#!/usr/bin/env bash
# Rôle       : Générer et appliquer la configuration OpenClaw (sept agents, politique des outils).
# Usage      : 03_configure_openclaw.sh [--apply]
# Effets     : sans --apply : plan seulement. Avec --apply : modifie la configuration d'OpenClaw et vérifie les sept agents.
# Prérequis  : OpenClaw installé à la version exacte attendue ; /data monté.
# Appelé par : ./menu.sh --action configure-openclaw ; 06_install.sh ; 09_repair.sh
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=scripts/linux/lib/runtime.sh
source "$SCRIPT_DIR/lib/runtime.sh"

APPLY=0
OPENCLAW_PIN="$(claw_pin openclaw version)"
PARALLEL_PIN="$OPENCLAW_PIN"

usage() {
  cat <<'EOF'
Usage: 03_configure_openclaw.sh [--apply]

Dry-run par défaut. --apply exécute la validation et l'application du patch OpenClaw.
EOF
}

while (($#)); do
  case "$1" in
    --apply) APPLY=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "ERREUR: argument inconnu: $1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

REPO_ROOT="$(claw_repo_root)"
RUNTIME_ROOT="$(claw_runtime_root)"
PYTHON="$(claw_python)"
STATE_ROOT="$(claw_openclaw_state)"
GENERATED_ROOT="$RUNTIME_ROOT/runtime/generated"
SYSTEM_WORKSPACE="$RUNTIME_ROOT/workspaces/system"
PATCH_PATH="$GENERATED_ROOT/openclaw.patch.json"
SCHEMA_PATH="$GENERATED_ROOT/openclaw.schema.json"

printf 'OPENCLAW_CONFIG_PLAN runtime=%s state=%s\n' "$RUNTIME_ROOT" "$STATE_ROOT"
printf '  openclaw exact pin: %s\n' "$OPENCLAW_PIN"
printf '  parallel pin: %s\n' "$PARALLEL_PIN"
printf '  workspaces: %s\n' "$RUNTIME_ROOT/workspaces"
printf '  patch: %s\n' "$PATCH_PATH"
printf '  schema: %s\n' "$SCHEMA_PATH"
printf '  sequence: version -> verify-models -> plugin -> schema -> agents -> render -> patch-dry-run -> apply -> validate -> agents-list\n'

if ((APPLY == 0)); then
  echo "DRY_RUN=PASS -- aucune configuration OpenClaw modifiée."
  exit 0
fi

python3 -I "$REPO_ROOT/scripts/validation/check_runtime_quarantine.py" --installed
claw_lock_worker
OPENCLAW="$(claw_openclaw_bin || true)"
[[ "$OPENCLAW" == "$HOME/.openclaw/bin/openclaw" ]] || { echo "ERREUR: candidat OpenClaw géré requis." >&2; exit 2; }
command -v jq >/dev/null 2>&1 || { echo "ERREUR: jq requis." >&2; exit 127; }

OPENCLAW_VERSION_TEXT="$(claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" --version 2>/dev/null | head -n1)"
OPENCLAW_VERSION="$(claw_extract_openclaw_version "$OPENCLAW_VERSION_TEXT" || true)"
[[ "$OPENCLAW_VERSION" == "$OPENCLAW_PIN" ]] || {
  echo "ERREUR: OpenClaw exactement $OPENCLAW_PIN requis; détecté: ${OPENCLAW_VERSION_TEXT:-inconnu}" >&2
  exit 2
}

"$PYTHON" -m clawfedora.ops_cli --root "$REPO_ROOT" --runtime-root "$RUNTIME_ROOT" models --verify
"$PYTHON" -m clawfedora.ops_cli --root "$REPO_ROOT" --runtime-root "$RUNTIME_ROOT" backup
mkdir -p "$STATE_ROOT" "$GENERATED_ROOT" "$SYSTEM_WORKSPACE"

if [[ ! -f "$STATE_ROOT/openclaw.json" ]]; then
  claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" setup --baseline --workspace "$SYSTEM_WORKSPACE"
fi

if ! claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" config validate --json >/dev/null; then
  claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" doctor --fix --non-interactive
  claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" config validate --json >/dev/null
fi

# Parallel must be loaded from the same vetted npm-ci tree as OpenClaw.
# Never invoke the registry-backed plugin update/install path here.
PARALLEL_LOCAL="$HOME/.openclaw/lib/node_modules/@openclaw/parallel-plugin"
[[ -f "$PARALLEL_LOCAL/package.json" ]] || {
  echo "ERREUR: plugin Parallel verrouillé absent du npm-ci" >&2
  exit 2
}
"$PYTHON" "$REPO_ROOT/scripts/validation/check_dependency_artifact_locks.py"
# Review exact capabilities before granting consent; no registry plugin installation.
[[ -f "$PARALLEL_LOCAL/openclaw.plugin.json" && ! -L "$PARALLEL_LOCAL/openclaw.plugin.json" ]]
jq -S . "$PARALLEL_LOCAL/openclaw.plugin.json" | cmp - <(jq -S . "$REPO_ROOT/config/npm-tar8-candidate/parallel-manifest.json")
PLUGIN_JSON="$(claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" plugins list --json)"
if ! jq -e '.plugins[]? | select(.id == "parallel")' >/dev/null <<<"$PLUGIN_JSON"; then
  claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" plugins install --link "$PARALLEL_LOCAL" --force --accept-capabilities
fi
PLUGIN_JSON="$(claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" plugins list --json)"
if [[ "$(jq -r '.plugins[]? | select(.id == "parallel") | .enabled' <<<"$PLUGIN_JSON" | head -n1)" != "true" ]]; then
  claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" plugins enable parallel --accept-capabilities
fi
claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" plugins inspect parallel --runtime --json | jq -e . >/dev/null

# Deploy only our reviewed, dependency-free plugin to a private managed path.
"$PYTHON" - "$REPO_ROOT" "$RUNTIME_ROOT" <<'PYCODE'
import shutil, sys
from pathlib import Path
source = Path(sys.argv[1]) / "plugins/clawfedora-toolkit"
destination = Path(sys.argv[2]) / "runtime/extensions/clawfedora-toolkit"
for path in [destination, *destination.parents]:
    if path.is_symlink(): raise SystemExit("Plugin lié interdit")
destination.mkdir(parents=True, exist_ok=True)
destination.chmod(0o750)
for name in ("package.json", "openclaw.plugin.json", "index.mjs"):
    target = destination / name
    if target.is_symlink(): raise SystemExit("Fichier plugin lié interdit")
    shutil.copyfile(source / name, target)
    target.chmod(0o640)
PYCODE

claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" config schema | tee "$SCHEMA_PATH" | jq -e . >/dev/null
"$PYTHON" -m clawfedora.cli --root "$REPO_ROOT" agents deploy --runtime-root "$RUNTIME_ROOT"
"$PYTHON" -m clawfedora.cli --root "$REPO_ROOT" openclaw render \
  --runtime-root "$RUNTIME_ROOT" --output "$PATCH_PATH"

# Retire the legacy cloud gateway before updating the local-only configuration.
systemctl --user disable --now clawfedora-cloud-gateway.service 2>/dev/null || true

# Preserve retired entries temporarily: the native SDK removes only their config records.
"$PYTHON" - "$PATCH_PATH" <<'PYCODE'
import json, sys
from pathlib import Path
from clawfedora.openclaw_config import prepare_migration_patch
path = Path(sys.argv[1])
payload = prepare_migration_patch(json.loads(path.read_text()))
path.write_text(json.dumps(payload, indent=2) + "\n")
PYCODE

claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" config patch --file "$PATCH_PATH" --dry-run
claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" config patch --file "$PATCH_PATH"
claw_agent_exec "$RUNTIME_ROOT" node "$REPO_ROOT/scripts/linux/retire_managed_agents.mjs" "$OPENCLAW"
claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" config validate --json | jq -e . >/dev/null
claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" plugins inspect clawfedora-toolkit --runtime --json | jq -e '
  .plugin.enabled == true and .plugin.status == "loaded" and
  (.plugin.toolNames | sort) ==
  (["clawfedora_artifact", "clawfedora_browser_proposal", "clawfedora_check", "clawfedora_ci_report", "clawfedora_diagram", "clawfedora_drawio_catalog", "clawfedora_doc_links", "clawfedora_doc_review", "clawfedora_github_audit", "clawfedora_impact", "clawfedora_lab_request", "clawfedora_sandbox_iterate", "clawfedora_sandbox_validate", "clawfedora_lint", "clawfedora_notion_audit", "clawfedora_notion_inventory", "clawfedora_notion_studio_check", "clawfedora_outline", "clawfedora_project", "clawfedora_search", "clawfedora_tool_status"] | sort)
' >/dev/null
AGENTS_JSON="$(claw_agent_exec "$RUNTIME_ROOT" "$OPENCLAW" agents list --json)"
AGENT_COUNT="$(
  jq -r '
    if type == "array" then length
    elif (.agents? | type) == "array" then (.agents | length)
    elif (.list? | type) == "array" then (.list | length)
    else 0
    end
  ' <<<"$AGENTS_JSON"
)"
[[ "$AGENT_COUNT" -eq 7 ]] || {
  echo "ERREUR: OpenClaw n'expose pas exactement 7 agents après application (count=$AGENT_COUNT)." >&2
  exit 2
}

echo "OPENCLAW_CONFIG_RESULT=PASS agents=7 openclaw=$OPENCLAW_VERSION"
