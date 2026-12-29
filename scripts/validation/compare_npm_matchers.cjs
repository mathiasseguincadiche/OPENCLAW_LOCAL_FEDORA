"use strict";
// Compares the official npm 12.2.3 with the derived one on every path that uses glob,
// minimatch or postcss-selector-parser. Same synthetic project, offline, same answers.
// Usage: node compare_npm_matchers.cjs OFFICIAL_TREE DERIVED_TREE REPORT.json

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { createRequire } = require("node:module");
const { spawnSync } = require("node:child_process");

const WATCHED = ["glob", "minimatch", "postcss-selector-parser"];

function write(root, files) {
  for (const [name, content] of Object.entries(files)) {
    const file = path.join(root, name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, typeof content === "string" ? content : JSON.stringify(content, null, 2) + "\n");
  }
}

function project(root) {
  const app = path.join(root, "app");
  write(app, {
    "package.json": {
      name: "matchers", version: "1.0.0", private: true,
      workspaces: ["packages/*", "tools/**", "!packages/ignored", "extra/{one,two}"],
    },
    "packages/alpha/package.json": {
      name: "@synthetic/alpha", version: "1.0.0", keywords: ["a", "b"],
      files: ["lib/**/*.js", "!lib/private*", "docs/*.{md,txt}", "[ab].json"],
      dependencies: { "@synthetic/beta": "^2.0.0" },
    },
    "packages/alpha/lib/index.js": "1\n", "packages/alpha/lib/private-key.js": "1\n",
    "packages/alpha/lib/deep/x.js": "1\n", "packages/alpha/lib/deep/x.ts": "1\n",
    "packages/alpha/docs/a.md": "1\n", "packages/alpha/docs/b.txt": "1\n",
    "packages/alpha/docs/c.png": "1\n", "packages/alpha/a.json": "{}\n",
    "packages/alpha/c.json": "{}\n", "packages/alpha/README.md": "1\n",
    "packages/beta/package.json": { name: "@synthetic/beta", version: "2.1.0", license: "MIT" },
    "packages/beta/.npmignore": "*.log\n/build\n!keep.log\n**/tmp/*\n\\#odd\n[xy]?.js\n",
    "packages/beta/index.js": "1\n", "packages/beta/a.log": "1\n", "packages/beta/keep.log": "1\n",
    "packages/beta/build/out.js": "1\n", "packages/beta/sub/build/out.js": "1\n",
    "packages/beta/sub/tmp/t.js": "1\n", "packages/beta/#odd": "1\n",
    "packages/beta/x1.js": "1\n", "packages/beta/z1.js": "1\n", "packages/beta/.hidden": "1\n",
    "packages/beta/(p) [q].js": "1\n",
    "packages/ignored/package.json": { name: "ignored", version: "1.0.0" },
    "tools/deep/gamma/package.json": { name: "gamma", version: "3.0.0-rc.1" },
    "extra/one/package.json": { name: "one", version: "1.0.0" },
    "extra/two/package.json": { name: "two", version: "1.0.0" },
    "extra/three/package.json": { name: "three", version: "1.0.0" },
  });
  write(path.join(root, "old"), {
    "package.json": { name: "diffed", version: "1.0.0" },
    "lib/a.js": "old\n", "lib/a.md": "old\n", "b.js": "old\n",
  });
  write(path.join(root, "new"), {
    "package.json": { name: "diffed", version: "1.0.1" },
    "lib/a.js": "new\n", "lib/a.md": "new\n", "b.js": "new\n",
  });
  return app;
}

