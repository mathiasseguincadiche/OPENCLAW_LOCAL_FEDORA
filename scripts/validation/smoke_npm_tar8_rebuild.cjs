"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { run } = require("./smoke_npm_tar8_prototype.cjs");

const [root, evidence] = process.argv.slice(2);
if (!root || !evidence || !fs.existsSync(path.join(evidence, "build-report.json"))) {
  throw new Error("Verified runtime archive required");
}
const result = run(root, "rebuilt");
const report = {
  schema: 1,
  assessment: result.passed ? "REBUILT_RUNTIME_SMOKE_PASS_REQUIRES_AUDIT" : "REBUILT_RUNTIME_REGRESSION",
  rebuilt: true,
  tested: result.cases.length,
  passed: result.cases.filter(c => c.ok).length,
  result,
  strict_audit: "NOT_RUN",
  registry_installability_qualified: false,
  deployment_approved: false,
};
fs.writeFileSync(path.join(evidence, "runtime-smoke.json"), JSON.stringify(report, null, 2) + "\n");
console.log(JSON.stringify({ ...report, result: undefined }));
if (!result.passed || result.cases.length !== 24) process.exitCode = 1;
