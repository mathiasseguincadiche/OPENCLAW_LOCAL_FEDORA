// G05-T2b (CA-573-03), validation only: one Gateway WebSocket connection with chosen
// upgrade headers (forged identity headers included), client shape, scopes and optional
// password, then the plan's steps. Reports the hello role and scopes and each step's
// outcome; never a token, a password or a payload. Secrets come only from this process's
// environment (G05_ID_PASSWORD, G05_ID_AUTHORIZATION), never from the plan file.
// usage: node identity_client.mjs <plan.json>  -> one JSON object per line on stdout.
import { readFileSync } from "node:fs";
const plan = JSON.parse(readFileSync(process.argv[2], "utf8"));
const out = (value) => process.stdout.write(JSON.stringify(value) + "\n");
const password = process.env.G05_ID_PASSWORD || "";
const authorization = process.env.G05_ID_AUTHORIZATION || "";
const ws = new WebSocket(plan.url, { headers: {
  ...(plan.headers ?? {}), ...(authorization ? { Authorization: authorization } : {}) } });
let next = 0;
const pending = new Map();
const send = (method, params) => new Promise((resolve) => {
  const id = String(++next);
  pending.set(id, resolve);
  ws.send(JSON.stringify({ type: "req", id, method, params }));
});
ws.onmessage = async (event) => {
  const message = JSON.parse(String(event.data));
  if (message.type === "res" && pending.has(message.id)) {
    pending.get(message.id)(message);
    pending.delete(message.id);
    return;
  }
  if (message.type !== "event" || message.event !== "connect.challenge") return;
  const hello = await send("connect", {
    minProtocol: 3, maxProtocol: 99, client: plan.client, role: "operator",
    scopes: plan.scopes ?? [], caps: [], commands: [], permissions: {},
    auth: password ? { password } : {}, locale: "fr-FR",
    userAgent: "g05-identity-probe",
  });
  if (!hello.ok) {
    out({ kind: "connect_error", code: hello.error?.code ?? null,
      message: String(hello.error?.message ?? "").slice(0, 160),
      details: hello.error?.details?.code ?? null });
    ws.close();
    return;
  }
  const auth = hello.payload?.auth ?? {};
  out({ kind: "hello", role: auth.role ?? null, scopes: auth.scopes ?? [],
    deviceToken: Boolean(auth.deviceToken),
    ...(plan.listMethods ? { methods: hello.payload?.features?.methods ?? [] } : {}) });
  for (const step of plan.steps ?? []) {
    const result = await send(step.method, step.params ?? {});
    const row = { kind: "res", label: step.label ?? step.method, ok: result.ok,
      code: result.error?.code ?? null,
      message: String(result.error?.message ?? "").slice(0, 160) };
    // Counts only (device.pair.list): paired devices, and those approved with operator.admin.
    // A browser's credential also names the rights of its identity: see device_credential.mjs.
    if (step.countPaired && result.ok) {
      const paired = Array.isArray(result.payload?.paired) ? result.payload.paired : [];
      row.paired = paired.length;
      row.pairedWithAdmin = paired.filter((d) => JSON.stringify([d.scopes, d.approvedScopes]).includes("operator.admin")).length;
    }
    out(row);
  }
  ws.close();
};
ws.onerror = (error) => out({ kind: "ws_error", message: String(error.message ?? "error").slice(0, 160) });
ws.onclose = (event) => {
  out({ kind: "close", code: event.code, reason: String(event.reason).slice(0, 160) });
  process.stdout.write("", () => process.exit(0));  // a long answer is flushed first
};
setTimeout(() => { out({ kind: "timeout" }); process.exit(0); }, plan.timeoutMs ?? 30000);
