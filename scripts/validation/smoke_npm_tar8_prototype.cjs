"use strict";

// Execute only on an isolated runner, against locally generated trusted fixtures.
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { createRequire } = require("node:module");

function isolatedConfig(work, home) {
  const user = path.join(home, ".npmrc");
  const global = path.join(work, "global.npmrc");
  fs.writeFileSync(user, "", { flag: "wx" });
  fs.writeFileSync(global, "", { flag: "wx" });
  return { npm_config_userconfig: user, npm_config_globalconfig: global };
}

// Read bounded diagnostics from the isolated, synthetic fixture cache only.
function debugLog(cache) {
  const directory = path.join(cache, "_logs");
  if (!fs.existsSync(directory)) return "";
  const logs = fs.readdirSync(directory).filter(name => /^\d{4}-.*-debug-\d+\.log$/.test(name)).sort();
  if (!logs.length) return "";
  const file = path.join(directory, logs.at(-1));
  const fd = fs.openSync(file, fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW);
  try {
    const stat = fs.fstatSync(fd);
    if (!stat.isFile()) return "";
    const bytes = Math.min(stat.size, 16384);
    const buffer = Buffer.alloc(bytes);
    fs.readSync(fd, buffer, 0, bytes, stat.size - bytes);
    return buffer.toString("utf8");
  } finally {
    fs.closeSync(fd);
  }
}