function answers(tree, root) {
  const app = project(root);
  const env = {
    HOME: root, PATH: process.env.PATH, CI: "true", NO_COLOR: "1",
    npm_config_cache: path.join(root, "cache"), npm_config_offline: "true",
    npm_config_audit: "false", npm_config_fund: "false", npm_config_update_notifier: "false",
    npm_config_ignore_scripts: "true",
    npm_config_userconfig: path.join(root, "user.npmrc"),
    npm_config_globalconfig: path.join(root, "global.npmrc"),
  };
  write(root, { "user.npmrc": "", "global.npmrc": "" });
  const result = {};
  const clean = text => text.replaceAll(fs.realpathSync(root), "<root>").replaceAll(root, "<root>")
    .replaceAll(tree, "<npm>").replace(/ in \d+m?s$/gm, "");
  const npm = (name, args, cwd = app) => {
    const run = spawnSync(process.execPath, [path.join(tree, "bin/npm-cli.js"), ...args], {
      cwd, env, encoding: "utf8", timeout: 60000, maxBuffer: 16 * 1024 * 1024,
    });
    assert.equal(run.error, undefined);
    result[name] = { status: run.status, stdout: clean(run.stdout) };
    return run;
  };
  npm("workspaces-install", ["install"]);
  result["workspaces-lock"] = JSON.parse(fs.readFileSync(path.join(app, "package-lock.json"), "utf8"));
  npm("workspaces-ls", ["ls", "--all", "--json"]);
  for (const filter of ["packages", "packages/alpha", "./extra", "gamma", "tools/deep"]) {
    npm(`workspace-filter ${filter}`, ["pkg", "get", "version", `--workspace=${filter}`]);
  }
  for (const selector of [
    ".workspace", ":path(packages/*)", ":path(./tools/**)", ":not([name^='@synthetic'])",
    ":root > .workspace:not(:path(extra/*)), [license=MIT]", ":semver(^2.0.0)",
    ":attr(keywords, [value=a])", "#gamma, #one", ":is([version='1.0.0']):not(:private)",
  ]) npm(`query ${selector}`, ["query", selector]);
  for (const name of ["alpha", "beta"]) {
    const run = npm(`pack ${name}`, ["pack", "--dry-run", "--json", `./packages/${name}`]);
    assert.equal(run.status, 0, run.stderr);
  }
  const diff = ["diff", `--diff=file:${root}/old`, `--diff=file:${root}/new`, "--allow-directory=all"];
  npm("diff-all", [...diff, "--diff-name-only"]);
  npm("diff-extension", [...diff, "--diff-name-only", "*.js"]);
  npm("diff-directory", [...diff, "--diff-name-only", "lib/"]);
  npm("diff-exact", [...diff, "b.js"]);
  npm("help-search", ["help-search", "workspaces", "selector", "--long"]);
  npm("cache-add", ["cache", "add", `file:${root}/old`, "--allow-directory=all"]);
  npm("cache-ls", ["cache", "ls"]);
  result["cache-verify"] = npm("cache-verify", ["cache", "verify"]).status;
  npm("cache-clean", ["cache", "clean", "--force"]);
  result["cache-emptied"] = fs.existsSync(path.join(root, "cache/_cacache/content-v2"));

  const load = createRequire(path.join(tree, "package.json"));
  const { isReleaseAgeExcluded } = load("@npmcli/arborist/lib/release-age-exclude.js");
  result["release-age-exclude"] = ["@synthetic/*", "@synthetic/alpha", "al*", "!alpha", "#a", "{alpha,beta}"]
    .map(pattern => ["@synthetic/alpha", "alpha", "beta", "@other/alpha", "#a"]
      .map(name => isReleaseAgeExcluded(name, [pattern])));
  const tuf = createRequire(load.resolve("@sigstore/tuf"));
  const { DelegatedRole } = createRequire(tuf.resolve("tuf-js"))("@tufjs/models/dist/role.js");
  result["tuf-delegated-paths"] = ["*", "registry.npmjs.org/*", "a/*/c", "a?.json", "[ab].json", "!a", "a/**"]
    .map(pattern => {
      const role = new DelegatedRole({ name: "r", keyIDs: ["k"], threshold: 1, terminating: false, paths: [pattern] });
      return ["a", "a.json", "a1.json", "registry.npmjs.org/keys.json", "registry.npmjs.org/x/y", "a/b/c", ".h"]
        .map(target => role.isDelegatedPath(target));
    });
  return result;
}

function main() {
  const [official, derived, report] = process.argv.slice(2).map(item => path.resolve(item));
  if (!report) throw new Error("OFFICIAL_TREE DERIVED_TREE REPORT required");
  const work = fs.mkdtempSync(path.join(os.tmpdir(), "npm-matchers-"));
  try {
    const versions = tree => Object.fromEntries(WATCHED.map(name => [name,
      JSON.parse(fs.readFileSync(path.join(tree, "node_modules", name, "package.json"), "utf8")).version]));
    const before = answers(official, path.join(work, "a"));
    // The derived archive never carried npm's own help pages (since the first one, in PR
    // 416). A disposable copy borrows them, so that the search itself can be compared.
    const copy = path.join(work, "derived");
    fs.cpSync(derived, copy, { recursive: true, verbatimSymlinks: true });
    fs.cpSync(path.join(official, "docs"), path.join(copy, "docs"), { recursive: true });
    const after = answers(copy, path.join(work, "b"));
    const cases = Object.keys(before).map(name => {
      try { assert.deepEqual(after[name], before[name]); return { name, same: true }; } catch (error) {
        return { name, same: false, detail: error.message.slice(0, 2000) };
      }
    });
    // An answer that is empty everywhere would prove nothing.
    const useful = before["workspaces-install"].status === 0 && before["diff-all"].stdout.includes("lib/a.md") &&
      before["query :path(packages/*)"].stdout.includes("@synthetic/alpha") &&
      before["help-search"].stdout.length > 1000 && before["cache-ls"].stdout.length > 0 &&
      before["tuf-delegated-paths"].flat().includes(true) && before["release-age-exclude"].flat().includes(true);
    const passed = useful && cases.every(item => item.same) &&
      Object.keys(after).length === cases.length;
    fs.writeFileSync(report, JSON.stringify({
      schema: 1, assessment: passed ? "NPM_MATCHERS_SAME_ANSWERS" : "NPM_MATCHERS_DIFFER",
      official: versions(official), derived: versions(derived),
      useful, tested: cases.length, cases,
    }, null, 2) + "\n");
    console.log(`NPM_MATCHERS=${passed ? "PASS" : "FAIL"} tested=${cases.length} ` +
      `different=${cases.filter(item => !item.same).map(item => item.name).join("|") || "none"} useful=${useful}`);
    if (!passed) process.exitCode = 1;
  } finally {
    fs.rmSync(work, { recursive: true, force: true });
  }
}

main();
