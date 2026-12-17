// Exercise the real plugin and real child process, not a mock of execFile.
import { pathToFileURL } from "node:url";
const [pluginPath, runtime, json] = process.argv.slice(2);
for (const [name, value] of Object.entries(JSON.parse(json))) process.env[name] = value;
process.env.OPENCLAW_LOCAL_FEDORA_ROOT = runtime;
const factories = [];
const plugin = (await import(pathToFileURL(pluginPath).href)).default;
plugin.register({registerTool: factory => factories.push(factory)});
const context = {agentId: "chef-operations", workspaceDir: runtime};
const tool = factories.map(factory => factory(context))
  .find(candidate => candidate?.name === "clawfedora_tool_status");
if (!tool) throw new Error("tool missing");
const result = await tool.execute("test", {}, undefined);
console.log(JSON.stringify(result.details));
