"use strict";
// Compares the official npm 12.2.3 with the derived one on every path that uses glob,
// minimatch or postcss-selector-parser. Same synthetic project, offline.
// CA-612-02: two npm that fail alike are not equivalent. Every scenario states its expected
// result; each npm is judged against it first, and only then compared with the other.
// Usage: node compare_npm_matchers.cjs OFFICIAL_TREE DERIVED_TREE REPORT.json

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { createRequire } = require("node:module");
const { spawnSync } = require("node:child_process");

const SPECIAL = "sp [é]{a,b} (x)";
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
    "packages/beta/package.json": { name: "@synthetic/beta", version: "2.1.0", license: "MIT",
      contributors: [{ name: "Synthetic" }] },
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
  // Names that a glob pattern could misread, up to the folders that hold the project itself.
  // Not asked here, because the official npm 12.2.3 itself is wrong: packing a file whose own
  // path holds brackets or a backslash, and a cache kept under such a path (left uncleaned).
  write(path.join(root, SPECIAL), {
    "package.json": { name: "special", version: "1.0.0", private: true, workspaces: ["pack/*", "!pack/z*"],
      dependencies: { tool: "1.0.0" } },
    "pack/w[1]/package.json": { name: "w1", version: "1.0.0", files: ["\u00e9t\u00e9/**", "e\u0301te\u0301/*.md", "日本/*.txt",
      ".*", "!**/*.key", "{x,y}.js"] },
    "pack/w[1]/\u00e9t\u00e9/nfc.md": "1\n", "pack/w[1]/\u00e9t\u00e9/sub/x.js": "1\n", "pack/w[1]/\u00e9t\u00e9/a.key": "1\n",
    "pack/w[1]/e\u0301te\u0301/nfd.md": "1\n", "pack/w[1]/e\u0301te\u0301/nfd.js": "1\n", "pack/w[1]/日本/🦀 x.txt": "1\n",
    "pack/w[1]/x.js": "1\n", "pack/w[1]/z.js": "1\n", "pack/w[1]/.dot": "1\n", "pack/w[1]/.npmrc": "1\n",
    "pack/w[1]/.git/config": "1\n", "pack/w[1]/node_modules/dep/index.js": "1\n",
    "pack/zed/package.json": { name: "zed", version: "1.0.0" },
    "node_modules/tool/package.json": { name: "tool", version: "1.0.0", directories: { bin: "./bin", man: "./man" } },
    "node_modules/tool/bin/run é.js": "#!/usr/bin/env node\n", "node_modules/tool/bin/.hidden.js": "1\n",
    "node_modules/tool/bin/b.js": "#!/usr/bin/env node\n", "node_modules/tool/man/tool.1": "1\n",
    "node_modules/tool/man/readme.txt": "1\n", "node_modules/tool/README.md": "text\n",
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

const WORKSPACES = ["@synthetic/alpha", "@synthetic/beta", "gamma", "one", "two"];
const query = (selector, names) => ({ name: `query ${selector}`, args: ["query", selector], names });
const filter = (value, lines) => ({
  name: `workspace-filter ${value}`, args: ["pkg", "get", "version", `--workspace=${value}`], lines });

const SPECIAL_FILES = [".dot", "e\u0301te\u0301/nfd.md", "package.json", "x.js",
  "\u00e9t\u00e9/nfc.md", "\u00e9t\u00e9/sub/x.js", "日本/🦀 x.txt"];

// Expected results. Positive unless `fails` gives the error expected from npm; `nothing`
// names the few successes whose answer is empty on purpose. An answer is read as sorted
// lines, package names (`names`), packed files (`files`) or JSON keys (`keys`).
const SCENARIOS = [
  { name: "workspaces-install", args: ["install"], contains: ["added 5 packages"] },
  { name: "workspaces-lock", read: "package-lock.json", keys: ["", "extra/one", "extra/two",
    ...WORKSPACES.map(name => `node_modules/${name}`), "packages/alpha", "packages/beta", "tools/deep/gamma"] },
  { name: "workspaces-ls", args: ["ls", "--all", "--json"], keys: WORKSPACES },
  filter("packages", ["@synthetic/alpha 1.0.0", "@synthetic/beta 2.1.0"]),
  filter("packages/alpha", ["@synthetic/alpha 1.0.0"]),
  filter("./extra", ["one 1.0.0", "two 1.0.0"]),
  filter("gamma", ["gamma 3.0.0-rc.1"]),
  filter("tools/deep", ["gamma 3.0.0-rc.1"]),
  { ...filter("packages/ignored", undefined), name: "workspace-excluded", fails: "No workspaces found" },
  query(".workspace", WORKSPACES),
  query(":path(packages/*)", ["@synthetic/alpha", "@synthetic/beta"]),
  query(":path(./tools/**)", ["gamma"]),
  query(":not([name^='@synthetic'])", ["gamma", "matchers", "one", "two"]),
  query(":root > .workspace:not(:path(extra/*)), [license=MIT]", ["@synthetic/alpha", "@synthetic/beta", "gamma"]),
  query(":semver(^2.0.0)", ["@synthetic/beta"]),
  // `:attr` reads nested objects, not a list of words: npm finds nothing in this form.
  { ...query(":attr(keywords, [value=a])", undefined), nothing: true },
  query(":attr(contributors, [name=Synthetic])", ["@synthetic/beta"]),
  query("[keywords~=a]", ["@synthetic/alpha"]),
  query("#gamma, #one", ["gamma", "one"]),
  query(":is([version='1.0.0']):not(:private)", ["@synthetic/alpha", "one", "two"]),
  { name: "query-invalid", args: ["query", ":unknown-pseudo"], fails: "unknown-pseudo" },
  { name: "pack alpha", args: ["pack", "--dry-run", "--json", "./packages/alpha"],
    files: ["README.md", "a.json", "docs/a.md", "docs/b.txt", "lib/deep/x.js", "lib/index.js", "package.json"] },
  { name: "pack beta", args: ["pack", "--dry-run", "--json", "./packages/beta"],
    files: ["(p) [q].js", ".hidden", "index.js", "keep.log", "package.json", "sub/build/out.js", "z1.js"] },
  { name: "diff-all", diff: ["--diff-name-only"], lines: ["b.js", "lib/a.js", "lib/a.md", "package.json"] },
  { name: "diff-extension", diff: ["--diff-name-only", "*.js"], lines: ["b.js", "lib/a.js"] },
  { name: "diff-directory", diff: ["--diff-name-only", "lib/"], lines: ["lib/a.js", "lib/a.md"] },
  { name: "diff-exact", diff: ["b.js"], contains: ["diff --git a/b.js b/b.js", "\n-old\n+new\n"] },
  { name: "help-search", args: ["help-search", "workspaces", "selector", "--long"],
    contains: ["npm help dependency-selectors", "npm query"], longer: 1000 },
  // The official npm 12.2.3 refuses every directory here, whatever the options.
  { name: "cache-add", args: root => ["cache", "add", `file:${root}/old`, "--allow-directory=all"],
    fails: "DirFetcher requires either a tree or an Arborist constructor to pack" },
  { name: "cache-pack", cwd: "old", args: root => ["pack", "--json", `--pack-destination=${root}`],
    files: ["b.js", "lib/a.js", "lib/a.md", "package.json"] },
  { name: "cache-add-archive", args: root => ["cache", "add", `file:${root}/diffed-1.0.0.tgz`, "--allow-file=all"],
    nothing: true },
  { name: "cache-ls", args: ["cache", "ls"], lines: ["app/packages/alpha", "app/packages/beta",
    "diffed-1.0.0.tgz", "new", "old"].map(file => `pacote:tarball:file:<root>/${file}`) },
  { name: "cache-verify", args: ["cache", "verify"], contains: ["Content verified: "],
    // Sizes, dates and durations vary; the number of verified entries does not.
    keep: /^Content verified: \d+/m },
  { name: "special-workspaces", cwd: SPECIAL, args: ["pkg", "get", "version", "--workspaces"], lines: ["w1 1.0.0"] },
  { name: "special-excluded", cwd: SPECIAL, args: ["pkg", "get", "name", "--workspace=zed"], fails: "No workspaces found" },
  { name: "special-pack", cwd: `${SPECIAL}/pack/w[1]`, args: ["pack", "--dry-run", "--json"], files: SPECIAL_FILES },
  { name: "special-archive", cwd: `${SPECIAL}/pack/w[1]`, args: root => ["pack", "--json", `--pack-destination=${root}`],
    files: SPECIAL_FILES },
  // The archive itself, not the list npm announces.
  { name: "special-archive-read", probe: root => spawnSync("tar", ["--quoting-style=literal", "-tzf", path.join(root, "w1-1.0.0.tgz")],
    { encoding: "utf8", env: { PATH: process.env.PATH, LC_ALL: "C.UTF-8" } }).stdout.trim().split("\n").sort(),
    value: SPECIAL_FILES.map(file => `package/${file}`).sort() },
  { name: "rebuild", cwd: SPECIAL, args: ["rebuild"], contains: ["rebuilt dependencies successfully"] },
  { name: "rebuild-commands", probe: root => fs.readdirSync(path.join(root, SPECIAL, "node_modules/.bin")).sort(),
    value: ["b.js", "run é.js"] },
  { name: "special-manifest", probe: manifest, value: { bin: { "b.js": "bin/b.js", "run é.js": "bin/run é.js" },
    man: ["man/tool.1"], readmeFilename: "README.md" } },
  { name: "special-cache", probe: specialCache, value: { before: { verified: 2, listed: ["un", "é [2]"] },
    broken: { verified: 1, removed: 1, listed: ["un"] }, left: ["autre"] } },
  { name: "cache-clean", args: ["cache", "clean", "--force"], nothing: true },
  { name: "cache-emptied", probe: root => fs.existsSync(path.join(root, "cache/_cacache/content-v2")), value: false },
  { name: "release-age-exclude", probe: releaseAge, value: [
    [true, false, false, false, false], [true, false, false, false, false], [false, true, false, false, false],
    [false, false, false, false, false], [false, false, false, false, true], [false, true, true, false, false]] },
  { name: "tuf-delegated-paths", probe: delegatedPaths, value: [
    [true, true, true, false, false, false, false], [false, false, false, true, false, false, false],
    [false, false, false, false, false, true, false], [false, false, true, false, false, false, false],
    [false, true, false, false, false, false, false], [false, true, true, false, false, false, true],
    [false, false, false, false, false, false, false]] },
];

// These two libraries only answer asynchronously: a short process, with nothing else.
function ask(tree, code, ...args) {
  const run = spawnSync(process.execPath, ["-e", `(async () => {${code}})().then(v => console.log(JSON.stringify(v)))`, "--", tree, ...args],
    { encoding: "utf8", timeout: 60000, env: { PATH: process.env.PATH } });
  if (run.status !== 0) throw new Error(run.stderr);
  return JSON.parse(run.stdout);
}

function manifest(root, tree) {
  return ask(tree, `const [tree, dir] = process.argv.slice(1);
    const { content } = await require(tree + "/node_modules/@npmcli/package-json").prepare(dir);
    const { bin, man, readmeFilename } = content;
    return { bin: Object.fromEntries(Object.entries(bin).sort()), man, readmeFilename };`,
  path.join(root, SPECIAL, "node_modules/tool"));
}

function specialCache(root, tree) {
  return ask(tree, `const [tree, dir] = process.argv.slice(1);
    const fs = require("fs"), path = require("path"), cacache = require(tree + "/node_modules/cacache");
    const listed = async () => Object.keys(await cacache.ls(dir)).sort();
    await cacache.put(dir, "un", "1"); await cacache.put(dir, "é [2]", "2"); await cacache.put(dir, "x", "x");
    await cacache.rm.entry(dir, "x"); fs.writeFileSync(path.join(dir, "autre"), "");
    const first = await cacache.verify(dir);
    const before = { verified: first.verifiedContent, listed: await listed() };
    fs.writeFileSync((await cacache.get.info(dir, "é [2]")).path, "altéré");
    const second = await cacache.verify(dir);
    const broken = { verified: second.verifiedContent, removed: second.badContentCount, listed: await listed() };
    fs.rmSync(path.join(dir, "_lastverified"), { force: true });
    await cacache.rm.all(dir);
    return { before, broken, left: fs.readdirSync(dir).sort() };`, path.join(root, "cache à part"));
}

function releaseAge(root, tree) {
  const load = createRequire(path.join(tree, "package.json"));
  const { isReleaseAgeExcluded } = load("@npmcli/arborist/lib/release-age-exclude.js");
  return ["@synthetic/*", "@synthetic/alpha", "al*", "!alpha", "#a", "{alpha,beta}"]
    .map(pattern => ["@synthetic/alpha", "alpha", "beta", "@other/alpha", "#a"]
      .map(name => isReleaseAgeExcluded(name, [pattern])));
}

function delegatedPaths(root, tree) {
  const load = createRequire(path.join(tree, "package.json"));
  const tuf = createRequire(load.resolve("@sigstore/tuf"));
  const { DelegatedRole } = createRequire(tuf.resolve("tuf-js"))("@tufjs/models/dist/role.js");
  return ["*", "registry.npmjs.org/*", "a/*/c", "a?.json", "[ab].json", "!a", "a/**"].map(pattern => {
    const role = new DelegatedRole({ name: "r", keyIDs: ["k"], threshold: 1, terminating: false, paths: [pattern] });
    return ["a", "a.json", "a1.json", "registry.npmjs.org/keys.json", "registry.npmjs.org/x/y", "a/b/c", ".h"]
      .map(target => role.isDelegatedPath(target));
  });
}

function runNpm(tree, root, args, cwd, timeout = 60000) {
  const env = {
    HOME: root, PATH: process.env.PATH, CI: "true", NO_COLOR: "1",
    npm_config_cache: path.join(root, "cache"), npm_config_offline: "true",
    npm_config_audit: "false", npm_config_fund: "false", npm_config_update_notifier: "false",
    npm_config_ignore_scripts: "true",
    npm_config_userconfig: path.join(root, "user.npmrc"),
    npm_config_globalconfig: path.join(root, "global.npmrc"),
  };
  const run = spawnSync(process.execPath, [path.join(tree, "bin/npm-cli.js"), ...args], {
    cwd, env, encoding: "utf8", timeout, killSignal: "SIGKILL", maxBuffer: 16 * 1024 * 1024,
  });
  const clean = text => String(text ?? "").replaceAll(fs.realpathSync(root), "<root>").replaceAll(root, "<root>")
    .replaceAll(tree, "<npm>").replace(/ in \d+m?s$/gm, "");
  return { status: run.status, signal: run.signal, error: run.error?.code ?? null,
    stdout: clean(run.stdout), stderr: clean(run.stderr) };
}

function answers(tree, root) {
  const app = project(root);
  write(root, { "user.npmrc": "", "global.npmrc": "" });
  const result = {};
  for (const item of SCENARIOS) {
    try {
      if (item.probe) result[item.name] = { value: item.probe(root, tree) };
      else if (item.read) result[item.name] = { value: JSON.parse(fs.readFileSync(path.join(app, item.read), "utf8")) };
      else {
        const args = item.diff ? ["diff", `--diff=file:${root}/old`, `--diff=file:${root}/new`,
          "--allow-directory=all", ...item.diff] : typeof item.args === "function" ? item.args(root) : item.args;
        result[item.name] = runNpm(tree, root, args, item.cwd ? path.join(root, item.cwd) : app);
      }
    } catch (error) {
      result[item.name] = { thrown: String(error.message).slice(0, 500) };
    }
  }
  return result;
}

const firstError = text => String(text).split("\n").find(line => /^npm error (?!code )\S/.test(line)) ?? "";
const same = (a, b) => { try { assert.deepStrictEqual(a, b); return true; } catch { return false; } };

// What one npm got wrong in one scenario: an empty list when it did what is expected.
function judge(item, got) {
  if (!got) return ["not run"];
  if (got.thrown) return [`stopped: ${got.thrown}`];
  if ("value" in item) return same(got.value, item.value) ? [] : ["unexpected value"];
  if (item.read) return same(Object.keys(got.value?.packages ?? {}).sort(), [...item.keys].sort()) ? [] : ["unexpected keys"];
  const problems = [];
  if (got.error || got.signal) return [`abnormal end: ${got.error ?? got.signal}`];
  if (item.fails) {
    if (got.status !== 1) problems.push(`status ${got.status}, 1 expected`);
    if (!firstError(got.stderr).includes(item.fails)) problems.push("another error than the expected one");
    return problems;
  }
  if (got.status !== 0) return [`status ${got.status}, 0 expected: ${firstError(got.stderr)}`];
  const text = got.stdout;
  if (item.nothing) {
    if (!["", "[]"].includes(text.trim())) problems.push("an answer where none is expected");
    return problems;
  }
  if (!text.trim()) return ["empty answer"];
  if (item.contains) {
    for (const part of item.contains) if (!text.includes(part)) problems.push(`missing: ${part.trim()}`);
    if (item.longer && text.length <= item.longer) problems.push("answer too short");
    return problems;
  }
  let found;
  try {
    if (item.lines) found = text.trim().split("\n");
    else {
      const data = JSON.parse(text);
      if (item.names) found = data.map(entry => entry.name);
      else if (item.files) found = Object.values(data).flatMap(entry => entry.files.map(file => file.path));
      else if (item.keys) found = Object.keys(data.dependencies);
    }
  } catch { return ["unreadable answer"]; }
  const wanted = item.lines ?? item.names ?? item.files ?? item.keys;
  // A scenario without a stated result proves nothing: refused here, not skipped.
  if (!wanted?.length) return ["no expected result stated"];
  return same([...found].sort(), [...wanted].sort()) ? [] : [`unexpected answer: ${JSON.stringify(found).slice(0, 300)}`];
}

// What the two npm must share beyond the expected result: the whole answer.
function comparable(item, got) {
  if (!got || "thrown" in got || "value" in got) return got;
  return { status: got.status, answer: item.keep ? got.stdout.match(item.keep)?.[0] ?? got.stdout : got.stdout,
    error: item.fails ? firstError(got.stderr) : "" };
}

function assess(official, derived, scenarios = SCENARIOS) {
  const cases = scenarios.map(item => {
    const problems = [
      ...judge(item, official[item.name]).map(text => `official: ${text}`),
      ...judge(item, derived[item.name]).map(text => `derived: ${text}`),
    ];
    if (!same(comparable(item, official[item.name]), comparable(item, derived[item.name]))) problems.push("different answers");
    return { name: item.name, kind: item.fails ? "negative" : "positive", passed: !problems.length, problems };
  });
  const names = scenarios.map(item => item.name);
  for (const name of new Set([...Object.keys(official), ...Object.keys(derived)])) {
    if (!names.includes(name)) cases.push({ name, kind: "?", passed: false, problems: ["scenario not declared"] });
  }
  if (new Set(names).size !== names.length || !names.length) {
    cases.push({ name: "scenarios", kind: "?", passed: false, problems: ["duplicate or missing scenarios"] });
  }
  return { passed: cases.every(item => item.passed), cases };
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
    const { passed, cases } = assess(before, answers(copy, path.join(work, "b")));
    fs.writeFileSync(report, JSON.stringify({
      schema: 2, assessment: passed ? "NPM_MATCHERS_EXPECTED_AND_SAME_ANSWERS" : "NPM_MATCHERS_REFUSED",
      official: versions(official), derived: versions(derived), tested: cases.length, cases,
    }, null, 2) + "\n");
    const failed = cases.filter(item => !item.passed);
    for (const item of failed) console.log(`  ${item.name}: ${item.problems.join(" | ")}`);
    console.log(`NPM_MATCHERS=${passed ? "PASS" : "FAIL"} tested=${cases.length} ` +
      `positive=${cases.filter(item => item.kind === "positive").length} ` +
      `negative=${cases.filter(item => item.kind === "negative").length} failed=${failed.length}`);
    if (!passed) process.exitCode = 1;
  } finally {
    fs.rmSync(work, { recursive: true, force: true });
  }
}

if (require.main === module) main();
module.exports = { SCENARIOS, answers, assess, judge, runNpm };
