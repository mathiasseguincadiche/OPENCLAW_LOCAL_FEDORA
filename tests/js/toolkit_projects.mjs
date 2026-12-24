// Drives the real plugin (commands, tool, file guard) with a stub host API and the real
// Python helper. Input: plugin path, runtime, JSON list of steps; output: JSON results.
import { register } from "node:module";
import { pathToFileURL } from "node:url";

// The host's transcript reader, served from the test's own sessions.
const store = `const find = (t) => {
  const s = globalThis.hostSessions[t.sessionKey];
  if (!s?.events || s.sessionId !== t.sessionId) throw new Error("transcript");
  return s.events; };
export const loadTranscriptEvents = async (t) => find(t);
export const readTranscriptStatsAsync = async (t) => ({ eventCount: find(t).length,
  sizeBytes: JSON.stringify(find(t)).length });`;
register("data:text/javascript," + encodeURIComponent(`export const resolve = (name, ctx, next) =>
  name === "openclaw/plugin-sdk/session-store-runtime"
    ? { url: "data:text/javascript," + ${JSON.stringify(encodeURIComponent(store))}, shortCircuit: true }
    : next(name, ctx);`));

const [pluginPath, runtime, json] = process.argv.slice(2);
const { sessions, steps } = JSON.parse(json);
process.env.OPENCLAW_LOCAL_FEDORA_ROOT = runtime;
globalThis.hostSessions = sessions;
const factories = [], commands = new Map(), hooks = {};
const plugin = (await import(pathToFileURL(pluginPath).href)).default;
plugin.register({
  registerTool: (factory) => factories.push(factory),
  registerCommand: (definition) => commands.set(definition.name, definition),
  on: (name, handler) => { hooks[name] = handler; },
  runtime: { state: { resolveStateDir: () => `${runtime}/state/openclaw` }, agent: { session: { getSessionEntryAsync: async ({ sessionKey }) => sessions[sessionKey] } } },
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
  } else if (step.kind === "hook") {
    out.push((await hooks[step.name](step.event, step.ctx ?? {})) ?? null);
  } else if (step.kind === "write") {
    out.push(hooks.before_message_write({ message: step.message }, {}) ?? null);
  } else {
    const tool = factories.map((f) => f(step.ctx)).find((t) => t?.name === "clawfedora_project");
    if (!tool) { out.push("absent"); continue; }
    try { out.push((await tool.execute("t", step.params)).details); }
    catch (error) { out.push(`refused ${error.message}`); }
  }
}
console.log(JSON.stringify(out));
