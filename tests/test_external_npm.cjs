"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");
const { inspect, atLeastMinimum } = require("../scripts/validation/inspect_external_npm.cjs");

function fixture(t, tarVersion) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "external-npm-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const npm = path.join(root, "node_modules/npm");
  const tar = path.join(root, "node_modules/tar");
  const npmEntry = path.join(npm, "bin/npm-cli.js");
  const npxEntry = path.join(npm, "bin/npx-cli.js");
  fs.mkdirSync(path.dirname(npmEntry), { recursive: true });
  fs.mkdirSync(tar, { recursive: true });
  fs.writeFileSync(path.join(npm, "package.json"), JSON.stringify({
    name: "npm", version: "12.2.3",
  }));
  fs.writeFileSync(path.join(tar, "package.json"), JSON.stringify({
    name: "tar", version: tarVersion, main: "index.js",
  }));
  // Execution of any fixture package is a test failure.
  for (const file of [npmEntry, npxEntry, path.join(tar, "index.js")]) {
    fs.writeFileSync(file, 'throw new Error("package executed");\n');
  }
  return { root, npmEntry, npxEntry, tar };
}

test("correctly resolves an external tar package without executing it", (t) => {
  const f = fixture(t, "8.0.5");
  const report = inspect(f.npmEntry, f.npxEntry, []);
  assert.equal(report.assessment, "CANDIDATE_REQUIRES_AUDIT");
  assert.equal(report.cli.npm.tar.version, "8.0.5");
  assert.equal(report.cli.npx.tar.version, "8.0.5");
  assert.equal(report.package_code_executed, false);
  assert.equal(report.deployment_approved, false);
});

test("vulnerable external CLI tar blocks the candidate", (t) => {
  const f = fixture(t, "7.5.22");
  assert.equal(inspect(f.npmEntry, f.npxEntry, []).assessment, "BLOCKED_TAR_VERSION");
});

test("additional vulnerable RPM-listed copy cannot be silently ignored", (t) => {
  const f = fixture(t, "8.0.5");
  const other = path.join(f.root, "other/node_modules/tar");
  fs.mkdirSync(other, { recursive: true });
  const file = path.join(other, "package.json");
  fs.writeFileSync(file, '{"name":"tar","version":"7.5.22"}');
  const report = inspect(f.npmEntry, f.npxEntry, [file]);
  assert.equal(report.assessment, "BLOCKED_TAR_VERSION");
  assert.equal(report.packages.filter((p) => p.name === "tar").length, 2);
});

test("unresolved CLI and malformed RPM manifest stay inconclusive", (t) => {
  const f = fixture(t, "8.0.5");
  assert.equal(inspect(f.npmEntry, "/missing-npx", []).assessment, "INCONCLUSIVE");
  const file = path.join(f.root, "other/tar/package.json");
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, '{"name":"tar","version":"8.0.5-beta"}');
  assert.equal(inspect(f.npmEntry, f.npxEntry, [file]).assessment, "INCONCLUSIVE");
});

test("strict minimum version comparison", () => {
  for (const value of ["7.5.24", "8.0.4"]) assert.equal(atLeastMinimum(value), false);
  for (const value of ["8.0.5", "8.1.0", "9.0.0"]) assert.equal(atLeastMinimum(value), true);
  assert.throws(() => atLeastMinimum("8.0.5-rc.1"));
});
