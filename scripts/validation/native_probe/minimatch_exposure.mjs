// CA-612-01, validation only. Read the installed tree and run OpenClaw's own functions:
// every use of its minimatch (10.2.6), the two open advisories, the bundled copies.
// Usage: node minimatch_exposure.mjs NODE_MODULES_DIR   (synthetic data, no network)
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const tree = path.resolve(process.argv[2]);
const require = createRequire(path.join(tree, "package.json"));
const openclaw = path.join(tree, "openclaw");
const failures = [];
const check = (ok, text) => { if (!ok) failures.push(text); return ok; };

// ---- 1. Every use, by OpenClaw source module. A new, moved or changed one fails here,
// so that the analysis is done again instead of being assumed.
const EXPECTED = {
  "extensions/file-transfer/src/shared/policy.ts": ["minimatch {dot:true}", "minimatch {dot:true}"],
  "packages/memory-host-sdk/src/host/internal.ts":
    ["Minimatch memoryGlobOptions", "Minimatch memoryGlobOptions", "Minimatch memoryGlobOptions"],
  "src/agents/workspace-bootstrap-policy.ts":
    ["Minimatch {nocomment:true,nonegate:true,windowsPathsNoEscape:true}"],
  "src/daemon/systemd-environment-files.ts":
    ["Minimatch {nobrace:true,noext:true,noglobstar:true,platform:`linux`,optimizationLevel:0}"],
  "src/daemon/systemd-unit.ts": ["escape default"],
  "src/infra/update-managed-service-handoff-launcher.ts": ["escape default"],
};
function* sources(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === "node_modules") continue;
    const file = path.join(dir, entry.name);
    if (entry.isDirectory()) yield* sources(file);
    else if (/\.[cm]?js$/.test(entry.name)) yield file;
  }
}
const uses = {};
const chunks = {};
let unused = 0;
for (const file of sources(openclaw)) {
  const text = fs.readFileSync(file, "utf8");
  if (!/["'`]minimatch["'`/]/.test(text)) continue;
  const named = text.match(/import\{([^}]*)\}from"minimatch"/);
  if (!named) {
    // Kept by the bundler, binds no name: loads the module, calls nothing.
    check(/import"minimatch"/.test(text) && text.match(/["'`]minimatch["'`/]/g).length === 1,
      `import inattendu dans ${path.relative(openclaw, file)}`);
    unused += 1;
    continue;
  }
  check(text.match(/["'`]minimatch["'`/]/g).length === 1,
    `second import dans ${path.relative(openclaw, file)}`);
  check(/^(minimatch|Minimatch|escape)$/.test(named[1]), `nom importé inattendu : ${named[1]}`);
  for (const call of text.matchAll(new RegExp(`(?<![\\w$.])${named[1]}\\(`, "g"))) {
    const module = text.slice(text.lastIndexOf("//!", call.index) + 3).split("\n")[0];
    let depth = 0;
    let end = call.index + named[1].length;
    do { depth += { "(": 1, ")": -1 }[text[end]] ?? 0; end += 1; } while (depth);
    const args = text.slice(call.index, end);
    const options = args.match(/,(\{[^{}]*\}|memoryGlobOptions)\)$/)?.[1] ?? "default";
    (uses[module] ??= []).push(`${named[1]} ${options}`);
    chunks[module] = file;
  }
}
check(JSON.stringify(Object.entries(uses).sort()) === JSON.stringify(Object.entries(EXPECTED).sort()),
  `usages différents : ${JSON.stringify(uses)}`);

const memoryModule = "packages/memory-host-sdk/src/host/internal.ts";
const memoryText = fs.readFileSync(chunks[memoryModule], "utf8");
const memoryOptions = memoryText.match(/const memoryGlobOptions=(\{[^}]*\})/)[1];
check(memoryOptions.includes("optimizationLevel:2"), "réglage de la mémoire différent");

// ---- 2. GHSA-g3hv-75wg-m249: growth only from optimizationLevel 2.
const own = require(path.join(tree, "minimatch"));
const fixed = require(path.join(tree, "npm/node_modules/minimatch"));
const crafted = k => Array(k).fill("**/../a/b").join("/");
const base = { nonegate: true, nocomment: true };
const grow = (library, level) => [2, 4, 6, 8, 10].map(k =>
  new library.Minimatch(crafted(k), { ...base, optimizationLevel: level }).globParts.length);
const growth = { 0: grow(own, 0), 1: grow(own, 1), 2: grow(own, 2) };
// Why levels 0 and 1 are safe for every pattern, not only this one: the step that multiplies
// is never entered below level 2.
const proto = own.Minimatch.prototype;
const phase = proto.firstPhasePreProcess;
const entered = {};
for (const level of [0, 1, 2]) {
  entered[level] = 0;
  proto.firstPhasePreProcess = function (...args) { entered[level] += 1; return phase.apply(this, args); };
  new own.Minimatch(crafted(4), { ...base, optimizationLevel: level });
}
proto.firstPhasePreProcess = phase;
check(entered[0] === 0 && entered[1] === 0 && entered[2] > 0, "étape vulnérable atteinte sous le niveau 2");
const bounded = library => {
  try { new library.Minimatch(crafted(10), { ...base, optimizationLevel: 2, braceExpandMax: 100 }); return false; }
  catch (error) { return error instanceof RangeError; }
};
check(growth[0].every(n => n === 1) && growth[1].every(n => n === 1), "croissance aux niveaux 0 ou 1");
check(growth[2].at(-1) === 1024, "l'avis n'est plus reproduit au niveau 2 : refaire l'analyse");
check(!bounded(own) && bounded(fixed), "borne du correctif inattendue");

// The real memory reader, given such a pattern by its settings (administrator only).
const load = file => import(pathToFileURL(file).href);
const exported = (text, name) => text.match(new RegExp(`[{,]${name} as (\\w+)`))[1];
const memory = await load(chunks[memoryModule]);
const calls = [];
const make = (await import(pathToFileURL(path.join(tree, "minimatch/dist/esm/index.js")).href)).Minimatch.prototype;
const original = make.make;
make.make = function () { calls.push(this); return original.call(this); };
const entries = memory[exported(memoryText, "normalizeExtraMemoryPathEntries")]("/srv/x",
  [{ path: "/srv/x/notes", pattern: crafted(6) }]);
memory[exported(memoryText, "matchesExtraMemoryPathEntry")](entries[0], "/srv/x/notes/a.md");
make.make = original;
const reached = Math.max(0, ...calls.map(item => item.globParts.length));
check(reached === 64, "le lecteur de mémoire ne reproduit plus l'avis : refaire l'analyse");

// ---- 3. GHSA-c859-jr93-m5j4: the four cases, then OpenClaw's writer and its reader's options.
const matches = (pattern, name, options) => own.minimatch(name, pattern, options);
const cases = {
  leading_negation: matches(own.escape("!secret.txt"), "passwd"),
  leading_comment: !matches(own.escape("#notes.md"), "#notes.md"),
  backslash_then_braces: matches(own.escape("x\\*{,}"), "x\\anything"),
  windows_braces: matches(own.escape("x{a,b}", { windowsPathsNoEscape: true, magicalBraces: true }), "xa",
    { windowsPathsNoEscape: true }),
};
check(Object.values(cases).every(Boolean), "un cas de l'avis n'est plus reproduit : refaire l'analyse");
const unitText = fs.readFileSync(chunks["src/daemon/systemd-unit.ts"], "utf8");
const render = (await load(chunks["src/daemon/systemd-unit.ts"]))[exported(unitText, "renderSystemdEnvironmentFile")];
const names = ["!a", "#a", "{a,b}", "x\\*{,}", "x\\{a,b}", "*", "?", "[ab]", "+(a)", "@(a|b)", "**", "..a", "a b",
  "\\", "\\\\", "[!a]", "[]", "%h", "%%", "a!b#c", "~", "$HOME", "é", "-a", "[[:alpha:]]"];
const roundtrip = names.map(name => {
  const file = `/srv/${name}/gateway.env`;
  const written = render(file);
  const [set] = new own.Minimatch(written.slice(1).replaceAll("%%", "%"),
    { nobrace: true, noext: true, noglobstar: true, platform: "linux", optimizationLevel: 0 }).set;
  return { file, written, same: set.every(part => typeof part === "string") && set.join("/") === file };
});
check(roundtrip.every(item => item.same),
  `relecture différente : ${roundtrip.filter(item => !item.same).map(item => item.file)}`);

// ---- 4. Copies of minimatch melted into other files, that npm audit cannot see.
const globIndex = path.join(tree, "npm/node_modules/glob/dist/commonjs/index.min.js");
const playwright = path.join(openclaw, "node_modules/playwright-core/lib/utilsBundle.js");
const melted = [];
for (const root of [tree]) {
  const stack = [root];
  while (stack.length) {
    const dir = stack.pop();
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const file = path.join(dir, entry.name);
      if (entry.isDirectory()) { if (entry.name !== "minimatch") stack.push(file); }
      else if (/\.[cm]?js$/.test(entry.name) && fs.readFileSync(file).includes("firstPhasePreProcess")) {
        const text = fs.readFileSync(file, "utf8");
        melted.push({ file: path.relative(tree, file), growth_bounded: text.includes("too many patterns from"),
          escape_leading: /"\\\\!"\)? ?\+ ?\w+\.slice\(1\)/.test(text) || file.includes("npm/node_modules/glob/") &&
            require(globIndex).escape("!a") === "\\!a" && require(globIndex).escape("#a") === "\\#a" });
      }
    }
  }
}
check(fs.existsSync(playwright) && melted.length === 3 &&
  melted.every(item => item.growth_bounded && item.escape_leading),
  `copie fondue inattendue ou vulnérable : ${JSON.stringify(melted)}`);

console.log(JSON.stringify({
  minimatch: JSON.parse(fs.readFileSync(path.join(tree, "minimatch/package.json"))).version,
  openclaw: JSON.parse(fs.readFileSync(path.join(openclaw, "package.json"))).version,
  uses, unused_imports: unused, memory_options: memoryOptions,
  growth_by_level: growth, vulnerable_step_entered: entered, memory_reader_variants: reached, escape_cases: cases,
  systemd_paths: roundtrip, melted_copies: melted, failures,
}));
process.exitCode = failures.length ? 1 : 0;