function run(root, label) {
  const tree = path.join(root, label);
  const work = path.join(root, "work-" + label);
  const home = path.join(work, "home");
  const fixture = path.join(work, "fixture");
  const app = path.join(work, "app");
  fs.mkdirSync(home, { recursive: true });
  fs.mkdirSync(fixture);
  fs.mkdirSync(app);
  const writeJson = (file, value) => fs.writeFileSync(file, JSON.stringify(value) + "\n");
  writeJson(path.join(fixture, "package.json"), {
    name: "clawfedora-local-fixture", version: "1.0.0", main: "index.js",
  });
  fs.writeFileSync(path.join(fixture, "index.js"), 'module.exports = "fixture-ok";\n');
  writeJson(path.join(app, "package.json"), {
    name: "clawfedora-local-app", version: "1.0.0", private: true,
  });
  const env = {
    PATH: path.dirname(process.execPath) + ":/usr/bin:/bin",
    HOME: home,
    LANG: "C.UTF-8",
    CI: "true",
    npm_config_cache: path.join(work, "cache"),
    ...isolatedConfig(work, home),
    npm_config_offline: "true",
    npm_config_ignore_scripts: "true",
    npm_config_audit: "false",
    npm_config_fund: "false",
    npm_config_update_notifier: "false",
    npm_config_loglevel: "silly",
  };
  const cli = path.join(tree, "bin/npm-cli.js");
  const cases = [];
  function record(name, ok, detail) {
    cases.push({ name, ok, detail: String(detail).slice(0, 4000) });
    return ok;
  }
  function npm(name, cwd, args) {
    const result = spawnSync(process.execPath, [cli, ...args], {
      cwd, env, encoding: "utf8", timeout: 60000, maxBuffer: 1024 * 1024,
    });
    const ok = result.status === 0 && !result.error;
    record(name, ok, result.error || (result.stdout + "\n" + result.stderr));
    if (!ok) {
      cases.at(-1).exit_status = result.status;
      cases.at(-1).signal = result.signal;
      cases.at(-1).debug_log = debugLog(env.npm_config_cache);
    }
    return ok;
  }
  const resolutions = [];
  const expected = label === "baseline" ? "7.5.22" : "8.1.12";
  for (const consumer of ["npm", "pacote", "node-gyp", "libnpmdiff"]) {
    try {
      const manifest = consumer === "npm" ? path.join(tree, "package.json") :
        path.join(tree, "node_modules", consumer, "package.json");
      const req = createRequire(manifest);
      const entry = fs.realpathSync(req.resolve("tar/package.json"));
      const target = fs.realpathSync(path.join(tree, "node_modules/tar/package.json"));
      const version = JSON.parse(fs.readFileSync(entry, "utf8")).version;
      resolutions.push({ consumer, entry, version });
      record("resolve-" + consumer, entry === target && version === expected, version);
    } catch (error) {
      record("resolve-" + consumer, false, error.message);
    }
  }
  // Probe each API separately. A pending promise without active handles must
  // report a timeout rather than silently exit without explaining the failure.
  function api(name, source) {
    const script = [
      'const path = require("node:path");',
      'const fs = require("node:fs");',
      'const assert = require("node:assert/strict");',
      'const [tree, fixture, work, root] = process.argv.slice(1);',
      'const watchdog = setTimeout(() => {',
      '  console.error("API did not settle: " + process.argv[5]);',
      '  process.exitCode = 1; process.exit(1);',
      '}, 15000);',
      '(async () => {',
      source,
      '})().then(() => { clearTimeout(watchdog); console.log("API_OK"); }, err => {',
      '  clearTimeout(watchdog); console.error(err.stack || err); process.exitCode = 1;',
      '});',
    ].join("\n");
    const result = spawnSync(process.execPath, ["--unhandled-rejections=strict",
      "--trace-uncaught", "-e", script, tree, fixture, work, root, name], {
      cwd: fixture, env, encoding: "utf8", timeout: 20000, maxBuffer: 1024 * 1024,
    });
    record(name, result.status === 0 && !result.error && result.stdout.includes("API_OK"),
      result.error || (result.stdout + "\n" + result.stderr));
  }
  api("pacote-create-api", [
    'const pacote = require(path.join(tree, "node_modules/pacote"));',
    'const Arborist = require(path.join(tree, "node_modules/@npmcli/arborist"));',
    'const bytes = await pacote.tarball(fixture, { Arborist, offline: true,',
    '  ignoreScripts: true, allowDirectory: "all", _isRoot: true,',
    '  cache: path.join(work, "api-cache") });',
    'assert.ok(Buffer.isBuffer(bytes) && bytes.length > 0);',
    'const body = require("node:zlib").gunzipSync(bytes, { maxOutputLength: 65536 });',
    'assert.ok(body.includes(Buffer.from("fixture-ok")));',
  ].join("\n"));
  if (fs.existsSync(path.join(root, "independent-fixture.tgz"))) {
    api("npm-list-api", [
      'const { getContents } = require(path.join(tree, "lib/utils/tar.js"));',
      'const bytes = fs.readFileSync(path.join(root, "independent-fixture.tgz"));',
      'const manifest = { name: "clawfedora-extract-fixture", version: "1.0.0" };',
      'const result = await getContents(manifest, bytes);',
      'assert.equal(result.entryCount, 4);',
      'assert.equal(result.size, bytes.length);',
      'assert.ok(result.files.some(x => x.path === "cli.js" && x.size > 0));',
      'assert.ok(result.files.some(x => x.path === "package.json"));',
      'assert.equal(result.shasum, require("node:crypto").createHash("sha1").update(bytes).digest("hex"));',
    ].join("\n"));
  }
  api("pacote-patched-manifest-api", [
    'const pacote = require(path.join(tree, "node_modules/pacote"));',
    'const Arborist = require(path.join(tree, "node_modules/@npmcli/arborist"));',
    'const reader = require(path.join(root, "candidate/node_modules/tar"));',
    'const project = path.join(work, "patched-fixture"); fs.cpSync(fixture, project, { recursive: true });',
    'const manifest = path.join(project, "package.json");',
    'const pkg = JSON.parse(fs.readFileSync(manifest, "utf8"));',
    'pkg.patchedDependencies = { "example@1.0.0": "patches/example.patch" };',
    'const original = JSON.stringify(pkg, null, 2) + "\\n";',
    'fs.writeFileSync(manifest, original);',
    'fs.mkdirSync(path.join(project, "nested"));',
    'const nested = JSON.stringify({ name: "nested", patchedDependencies: { sentinel: "keep" } });',
    'fs.writeFileSync(path.join(project, "nested/package.json"), nested);',
    'const bytes = await pacote.tarball(project, { Arborist, offline: true,',
    '  ignoreScripts: true, allowDirectory: "all", _isRoot: true,',
    '  cache: path.join(work, "patched-cache") });',
    'const found = new Map();',
    'await reader.list({ input: bytes, strict: true, onEntry: async entry => {',
    '  if (entry.type !== "File") return;',
    '  assert.ok(!found.has(entry.path), "duplicate archive entry");',
    '  found.set(entry.path, Buffer.from(await entry.bytes()).toString("utf8"));',
    '} });',
    'const packed = JSON.parse(found.get("package/package.json"));',
    'const { patchedDependencies, ...expected } = pkg;',
    'assert.deepEqual(packed, expected);',
    'assert.equal(found.get("package/nested/package.json"), nested);',
    'assert.equal(found.get("package/index.js"), fs.readFileSync(path.join(project, "index.js"), "utf8"));',
    'assert.equal(fs.readFileSync(manifest, "utf8"), original);',
  ].join("\n"));
  api("libnpmdiff-directory-api", [
    'const diff = require(path.join(tree, "node_modules/libnpmdiff"));',
    'const other = path.join(work, "diff-fixture"); fs.cpSync(fixture, other, { recursive: true });',
    'fs.writeFileSync(path.join(other, "index.js"), "module.exports = \\"changed\\";\\n");',
    'const options = { offline: true, ignoreScripts: true, allowDirectory: "all",',
    '  cache: path.join(work, "diff-cache"), diffFiles: ["index.js"] };',
    'const result = await diff([fixture, other], options);',
    'assert.ok(result.includes("fixture-ok") && result.includes("changed"));',
    'assert.equal(await diff([fixture, other], { ...options, diffNameOnly: true }), "index.js");',
  ].join("\n"));
  api("libnpmdiff-installed-api", [
    'const diff = require(path.join(tree, "node_modules/libnpmdiff"));',
    'const installed = path.join(work, "node_modules/clawfedora-local-fixture");',
    'fs.mkdirSync(path.dirname(installed), { recursive: true });',
    'fs.cpSync(fixture, installed, { recursive: true });',
    'fs.writeFileSync(path.join(installed, "index.js"), "module.exports = \\"installed\\";\\n");',
    'const result = await diff([fixture, installed], { where: work, offline: true,',
    '  ignoreScripts: true, allowDirectory: "all", cache: path.join(work, "diff-cache"),',
    '  diffFiles: ["index.js"] });',
    'assert.ok(result.includes("fixture-ok") && result.includes("installed"));',
  ].join("\n"));
  api("node-gyp-local-header-api", [
    'const gypRoot = path.join(tree, "node_modules/node-gyp");',
    'const target = path.join(work, "headers");',
    'const archive = path.join(root, "node-header-fixture.tgz");',
    'const { spawnSync } = require("node:child_process");',
    'const result = spawnSync(process.execPath, [path.join(gypRoot, "bin/node-gyp.js"),',
    '  "install", "--target=24.22.3", "--tarball=" + archive, "--devdir=" + target],',
    '  { cwd: work, env: process.env, encoding: "utf8", timeout: 10000 });',
    'assert.equal(result.status, 0, result.stderr || String(result.error));',
    'const header = path.join(target, "24.22.3", "include/node/fixture.h");',
    'assert.equal(fs.readFileSync(header, "utf8"), "#define FIXTURE 1\\n");',
    'assert.ok(!fs.existsSync(path.join(target, "24.22.3", "include/node/ignored.txt")));',
    'assert.ok(fs.existsSync(path.join(target, "24.22.3", "installVersion")));',
  ].join("\n"));
  api("node-gyp-checksum-pipeline", [
    'const gypRoot = path.join(tree, "node_modules/node-gyp");',
    'const bytes = fs.readFileSync(path.join(root, "node-header-fixture.tgz"));',
    'const hash = require("node:crypto").createHash("sha256").update(bytes).digest("hex");',
    'const { Readable } = require("node:stream");',
    'let bad = false;',
    'const name = "node-v24.22.3-headers.tar.gz";',
    'const downloadPath = require.resolve(path.join(gypRoot, "lib/download.js"));',
    'require(downloadPath);',
    'require.cache[downloadPath].exports = { download: async (_, url) => {',
    '  if (url.endsWith("/" + name)) return { status: 200, body: Readable.from([bytes]) };',
    '  if (url.endsWith("/SHASUMS256.txt")) return { status: 200,',
    '    text: async () => (bad ? "0".repeat(64) : hash) + "  " + name + "\\n" };',
    '  throw new Error("unexpected simulated URL");',
    '} };',
    'const install = require(path.join(gypRoot, "lib/install.js"));',
    'const target = path.join(work, "simulated-download");',
    'const gyp = { opts: { target: "24.22.3", "dist-url": "https://fixture.invalid" },',
    '  devDir: target, package: require(path.join(gypRoot, "package.json")),',
    '  commands: { remove: async ([version]) => fs.rmSync(path.join(target, version),',
    '    { recursive: true, force: true }) } };',
    'await install(gyp, []);',
    'assert.equal(fs.readFileSync(path.join(target, "24.22.3/include/node/fixture.h"),',
    '  "utf8"), "#define FIXTURE 1\\n");',
    'bad = true;',
    'await assert.rejects(install(gyp, []), /not match remote/);',
    'assert.ok(!fs.existsSync(path.join(target, "24.22.3")));',
  ].join("\n"));
  npm("npm-version", work, ["--version"]);
  const packed = npm("npm-pack", fixture, ["pack", "--offline", "--ignore-scripts"]);
  const tgz = path.join(fixture, "clawfedora-local-fixture-1.0.0.tgz");
  if (packed && fs.existsSync(tgz)) {
    const installed = npm("npm-install-local", app, [
      "install", tgz, "--offline", "--ignore-scripts", "--no-audit", "--no-fund",
    ]);
    if (installed) {
      npm("npm-ls", app, ["ls", "--all", "--offline"]);
      const installedFile = path.join(app, "node_modules/clawfedora-local-fixture/index.js");
      record("installed-content", fs.existsSync(installedFile) &&
        fs.readFileSync(installedFile, "utf8") === 'module.exports = "fixture-ok";\n', "byte check");
      npm("npm-ci", app, ["ci", "--offline", "--ignore-scripts", "--no-audit", "--no-fund"]);
      record("ci-content", fs.existsSync(installedFile) &&
        fs.readFileSync(installedFile, "utf8") === 'module.exports = "fixture-ok";\n', "byte check");
    }
  }
  // Independently exercise extraction even if this tree's pack command failed.
  const independent = path.join(root, "independent-fixture.tgz");
  if (fs.existsSync(independent)) {
    const extractApp = path.join(work, "extract-app");
    fs.mkdirSync(extractApp);
    writeJson(path.join(extractApp, "package.json"), {
      name: "clawfedora-extract-app", version: "1.0.0", private: true,
    });
    const extracted = npm("independent-install", extractApp, [
      "install", independent, "--offline", "--ignore-scripts", "--no-audit", "--no-fund",
    ]);
    if (extracted) {
      const pkg = path.join(extractApp, "node_modules/clawfedora-extract-fixture");
      const bin = path.join(pkg, "cli.js");
      record("extraction-content", fs.existsSync(bin) &&
        fs.readFileSync(bin, "utf8") === '#!/usr/bin/env node\nconsole.log("fixture");\n',
        "fixture byte check");
      record("extraction-bin-mode", fs.existsSync(bin) && (fs.statSync(bin).mode & 0o111) !== 0,
        "package bin is executable");
      record("extraction-owner", fs.existsSync(bin) && fs.statSync(bin).uid === process.getuid(),
        "archive owner not preserved");
      record("extraction-no-links", !fs.readdirSync(pkg).includes("forbidden-link"),
        "archive symlink excluded");
      record("extraction-ignore-rename", fs.existsSync(path.join(pkg, ".npmignore")) &&
        !fs.existsSync(path.join(pkg, ".gitignore")), "gitignore converted");
    }
  }
  const required = fs.existsSync(independent) ? 24 : 17;
  return { label, resolutions, cases, passed: cases.length === required && cases.every(c => c.ok) };
}

