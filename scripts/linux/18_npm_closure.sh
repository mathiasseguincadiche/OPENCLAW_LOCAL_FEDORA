#!/usr/bin/env bash
# Rôle       : Installer l'arbre npm d'OpenClaw à partir du verrou, de façon atomique.
# Usage      : 18_npm_closure.sh [--apply | --verify-candidate <directory> | --stage-candidate <directory>]
# Effets     : sans --apply : DRY_RUN seulement. Avec --apply : installe dans un répertoire temporaire, contrôle les versions, puis remplace l'arbre actif ; refuse un préfixe lié par lien symbolique.
# Prérequis  : utilisateur non root ; Node.js compatible avec OpenClaw ; npm.
# Appelé par : 06_install.sh
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# shellcheck source=scripts/linux/lib/runtime.sh
source "$SCRIPT_DIR/lib/runtime.sh"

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
  echo "Usage: 18_npm_closure.sh [--apply]" >&2
  exit 2
}
[[ $# -le 1 ]] || { echo "Arguments supplémentaires refusés" >&2; exit 2; }
REPO_ROOT="$(claw_repo_root)"
RUNTIME_ROOT="$(claw_runtime_root)"
LOCK_ROOT="$REPO_ROOT/config/npm-runtime"
PREFIX="$HOME/.openclaw"
OPENCLAW_PIN="$(claw_pin openclaw version)"
echo "NPM_CLOSURE_PLAN version=$OPENCLAW_PIN method=npm-ci integrity=sha512 prefix=$PREFIX"

[[ "${1:-}" == --apply ]] || { echo "NPM_CLOSURE_DRY_RUN=PASS"; exit 0; }
python3 -I "$REPO_ROOT/scripts/validation/check_runtime_quarantine.py"
((EUID != 0)) || { echo "NPM_CLOSURE_RESULT=REFUSED root interdit" >&2; exit 2; }
claw_require_storage "$RUNTIME_ROOT"
command -v npm >/dev/null 2>&1 || { echo "npm requis" >&2; exit 127; }
command -v node >/dev/null 2>&1 || { echo "node requis" >&2; exit 127; }
python3 -I "$REPO_ROOT/scripts/validation/check_node_engine.py" || {
  echo "NPM_CLOSURE_RESULT=REFUSED version Node.js incompatible avec OpenClaw" >&2; exit 2;
}
PYTHON="$(claw_python)"
"$PYTHON" "$REPO_ROOT/scripts/validation/check_dependency_artifact_locks.py"

# Reuse the user prefix of the historical verified global installation.
# npm GLOBAL mode does not honour a project lockfile, so use local npm ci in
# a private staging folder and move the fully verified node_modules tree.
[[ ! -L "$PREFIX" && ! -L "$PREFIX/lib" && ! -L "$PREFIX/bin" ]] || {
  echo "NPM_CLOSURE_RESULT=REFUSED préfixe lié" >&2; exit 2;
}
install -d -m 0700 "$PREFIX" "$PREFIX/lib" "$PREFIX/bin"
LIVE="$PREFIX/lib/node_modules"
[[ ! -L "$LIVE" ]] || { echo "NPM_CLOSURE_RESULT=REFUSED arbre npm lié" >&2; exit 2; }
STAGE="$(mktemp -d "$PREFIX/lib/.clawfedora-npm-XXXXXXXX")"
OLD=""
SWAPPED=0
cleanup() {
  local rc="$?"
  if ((rc != 0 && SWAPPED == 1)); then
    rm -rf -- "$LIVE"
    if [[ -n "$OLD" && -d "$OLD" ]]; then mv -- "$OLD" "$LIVE"; fi
  fi
  rm -rf -- "$STAGE"
  if ((rc == 0)) && [[ -n "$OLD" && -d "$OLD" ]]; then rm -rf -- "$OLD"; fi
}
trap cleanup EXIT

install -m 0600 "$LOCK_ROOT/package.json" "$STAGE/package.json"
install -m 0600 "$LOCK_ROOT/package-lock.json" "$STAGE/package-lock.json"
npm ci --prefix "$STAGE" --ignore-scripts --no-audit --no-fund --engine-strict
npm ls --all --prefix "$STAGE" >/dev/null
STAGED_CLI="$STAGE/node_modules/.bin/openclaw"
[[ -x "$STAGED_CLI" ]] || { echo "NPM_CLOSURE_RESULT=REFUSED CLI absent" >&2; exit 2; }
VER="$("$STAGED_CLI" --version 2>/dev/null | head -n1)"
ACTUAL="$(claw_extract_openclaw_version "$VER" || true)"
[[ "$ACTUAL" == "$OPENCLAW_PIN" ]] || {
  echo "NPM_CLOSURE_RESULT=REFUSED version OpenClaw incorrecte" >&2; exit 2;
}
[[ -d "$STAGE/node_modules/@openclaw/parallel-plugin" ]] || {
  echo "NPM_CLOSURE_RESULT=REFUSED plugin Parallel absent" >&2; exit 2;
}

if [[ -e "$LIVE" ]]; then
  OLD="$PREFIX/lib/.clawfedora-previous-$PPID-$$"
  [[ ! -e "$OLD" ]] || { echo "NPM_CLOSURE_RESULT=REFUSED sauvegarde existante" >&2; exit 2; }
  mv -- "$LIVE" "$OLD"
fi
SWAPPED=1
mv -- "$STAGE/node_modules" "$LIVE"
if [[ -L "$PREFIX/bin/openclaw" ]]; then
  [[ "$(readlink "$PREFIX/bin/openclaw")" == "../lib/node_modules/.bin/openclaw" ]] ||
    rm -- "$PREFIX/bin/openclaw"
elif [[ -e "$PREFIX/bin/openclaw" ]]; then
  echo "NPM_CLOSURE_RESULT=REFUSED CLI existante non liée" >&2
  exit 2
fi
[[ -e "$PREFIX/bin/openclaw" ]] ||
  ln -s ../lib/node_modules/.bin/openclaw "$PREFIX/bin/openclaw"
npm ls --global --all --prefix "$PREFIX" >/dev/null
VER="$("$PREFIX/bin/openclaw" --version 2>/dev/null | head -n1)"
ACTUAL="$(claw_extract_openclaw_version "$VER" || true)"
[[ "$ACTUAL" == "$OPENCLAW_PIN" ]] || {
  echo "NPM_CLOSURE_RESULT=REFUSED mauvaise version après installation" >&2; exit 2;
}
echo "NPM_CLOSURE_RESULT=PASS version=$ACTUAL integrity=registry-lock"
