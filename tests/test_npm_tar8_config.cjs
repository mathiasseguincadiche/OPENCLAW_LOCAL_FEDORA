"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");
const { isolatedConfig, debugLog } = require("../scripts/validation/smoke_npm_tar8_prototype.cjs");

test("user and global configuration have distinct canonical paths in each tree", (t) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "npm-tar8-config-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const files = [];
  for (const label of ["baseline", "candidate"]) {
    const work = path.join(root, label);
    const home = path.join(work, "home");
    fs.mkdirSync(home, { recursive: true });
    const config = isolatedConfig(work, home);
    for (const file of Object.values(config)) {
      assert.equal(fs.readFileSync(file, "utf8"), "");
      files.push(fs.realpathSync(file));
    }
    assert.throws(() => isolatedConfig(work, home), { code: "EEXIST" });
  }
  assert.equal(new Set(files).size, 4);
});

test("debug capture is bounded and ignores unrelated files", (t) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "npm-debug-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  assert.equal(debugLog(root), "");
  const dir = path.join(root, "_logs");
  fs.mkdirSync(dir);
  fs.writeFileSync(path.join(dir, "unrelated.txt"), "not a debug log");
  assert.equal(debugLog(root), "");
  fs.writeFileSync(path.join(dir, "2026-12-03T20_00_00_000Z-debug-0.log"),
    "a".repeat(20000) + "terminal stack");
  const result = debugLog(root);
  assert.equal(Buffer.byteLength(result), 16384);
  assert.ok(result.endsWith("terminal stack"));
});
