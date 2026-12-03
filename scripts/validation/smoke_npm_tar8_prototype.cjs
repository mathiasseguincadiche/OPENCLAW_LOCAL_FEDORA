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
    return record(name, result.status === 0 && !result.error,
      result.error || (result.stdout + "\n" + result.stderr));
  }
  const resolutions = [];
  const expected = label === "baseline" ? "7.5.22" : "8.1.1";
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
  const required = 11;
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
  console.log(JSON.stringify(report));
}

module.exports = { isolatedConfig };