if (require.main === module) {
  const root = process.argv[2];
  if (!root || !fs.existsSync(path.join(root, "preparation.json"))) {
    throw new Error("Prepared experiment root required");
  }
  const baseline = run(root, "baseline");
  const candidate = run(root, "candidate");
  const adapted = fs.existsSync(path.join(root, "pacote-adaptation.json"))
    ? run(root, "adapted") : null;
  const report = {
    schema: 2, baseline, candidate, adapted,
    assessment: !baseline.passed ? "INCONCLUSIVE_BASELINE" :
      adapted ? (adapted.passed ? "PACOTE_ADAPTED_SMOKE_PASS_REQUIRES_AUDIT" :
        "PACOTE_ADAPTED_REGRESSION") :
        candidate.passed ? "PROTOTYPE_SMOKE_PASS_REQUIRES_MIGRATION" : "PROTOTYPE_REGRESSION",
    network_policy: "runner-network-namespace",
    source_migrated: false,
    pacote_experimental_adaptation: adapted !== null,
    rebuilt: false,
    strict_audit: "NOT_RUN",
    deployment_approved: false,
  };
  fs.writeFileSync(path.join(root, "smoke.json"), JSON.stringify(report, null, 2) + "\n");
  // Full bounded debug logs are in the report artifact; show only the useful tail in CI.
  console.log(JSON.stringify(report, (key, value) =>
    key === "debug_log" ? value.slice(-6000) : value));
}

module.exports = { isolatedConfig, debugLog, run };
