// Drive the real toolkit hooks (G05-T2a) with a real child process standing in for
// python -m clawfedora.native_admission. The fake helper's behaviour is read from
// <runtime>/mode, one scenario per call; the helper logs what it receives.
import { pathToFileURL } from "node:url";
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { join } from "node:path";
const [pluginPath, runtime, scenarios] = process.argv.slice(2);
process.env.OPENCLAW_LOCAL_FEDORA_ROOT = runtime;
const hooks = {};
const plugin = (await import(pathToFileURL(pluginPath).href)).default;
plugin.register({
  registerTool: () => {},
  on: (name, handler, options) => { hooks[name] = { handler, options }; },
});
const wait = (ms) => new Promise(resolve => setTimeout(resolve, ms));
const lines = (name) => existsSync(join(runtime, name)) ?
  readFileSync(join(runtime, name), "utf8").trim().split("\n").filter(Boolean) : [];
const ctx = (runId, extra = {}) => ({
  runId, agentId: "chef-operations", sessionKey: "agent:chef-operations:main",
  sessionId: "s-" + runId, modelProviderId: "ollama", modelId: "m", ...extra,
});
const results = { registered: Object.fromEntries(
  Object.entries(hooks).map(([name, hook]) => [name, hook.options ?? null])) };
for (const step of JSON.parse(scenarios)) {
  writeFileSync(join(runtime, "mode"), step.mode);
  const started = Date.now();
  let outcome;
  if (step.renew) writeFileSync(join(runtime, "renew"), step.renew);
  if (step.action === "end") {
    await hooks.agent_end.handler({ runId: step.runId, success: true }, { runId: step.runId });
    await wait(300);
    outcome = null;
  } else if (step.action === "pause") {
    await wait(step.ms ?? 300);
    outcome = null;
  } else {
    const context = step.noRuntime ? (delete process.env.OPENCLAW_LOCAL_FEDORA_ROOT, ctx(step.runId))
      : ctx(step.runId, step.ctx ?? {});
    outcome = await hooks.before_agent_run.handler({ prompt: step.prompt ?? "bonjour" }, context);
    process.env.OPENCLAW_LOCAL_FEDORA_ROOT = runtime;
  }
  results[step.name] = { outcome: outcome ?? null, ms: Date.now() - started,
    released: lines("released"), ended: lines("ended"), eof: lines("eof") };
}
console.log(JSON.stringify(results));
process.exit(0);
