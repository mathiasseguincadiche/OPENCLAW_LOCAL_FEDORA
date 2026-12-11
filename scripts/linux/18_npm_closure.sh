#!/usr/bin/env bash
# Rôle       : Installer l'arbre npm d'OpenClaw à partir du verrou, de façon atomique.
# Usage      : 18_npm_closure.sh [--apply | --check-prefix | --verify-candidate <directory> | --stage-candidate <directory>]
# Effets     : --apply est bloqué par la quarantaine ; après autorisation, staging et activation transactionnelle du candidat.
# Prérequis  : utilisateur non root ; Node.js compatible avec OpenClaw ; npm.
# Appelé par : 06_install.sh
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=scripts/linux/lib/runtime.sh
source "$SCRIPT_DIR/lib/runtime.sh"

check_prefix() {
  python3 -I - "$(claw_repo_root)" "$HOME/.openclaw" <<'PY'
import runpy
import sys
from pathlib import Path
probe = runpy.run_path(str(Path(sys.argv[1]) / "scripts/validation/activate_npm_tar8_candidate.py"))
probe["layout"](Path(sys.argv[2]), create=False)
PY
}

if [[ "${1:-}" == --check-prefix ]]; then
  [[ $# -eq 1 ]] || { echo "Usage: 18_npm_closure.sh --check-prefix" >&2; exit 2; }
  check_prefix
  exit 0
fi

# Prepare a verified candidate in a fresh private directory without changing
# the live prefix or profile. The quarantine still forbids --apply.
if [[ "${1:-}" == --stage-candidate ]]; then
  [[ $# -eq 2 ]] || { echo "Usage: 18_npm_closure.sh --stage-candidate <directory>" >&2; exit 2; }
  ((EUID != 0)) || { echo "NPM_CANDIDATE=REFUSED root interdit" >&2; exit 2; }
  REPO_ROOT="$(claw_repo_root)"
  # shellcheck source=/dev/null
  source /etc/os-release
  [[ "$ID" == fedora && "$VERSION_ID" == 45 ]] || { echo "Fedora 45 requis" >&2; exit 2; }
  for tool in node curl unshare python3; do command -v "$tool" >/dev/null; done
  python3 -I "$REPO_ROOT/scripts/validation/check_node_engine.py"
  WORK="$(mktemp -d /tmp/clawfedora-candidate-XXXXXXXX)"
  trap 'rm -rf -- "$WORK"' EXIT
  umask 077
  python3 -I "$REPO_ROOT/scripts/validation/prepare_npm_tar8_delivery.py" export \
    --source "$2" --destination "$WORK/delivery"
  python3 -I "$REPO_ROOT/scripts/validation/prepare_npm_tar8_delivery.py" verify \
    --source "$WORK/delivery" --destination "$WORK/reviewed" --evidence "$WORK/evidence"
  curl --disable --fail --silent --show-error --proto '=https' --max-time 60 \
    --max-filesize 16000000 --header 'Content-Type: application/json' \
    --data-binary "@$WORK/evidence/closure-audit-request.json" \
    https://registry.npmjs.org/-/npm/v1/security/advisories/bulk \
    -o "$WORK/evidence/closure-audit-response.json"
  python3 -I "$REPO_ROOT/scripts/validation/qualify_npm_tar8_closure.py" assess \
    --source "$WORK/delivery" --evidence "$WORK/evidence"
  mkdir -m 700 "$WORK/home"
  node_path="$(command -v node)"
  env -i HOME="$WORK/home" PATH=/usr/bin:/bin \
    "$node_path" "$REPO_ROOT/scripts/validation/seed_npm_tar8_cache.cjs" \
    "$WORK/delivery/package-lock.json" "$WORK/home/cache/_cacache" \
    "$WORK/reviewed/node_modules/cacache"
  # No fallback to a network-enabled install or to the distribution npm.
  env -i HOME="$WORK/home" PATH=/usr/bin:/bin \
    unshare --user --map-current-user --net -- \
    bash "$REPO_ROOT/scripts/validation/stage_npm_tar8_candidate.sh" \
    "$REPO_ROOT" "$WORK/delivery" "$WORK/reviewed" "$WORK/home" "$WORK/evidence" "$WORK/staged"
  # Preserve the private staged candidate only after all checks succeed.
  trap - EXIT
  printf 'NPM_CANDIDATE_STAGED path=%s deployment_approved=false\n' "$WORK/staged"
  exit 0
fi

# Verification-only path: no package code, user prefix, services or active lock
# are touched. This is intentionally available while deployment is quarantined.
if [[ "${1:-}" == --verify-candidate ]]; then
  [[ $# -eq 2 ]] || { echo "Usage: 18_npm_closure.sh --verify-candidate <directory>" >&2; exit 2; }
  ((EUID != 0)) || { echo "NPM_CANDIDATE=REFUSED root interdit" >&2; exit 2; }
  REPO_ROOT="$(claw_repo_root)"
  VERIFY_ROOT="$(mktemp -d)"
  trap 'rm -rf -- "$VERIFY_ROOT"' EXIT
  python3 -I "$REPO_ROOT/scripts/validation/prepare_npm_tar8_delivery.py" verify \
    --source "$2" --destination "$VERIFY_ROOT/reviewed" --evidence "$VERIFY_ROOT/evidence"
  # A fresh strict audit is required; a delivered report cannot authorize this.
  curl --disable --fail --silent --show-error --proto '=https' --max-time 60 \
    --max-filesize 16000000 --header 'Content-Type: application/json' \
    --data-binary "@$VERIFY_ROOT/evidence/closure-audit-request.json" \
    https://registry.npmjs.org/-/npm/v1/security/advisories/bulk \
    -o "$VERIFY_ROOT/evidence/closure-audit-response.json"
  python3 -I "$REPO_ROOT/scripts/validation/qualify_npm_tar8_closure.py" assess \
    --source "$2" --evidence "$VERIFY_ROOT/evidence"
  echo "NPM_CANDIDATE_VERIFICATION=PASS deployment_approved=false"
  exit 0
fi

[[ "${1:-}" == --apply || $# -eq 0 ]] || {
  echo "Usage: 18_npm_closure.sh [--apply | --check-prefix | --verify-candidate DIR | --stage-candidate DIR]" >&2
  exit 2
}
[[ $# -le 1 ]] || { echo "Arguments supplémentaires refusés" >&2; exit 2; }
REPO_ROOT="$(claw_repo_root)"
RUNTIME_ROOT="$(claw_runtime_root)"
PREFIX="$HOME/.openclaw"
OPENCLAW_PIN="$(claw_pin openclaw version)"
echo "NPM_CLOSURE_PLAN version=$OPENCLAW_PIN method=verified-offline-candidate prefix=$PREFIX"

[[ "${1:-}" == --apply ]] || { echo "NPM_CLOSURE_DRY_RUN=PASS"; exit 0; }
python3 -I "$REPO_ROOT/scripts/validation/check_runtime_quarantine.py"
((EUID != 0)) || { echo "NPM_CLOSURE_RESULT=REFUSED root interdit" >&2; exit 2; }
claw_require_storage "$RUNTIME_ROOT"
claw_lock_worker
# Candidate delivery must be placed explicitly by the operator on managed storage.
DELIVERY="$RUNTIME_ROOT/runtime/downloads/npm-tar8-candidate"
[[ -d "$DELIVERY" && ! -L "$DELIVERY" ]] || {
  echo "NPM_CLOSURE_RESULT=REFUSED candidat vérifié absent: $DELIVERY" >&2; exit 2;
}
check_prefix
# Reuse the qualified staging path with fresh strict audit. Capture only its
# final private location; validate the shape before using or cleaning it.
OUTPUT="$(bash "$SCRIPT_DIR/18_npm_closure.sh" --stage-candidate "$DELIVERY")"
printf '%s\n' "$OUTPUT"
STAGED="$(printf '%s\n' "$OUTPUT" | sed -n 's/^NPM_CANDIDATE_STAGED path=\(\/tmp\/clawfedora-candidate-[A-Za-z0-9]\{8\}\/staged\) deployment_approved=false$/\1/p')"
[[ -n "$STAGED" && -d "$STAGED" && ! -L "$STAGED" ]] || {
  echo "NPM_CLOSURE_RESULT=REFUSED staging absent" >&2; exit 2;
}
WORK="$(dirname "$STAGED")"
trap 'rm -rf -- "$WORK"' EXIT
LOAD_STATE="$(systemctl --user show -p LoadState --value openclaw-gateway.service)"
if [[ "$LOAD_STATE" != not-found ]]; then
  systemctl --user stop openclaw-gateway.service
  ACTIVE_STATE="$(systemctl --user show -p ActiveState --value openclaw-gateway.service)"
  [[ "$ACTIVE_STATE" == inactive || "$ACTIVE_STATE" == failed ]] || {
    echo "NPM_CLOSURE_RESULT=REFUSED gateway actif" >&2; exit 2;
  }
fi
# The activation transaction itself uses the same rootless network isolation.
unshare --user --map-current-user --net -- \
  python3 -I "$REPO_ROOT/scripts/validation/activate_npm_tar8_candidate.py" \
  --staged "$STAGED" --prefix "$PREFIX"
echo "NPM_CLOSURE_RESULT=PASS version=$OPENCLAW_PIN integrity=qualified-candidate"
