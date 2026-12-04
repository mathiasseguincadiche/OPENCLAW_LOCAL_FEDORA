#!/usr/bin/env bash
# Shared offline staging engine. Caller must supply a network-isolated process.
set -Eeuo pipefail
umask 077
[[ $# == 6 && "$(id -u)" != 0 ]]
repo="$1"
delivery="$2"
reviewed="$3"
home="$4"
evidence="$5"
stage="$6"
# A network namespace with no external interfaces is mandatory, including CI.
for nic in /sys/class/net/*; do
  [[ "$(basename "$nic")" == lo ]] || {
    echo "NPM_CANDIDATE_STAGE=REFUSED network interface present" >&2
    exit 2
  }
done
[[ ! -e "$stage" && ! -L "$stage" ]]
mkdir -m 700 "$stage"
cp "$delivery/package.json" "$delivery/package-lock.json" "$stage/"
cp -a "$delivery/rebuild-inputs" "$stage/"
touch "$home/user.npmrc" "$home/global.npmrc"
node_path="$(command -v node)"
run_npm() {
  local cli="$1"
  shift
  env -i HOME="$home" PATH="$(dirname "$node_path"):/usr/bin:/bin" CI=true \
    npm_config_cache="$home/cache" \
    npm_config_userconfig="$home/user.npmrc" npm_config_globalconfig="$home/global.npmrc" \
    "$node_path" "$cli" "$@"
}
cd "$stage"
run_npm "$reviewed/bin/npm-cli.js" ci --offline --ignore-scripts --no-audit --no-fund \
  --engine-strict --registry=https://registry.npmjs.org/ --allow-git=none \
  --allow-remote=all --allow-file=all --update-notifier=false
run_npm "$reviewed/bin/npm-cli.js" ls --all --offline --json > "$evidence/staged-tree.json"
python3 -I "$repo/scripts/validation/qualify_npm_tar8_closure.py" installed \
  --source "$stage" --reviewed "$reviewed" --evidence "$evidence"
echo "NPM_CANDIDATE_STAGE=PASS deployment_approved=false"
