// Prints, as JSON, which role each tool of the native toolkit is offered to.
// The plugin is registered against a stub API: nothing is executed.
import { pathToFileURL } from "node:url";

const [pluginPath, rolesJson] = process.argv.slice(2);
const roles = JSON.parse(rolesJson);
process.env.OPENCLAW_LOCAL_FEDORA_ROOT = "/nonexistent-runtime";
const factories = [];
const plugin = (await import(pathToFileURL(pluginPath).href)).default;
plugin.register({ registerTool: (factory) => factories.push(factory) });
const offered = {};
for (const factory of factories) {
  for (const role of roles) {
    const tool = factory({ agentId: role, workspaceDir: "/nonexistent-workspace" });
    if (tool) (offered[tool.name] ??= []).push(role);
  }
}
for (const name of Object.keys(offered)) offered[name].sort();
console.log(JSON.stringify(offered));
