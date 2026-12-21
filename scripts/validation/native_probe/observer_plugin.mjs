// G05-T1 observer plugin, loaded only into the probe's throwaway profile.
// It records which hooks the Gateway really emits, with the turn nonce, run id and
// session key. It changes a turn only when the prompt carries a synthetic marker
// (G05-MARK-BLOCK, -THROW, -SLOW) to measure the gate contract of before_agent_run.
// It is not an admission gate and is never installed anywhere else.
import { appendFileSync } from "node:fs";

const NONCE = /G05-N-[0-9a-f]{8}/g;
const HOOKS = [
  "before_agent_run", "agent_turn_prepare", "before_model_resolve", "before_prompt_build",
  "llm_input", "llm_output", "model_call_started", "model_call_ended", "before_tool_call",
  "before_agent_reply", "before_agent_finalize", "agent_end", "session_end", "message_received",
];
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
const lastNonce = (value) => {
  const found = JSON.stringify(value ?? {}).match(NONCE);
  return found ? found[found.length - 1] : null;
};
// Every distinct nonce of the event, in order: the probe attributes the hook to the most
// recently issued one, since history and runtime context only quote earlier turns.
const allNonces = (value) => [...new Set(JSON.stringify(value ?? {}).match(NONCE) ?? [])];

export default {
  id: "g05-probe",
  name: "G05 probe",
  register(api) {
    const log = api.pluginConfig?.log;
    if (!log) return;
    const record = (value) => appendFileSync(log, JSON.stringify({ at: Date.now(), ...value }) + "\n");
    for (const hook of HOOKS) {
      try {
        api.on(hook, async (event, ctx) => {
          const nonce = lastNonce(event);
          record({ hook, nonce, nonces: allNonces(event), agentId: ctx?.agentId ?? null, sessionKey: ctx?.sessionKey ?? null,
            runId: ctx?.runId ?? event?.runId ?? null, success: event?.success ?? null,
            // Field names only (never values), to explain a missing nonce.
            eventKeys: hook === "before_agent_run" ? Object.keys(event ?? {}).sort() : undefined });
          if (hook !== "before_agent_run") return undefined;
          const text = JSON.stringify(event ?? {});
          if (text.includes("G05-MARK-BLOCK")) {
            return { outcome: "block", reason: "g05-probe", message: "Bloqué par la sonde G05" };
          }
          if (text.includes("G05-MARK-THROW")) throw new Error("g05 probe failure");
          if (text.includes("G05-MARK-SLOW")) {
            await sleep(20000);
            record({ hook: "slow_handler_finished", nonce });
          }
          return undefined;
        });
        record({ hook: "registered", name: hook });
      } catch (error) {
        record({ hook: "registration_refused", name: hook, error: String(error?.message ?? error).slice(0, 200) });
      }
    }
  },
};
