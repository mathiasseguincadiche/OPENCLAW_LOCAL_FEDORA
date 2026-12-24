// Prints, as JSON, which role each tool of the native toolkit is offered to.
// The plugin is registered against a stub API: nothing is executed.
import { createHash } from "node:crypto";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const [pluginPath, rolesJson] = process.argv.slice(2);
const roles = JSON.parse(rolesJson);
// clawfedora_project is offered only in a session bound by a person: every other tool
// is listed for a free session, then this one for a bound session.
const runtime = mkdtempSync(join(tmpdir(), "toolkit-roles-"));
process.env.OPENCLAW_LOCAL_FEDORA_ROOT = runtime;
const folder = join(runtime, "state/session-projects");
mkdirSync(folder, { recursive: true });
for (const role of roles) {
  const name = createHash("sha256").update(`agent:${role}:bound`).digest("hex");
  writeFileSync(join(folder, `${name}.json`), JSON.stringify({ session_id: "session-1" }));
}
const factories = [];
const plugin = (await import(pathToFileURL(pluginPath).href)).default;
plugin.register({ registerTool: (factory) => factories.push(factory) });
const offered = {};
for (const factory of factories) {
  for (const role of roles) {
    const context = { agentId: role, workspaceDir: "/nonexistent-workspace" };
    const free = factory(context);
    const bound = factory({ ...context, sessionKey: `agent:${role}:bound`, sessionId: "session-1" });
    const stale = factory({ ...context, sessionKey: `agent:${role}:bound`, sessionId: "session-2" });
    if ((bound?.name === "clawfedora_project") !== Boolean(bound && !free && !stale))
      throw new Error(`offer differs with the binding: ${bound?.name ?? free?.name}`);
    if (bound) (offered[bound.name] ??= []).push(role);
  }
}
for (const name of Object.keys(offered)) offered[name].sort();
console.log(JSON.stringify(offered));
