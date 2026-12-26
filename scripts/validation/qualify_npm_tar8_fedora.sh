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
mkdir -p "$prefix/releases" "$home" "$evidence" "$prefix/bin"
chmod 700 "$scratch" "$prefix" "$prefix/releases" "$home" "$evidence"
cp -a /inputs/cache "$home/cache"
cp /inputs/evidence/{closure-lock,portable-archive,parallel-reviewed-canonical}.json "$evidence/"
bash /repo/scripts/validation/stage_npm_tar8_candidate.sh \
  /repo /inputs/closure /inputs/reviewed "$home" "$evidence" "$stage"

node_path="$(command -v node)"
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
printf '%s\n' 'FEDORA45_PORTABLE_CLOSURE=PASS'

# Rehearse a release layout that retains its manifest, lock and local archive.
# Do not exercise or authorize the existing quarantined production installer.
cd "$scratch"
release_name="candidate-$(python3 -I -c 'import uuid; print(uuid.uuid4().hex)')"
release="$prefix/releases/$release_name"
mv -- "$stage" "$release"
cd "$release"
run_npm "$release/node_modules/npm/bin/npm-cli.js" ls --all --offline --json \
  > "$evidence/fedora-relocated-tree.json"
verify_installed "$release"

# Use the actual atomic transaction, never the legacy installation.
python3 -I - "$prefix" "$release_name" "$evidence" <<'PY'
import os
import runpy
import subprocess
import sys
from pathlib import Path

prefix, name, evidence = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
pointer = runpy.run_path("/repo/scripts/validation/npm_tar8_release_pointer.py")
def validate(path):
    subprocess.run([
        sys.executable, "-I", "/repo/scripts/validation/qualify_npm_tar8_closure.py",
        "installed", "--source", str(path), "--reviewed", "/inputs/reviewed",
        "--evidence", str(evidence),
    ], check=True)
def fail(path):
    raise RuntimeError("injected post-switch failure")
def health(path):
    cli = path / "node_modules/.bin/openclaw"
    if not os.access(cli, os.X_OK):
        raise RuntimeError("CLI missing")
try:
    pointer["activate"](prefix, name, validate, fail)
except RuntimeError as exc:
    if str(exc) != "injected post-switch failure":
        raise
else:
    raise RuntimeError("failure injection was not observed")
assert pointer["current"](prefix) is None
pointer["activate"](prefix, name, validate, health)
assert pointer["current"](prefix) == name
PY
ln -s ../current/node_modules/.bin/openclaw "$prefix/bin/openclaw"
test -x "$prefix/bin/openclaw"
printf '%s\n' 'FEDORA45_RELEASE_RELOCATION_ROLLBACK_REHEARSAL=PASS'

plugin="$release/node_modules/@openclaw/parallel-plugin"
test -d "$plugin" && test ! -L "$plugin"
test -f "$plugin/openclaw.plugin.json" && test ! -L "$plugin/openclaw.plugin.json"
version="$(python3 -I /repo/scripts/validation/openclaw_version.py)"
jq -e --arg version "$version" '.name == "@openclaw/parallel-plugin" and .version == $version' "$plugin/package.json"
jq -S . "$plugin/openclaw.plugin.json" > "$evidence/fedora-parallel-manifest.json"
cmp "$evidence/parallel-reviewed-canonical.json" "$evidence/fedora-parallel-manifest.json"
mkdir -m 700 "$home/state" "$home/workspace"
run_claw() {
  env -i HOME="$home" PATH="$prefix/bin:$release/node_modules/.bin:/usr/bin:/bin" \
    OPENCLAW_STATE_DIR="$home/state" CI=true NO_COLOR=1 \
    "$prefix/bin/openclaw" "$@"
}
run_claw --version | tee "$evidence/fedora-openclaw-version.txt"
grep -Eq "(^|[^0-9])${version//./\\.}([^0-9]|\$)" "$evidence/fedora-openclaw-version.txt"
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
# Reuse the production activation implementation, on a separate disposable
# prefix, with the exact installed tree. No managed HOME or real service.
python3 -I - "$release" "$scratch/managed-fixture" <<'PY'
import runpy
import sys
from pathlib import Path
activation = runpy.run_path("/repo/scripts/validation/activate_npm_tar8_candidate.py")
source, prefix = Path(sys.argv[1]), Path(sys.argv[2])
name = activation["install"](source, prefix)
assert (prefix / "bin/openclaw").resolve().is_relative_to(prefix / "releases" / name)
assert (prefix / "lib/node_modules/@openclaw/parallel-plugin/package.json").is_file()
activation["verify_active"](prefix)
print("FEDORA45_MANAGED_LAYOUT_ACTIVATION=PASS deployment_approved=false")
PY
# No runtime activation, package publication, or quarantine change.
printf '%s\n' 'FEDORA45_OPENCLAW_PARALLEL_OFFLINE=PASS deployment_approved=false'
