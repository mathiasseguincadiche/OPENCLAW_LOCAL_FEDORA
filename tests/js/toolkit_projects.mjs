// Drives the real plugin (commands, tool, file guard) with a stub host API and the real
// Python helper. Input: plugin path, runtime, JSON list of steps; output: JSON results.
import { pathToFileURL } from "node:url";

const [pluginPath, runtime, json] = process.argv.slice(2);
const { sessions, steps } = JSON.parse(json);
process.env.OPENCLAW_LOCAL_FEDORA_ROOT = runtime;
const factories = [], commands = new Map(), hooks = {};
const plugin = (await import(pathToFileURL(pluginPath).href)).default;
plugin.register({
  registerTool: (factory) => factories.push(factory),
  registerCommand: (definition) => commands.set(definition.name, definition),
  on: (name, handler) => { hooks[name] = handler; },
  runtime: { agent: { session: { getSessionEntryAsync: async ({ sessionKey }) => sessions[sessionKey] } } },
});
const out = [];
for (const step of steps) {
  if (step.kind === "definitions") {
    out.push([...commands.values()].map(({ name, requireAuth, requiredScopes }) =>
      ({ name, requireAuth, requiredScopes })));
  } else if (step.kind === "command") {
    out.push(await commands.get(step.name).handler(step.ctx));
  } else if (step.kind === "guard") {
    out.push((await hooks.before_tool_call(step.event, step.ctx))?.block === true);
  } else {
    const tool = factories.map((f) => f(step.ctx)).find((t) => t?.name === "clawfedora_project");
    if (!tool) { out.push("absent"); continue; }
    try { out.push((await tool.execute("t", step.params)).details); }
    catch (error) { out.push(`refused ${error.message}`); }
  }
}
console.log(JSON.stringify(out));
