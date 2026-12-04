#!/usr/bin/env bash
# Disposable Fedora 45 qualification only; never invoke against a real user prefix.
set -Eeuo pipefail

[[ "$(id -u)" != 0 && $# == 0 ]]
source /etc/os-release
[[ "$ID" == fedora && "$VERSION_ID" == 45 ]]
[[ -d /inputs/closure && -d /inputs/reviewed && -d /inputs/cache && -d /inputs/evidence ]]
# The Docker invocation provides a read-only root and no network.
# Refuse direct execution outside the disposable qualification filesystem.
[[ -f /.dockerenv && -r /repo/scripts/validation/qualify_npm_tar8_closure.py ]]
python3 -I /repo/scripts/validation/check_node_engine.py
node --version

scratch="$(mktemp -d /tmp/clawfedora-release-XXXXXXXX)"
trap 'rm -rf -- "$scratch"' EXIT
prefix="$scratch/prefix"
stage="$prefix/releases/.staged"
home="$scratch/home"
evidence="$scratch/evidence"
mkdir -p "$stage" "$home" "$evidence" "$prefix/bin"
chmod 700 "$scratch" "$home" "$evidence"
cp /inputs/closure/package.json /inputs/closure/package-lock.json "$stage/"
cp -a /inputs/closure/rebuild-inputs "$stage/"
cp -a /inputs/cache "$home/cache"
cp /inputs/evidence/{closure-lock,portable-archive,local-inputs,parallel-reviewed-canonical}.json "$evidence/"
touch "$home/user.npmrc" "$home/global.npmrc"

node_path="$(command -v node)"
reviewed_cli="/inputs/reviewed/bin/npm-cli.js"
run_npm() {
  local cli="$1"
  shift
  env -i HOME="$home" PATH=/usr/bin:/bin CI=true \
    npm_config_cache="$home/cache" \
    npm_config_userconfig="$home/user.npmrc" npm_config_globalconfig="$home/global.npmrc" \
    "$node_path" "$cli" "$@"
}
verify_installed() {
  python3 -I /repo/scripts/validation/qualify_npm_tar8_closure.py installed \
    --source "$1" --reviewed /inputs/reviewed --evidence "$evidence"
}
# Install only the same frozen closure, not the distribution npm from PATH.
cd "$stage"
run_npm "$reviewed_cli" ci --offline --ignore-scripts --no-audit --no-fund \
  --engine-strict --registry=https://registry.npmjs.org/ --allow-git=none \
  --allow-remote=all --allow-file=all --update-notifier=false
run_npm "$reviewed_cli" ls --all --offline --json > "$evidence/fedora-tree.json"
verify_installed "$stage"
printf '%s\n' 'FEDORA45_PORTABLE_CLOSURE=PASS'

# Rehearse a release layout that retains its manifest, lock and local archive.
# Do not exercise or authorize the existing quarantined production installer.
cd "$scratch"
release="$prefix/releases/candidate"
mv -- "$stage" "$release"
cd "$release"
run_npm "$release/node_modules/npm/bin/npm-cli.js" ls --all --offline --json \
  > "$evidence/fedora-relocated-tree.json"
verify_installed "$release"

# An inert marker represents the previous release, never vulnerable npm.
# Switch a single relative pointer atomically; simulate post-switch failure.
mkdir "$prefix/releases/previous-fixture"
printf '%s\n' 'previous' > "$prefix/releases/previous-fixture/marker"
ln -s releases/previous-fixture "$prefix/current"
ln -s ../current/node_modules/.bin/openclaw "$prefix/bin/openclaw"
switch_release() {
  case "$1" in
    candidate|previous-fixture) ;;
    *) return 2 ;;
  esac
  ln -s "releases/$1" "$prefix/.next"
  mv -T -- "$prefix/.next" "$prefix/current"
}
switch_release candidate
test -x "$prefix/bin/openclaw"
test "$(readlink "$prefix/current")" = releases/candidate
switch_release previous-fixture
test "$(cat "$prefix/current/marker")" = previous
test ! -e "$prefix/bin/openclaw"
switch_release candidate
test -x "$prefix/bin/openclaw"
printf '%s\n' 'FEDORA45_RELEASE_RELOCATION_ROLLBACK_REHEARSAL=PASS'

plugin="$release/node_modules/@openclaw/parallel-plugin"
test -d "$plugin" && test ! -L "$plugin"
test -f "$plugin/openclaw.plugin.json" && test ! -L "$plugin/openclaw.plugin.json"
jq -e '.name == "@openclaw/parallel-plugin" and .version == "2026.12.1"' "$plugin/package.json"
jq -S . "$plugin/openclaw.plugin.json" > "$evidence/fedora-parallel-manifest.json"
cmp "$evidence/parallel-reviewed-canonical.json" "$evidence/fedora-parallel-manifest.json"
mkdir -m 700 "$home/state" "$home/workspace"
run_claw() {
  env -i HOME="$home" PATH="$prefix/bin:$release/node_modules/.bin:/usr/bin:/bin" \
    OPENCLAW_STATE_DIR="$home/state" CI=true NO_COLOR=1 \
    "$prefix/bin/openclaw" "$@"
}
run_claw --version | tee "$evidence/fedora-openclaw-version.txt"
grep -Eq '(^|[^0-9])2026\.12\.1([^0-9]|$)' "$evidence/fedora-openclaw-version.txt"
run_claw setup --baseline --workspace "$home/workspace"
run_claw config validate --json > "$evidence/fedora-config-before.json"
run_claw plugins list --json > "$evidence/fedora-parallel-before.json"
if ! jq -e '.plugins[]? | select(.id == "parallel")' "$evidence/fedora-parallel-before.json"; then
  run_claw plugins install --link "$plugin" --force --accept-capabilities
fi
run_claw plugins list --json > "$evidence/fedora-parallel-linked.json"
if ! jq -e '.plugins[]? | select(.id == "parallel" and .enabled == true)' \
  "$evidence/fedora-parallel-linked.json"; then
  run_claw plugins enable parallel --accept-capabilities
fi
run_claw plugins inspect parallel --runtime --json > "$evidence/fedora-parallel-inspect.json"
jq -e '.plugin.enabled == true and .plugin.status == "loaded"' "$evidence/fedora-parallel-inspect.json"
run_claw config validate --json > "$evidence/fedora-config-final.json"
# No runtime activation, package publication, or quarantine change.
printf '%s\n' 'FEDORA45_OPENCLAW_PARALLEL_OFFLINE=PASS deployment_approved=false'
