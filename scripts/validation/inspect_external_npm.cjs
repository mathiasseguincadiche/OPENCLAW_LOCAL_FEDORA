"use strict";

// Inspect Fedora's installed CLI and RPM-listed manifests, never load npm or tar.
const fs = require("node:fs");
const path = require("node:path");
const { createRequire } = require("node:module");

const MIN_TAR = [8, 0, 5];
const VERSION = /^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/;
const MAX_MANIFEST = 256 * 1024;

function versionParts(value) {
  if (typeof value !== "string" || !VERSION.test(value)) {
    throw new Error("Noncanonical package version");
  }
  const parts = value.split(".").map(Number);
  if (!parts.every(Number.isSafeInteger)) throw new Error("Invalid version");
  return parts;
}

function readManifest(file, expected) {
  const resolved = fs.realpathSync(file);
  const stat = fs.statSync(resolved);
  if (!stat.isFile() || stat.size <= 0 || stat.size > MAX_MANIFEST) {
    throw new Error("Manifest is not a bounded regular file");
  }
  const value = JSON.parse(fs.readFileSync(resolved, "utf8"));
  if (value.name !== expected) throw new Error("Unexpected package identity");
  versionParts(value.version);
  return { path: resolved, name: expected, version: value.version };
}

function ownerManifest(entry, expected) {
  let directory = path.dirname(fs.realpathSync(entry));
  while (true) {
    const file = path.join(directory, "package.json");
    if (fs.existsSync(file)) {
      // The nearest manifest may be an internal module scope.
      const stat = fs.statSync(file);
      if (!stat.isFile() || stat.size > MAX_MANIFEST) {
        throw new Error("Invalid enclosing manifest");
      }
      const value = JSON.parse(fs.readFileSync(file, "utf8"));
      if (value.name === expected) return readManifest(file, expected);
      if (value.name) throw new Error("Unexpected enclosing package");
    }
    const parent = path.dirname(directory);
    if (parent === directory) throw new Error("Package root not found");
    directory = parent;
  }
}

function atLeastMinimum(version) {
  const parts = versionParts(version);
  for (let index = 0; index < MIN_TAR.length; index += 1) {
    if (parts[index] !== MIN_TAR[index]) return parts[index] > MIN_TAR[index];
  }
  return true;
}

function inspect(npmPath, npxPath, rpmPaths) {
  const issues = [];
  const manifests = new Map();
  function remember(value) {
    manifests.set(value.path, value);
    return value;
  }
  function probe(label, fn) {
    try {
      return fn();
    } catch (error) {
      issues.push({ label, reason: String(error.message) });
      return null;
    }
  }
  const cli = {};
  for (const [label, command] of [["npm", npmPath], ["npx", npxPath]]) {
    cli[label] = probe(label, () => {
      const entry = fs.realpathSync(command);
      const npm = remember(ownerManifest(entry, "npm"));
      // Resolve from the CLI entry without importing or executing tar.
      const tarEntry = createRequire(entry).resolve("tar");
      const tar = remember(ownerManifest(tarEntry, "tar"));
      return { command, entry, npm, tar, tar_entry: tarEntry };
    });
  }
  if (cli.npm && cli.npx && cli.npm.npm.path !== cli.npx.npm.path) {
    issues.push({ label: "cli", reason: "npm and npx resolve to different package roots" });
  }
  for (const file of [...new Set(rpmPaths)].sort()) {
    const match = /\/(npm|tar)\/package\.json$/.exec(file);
    if (match) probe(file, () => remember(readManifest(file, match[1])));
  }
  const packages = [...manifests.values()].sort((a, b) => a.path.localeCompare(b.path));
  const tarCopies = packages.filter((item) => item.name === "tar");
  const blocked = tarCopies.some((item) => !atLeastMinimum(item.version));
  const assessment = blocked
    ? "BLOCKED_TAR_VERSION"
    : issues.length || tarCopies.length === 0
      ? "INCONCLUSIVE"
      : "CANDIDATE_REQUIRES_AUDIT";
  return {
    schema: 1,
    node_version: process.version,
    cli,
    packages,
    issues,
    assessment,
    package_code_executed: false,
    strict_audit: "NOT_RUN",
    compatibility_tested: false,
    deployment_approved: false,
  };
}

if (require.main === module) {
  const [npmPath, npxPath, rpmList, output] = process.argv.slice(2);
  if (!npmPath || !npxPath || !rpmList || !output) {
    throw new Error("Usage: inspect_external_npm.cjs npm npx rpm-list output");
  }
  const paths = fs.readFileSync(rpmList, "utf8").split(/\r?\n/).filter(Boolean);
  const report = inspect(npmPath, npxPath, paths);
  fs.writeFileSync(output, JSON.stringify(report, null, 2) + "\n");
  console.log(JSON.stringify(report));
}

module.exports = { inspect, atLeastMinimum };
