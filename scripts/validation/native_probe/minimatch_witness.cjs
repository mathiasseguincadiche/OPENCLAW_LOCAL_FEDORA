// CA-612-01, validation only: preloaded into the candidate Gateway with NODE_OPTIONS=--require,
// it records every pattern OpenClaw's own minimatch compiles and every escape() call, into
// the file named by G05_NET_WITNESS. Not shipped: the production unit never loads it.
"use strict";
const fs = require("node:fs");
const { registerHooks } = require("node:module");
const out = process.env.G05_NET_WITNESS;
const write = row => { try { fs.appendFileSync(out, JSON.stringify(row) + "\n", { mode: 0o600 }); } catch { /* witness only */ } };
globalThis.__minimatchWitness = (kind, pattern, level) => write({ kind, pid: process.pid,
  pattern: String(pattern).slice(0, 200), level: level ?? 1,
  caller: (new Error().stack.match(/openclaw\/dist\/([A-Za-z0-9_.-]+?)(?:-[A-Za-z0-9_-]{8})?\.m?js/) || [])[1] ?? "?" });
// openclaw's copy only: npm's own one lives under node_modules/npm.
const copy = /(?<!\/npm)\/node_modules\/minimatch\/dist\/(?:esm|commonjs)\/(index|escape)\.js$/;
registerHooks({ load(url, context, next) {
  const result = next(url, context);
  const found = url.match(copy);
  if (!found || result.source == null) return result;
  let source = String(result.source);
  if (found[1] === "index") {
    source = source.replace(/\n    make\(\) \{/, "$&\n        globalThis.__minimatchWitness('pattern', this.pattern, this.options.optimizationLevel);");
  } else {
    source = source.replace(/const escape = \(s, \{[^}]*\} = \{\}\) => \{/, "$&\n    globalThis.__minimatchWitness('escape', s);");
  }
  write({ kind: "instrumented", file: found[1], changed: source !== String(result.source), pid: process.pid });
  return { ...result, source };
} });
