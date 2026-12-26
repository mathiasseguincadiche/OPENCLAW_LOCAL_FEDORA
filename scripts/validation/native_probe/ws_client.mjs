// G05-T1 minimal Gateway WebSocket client (protocol 4), for the loopback probe only.
// usage: node ws_client.mjs <plan.json>  -> one JSON object per line on stdout.
// The plan names the URL, the shared token (or null), the declared scopes, an optional
// Origin and client identity, then RPC steps. Secrets are never printed: only the
// role, scopes and the presence of a device token are reported from hello-ok.
import { readFileSync } from "node:fs";

const plan = JSON.parse(readFileSync(process.argv[2], "utf8"));
const out = (value) => process.stdout.write(JSON.stringify(value) + "\n");
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
const options = plan.origin ? { headers: { Origin: plan.origin } } : undefined;
const ws = new WebSocket(plan.url, options);
const pending = new Map();
const events = [];
let seq = 0;
let started = false;

const request = (method, params) => new Promise((resolve) => {
  const id = `r${++seq}`;
  pending.set(id, resolve);
  ws.send(JSON.stringify({ type: "req", id, method, params }));
});

async function call(step) {
  const deadline = Date.now() + (step.retryUnavailableMs ?? plan.retryUnavailableMs ?? 0);
  for (;;) {
    const res = await request(step.method, step.params ?? {});
    const retry = !res.ok && res.error?.code === "UNAVAILABLE" && res.error?.retryable;
    if (!retry || Date.now() > deadline) return res;
    await sleep(res.error?.retryAfterMs ?? 500);
  }
}

const summarize = (list, nonce, marker) => {
  const counts = {};
  let nonceInDeltas = false;
  let markerEvents = 0;
  for (const item of list) {
    if (["tick", "health", "presence", "connect.challenge"].includes(item.event)) continue;
    const name = `${item.event}:${item.payload?.state ?? item.payload?.stream ?? "-"}`;
    counts[name] = (counts[name] ?? 0) + 1;
    const text = JSON.stringify(item.payload ?? {});
    if (nonce && item.event === "chat" && text.includes(nonce)) nonceInDeltas = true;
    if (marker && text.includes(marker)) markerEvents += 1;
  }
  return { counts, nonceInDeltas, markerEvents };
};

async function run() {
  const hello = await request("connect", {
    minProtocol: 4, maxProtocol: 4,
    client: plan.client ?? { id: "gateway-client", version: "g05", platform: "linux", mode: "backend" },
    role: "operator", scopes: plan.scopes ?? [], caps: [], commands: [], permissions: {},
    auth: plan.token ? { token: plan.token } : {}, locale: "fr-FR", userAgent: "g05-probe",
  });
  out({ kind: "hello", ok: hello.ok, error: hello.error ?? null,
    auth: hello.payload?.auth ? { role: hello.payload.auth.role, scopes: hello.payload.auth.scopes,
      deviceToken: Boolean(hello.payload.auth.deviceToken) } : null,
    // G05-T2b: advertised methods with one of the requested prefixes (names only).
    methods: plan.listMethods ? (hello.payload?.features?.methods ?? [])
      .filter((m) => plan.listMethods.some((prefix) => m.startsWith(prefix))).sort() : undefined });
  if (!hello.ok) return;
  for (const step of plan.steps ?? []) {
    if (step.sleep) { await sleep(step.sleep); continue; }
    const from = events.length;
    const res = await call(step);
    if (step.wait) await sleep(step.wait);
    out({ kind: "step", label: step.label ?? step.method, ok: res.ok, error: res.error ?? null,
      payload: step.keepPayload ? res.payload : undefined, ...summarize(events.slice(from), step.nonce, step.marker) });
  }
}

ws.onmessage = (message) => {
  const frame = JSON.parse(message.data);
  if (frame.type === "res" && pending.has(frame.id)) {
    pending.get(frame.id)(frame);
    pending.delete(frame.id);
  } else if (frame.type === "event") {
    events.push({ event: frame.event, payload: frame.payload });
    if (frame.event === "connect.challenge" && !started) {
      started = true;
      run().catch((error) => out({ kind: "client_error", error: String(error).slice(0, 200) }))
        .finally(() => ws.close());
    }
  }
};
ws.onclose = (event) => {
  out({ kind: "close", code: event.code, reason: String(event.reason).slice(0, 200) });
  process.stdout.write("", () => process.exit(0));  // a long answer is flushed first
};
ws.onerror = () => out({ kind: "ws_error" });
setTimeout(() => { out({ kind: "timeout" }); process.exit(3); }, plan.timeoutMs ?? 60000);
