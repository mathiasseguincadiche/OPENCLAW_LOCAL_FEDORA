// Validation only. Since the update of 26 December 2026, a browser signed in through the
// relay keeps a personal credential, bound to its key. This client signs in once like that browser, then presents
// the credential elsewhere. Reports the scopes or the refusal; never the credential itself.
// The key and the credential stay in one private file of the disposable profile.
// usage: node device_credential.mjs <plan.json>  -> one JSON object per line on stdout.
//   {store, client, scopes, tries: [{label, url, headers, authorization, issue, otherKey}]}
//   ``authorization`` names an environment variable. ``http`` tries send a bearer instead.
import { createHash, generateKeyPairSync, createPrivateKey, createPublicKey, sign } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
const plan = JSON.parse(readFileSync(process.argv[2], "utf8"));
const out = (value) => process.stdout.write(JSON.stringify(value) + "\n");
const newKey = () => generateKeyPairSync("ed25519").privateKey.export({ type: "pkcs8", format: "pem" });
const kept = existsSync(plan.store)
  ? JSON.parse(readFileSync(plan.store, "utf8")) : { key: newKey(), token: "", scopes: [] };

function device(pem, token, nonce, scopes) {
  const key = createPrivateKey(pem);
  const raw = createPublicKey(key).export({ type: "spki", format: "der" }).subarray(-32);
  const id = createHash("sha256").update(raw).digest("hex");
  const signedAt = Date.now();
  const text = ["v3", id, plan.client.id, plan.client.mode, "operator", scopes.join(","),
    String(signedAt), token, nonce, plan.client.platform.toLowerCase(), ""].join("|");
  return { id, publicKey: raw.toString("base64url"), nonce, signedAt,
    signature: sign(null, Buffer.from(text), key).toString("base64url") };
}

let build = "";
const attempt = (step) => new Promise((resolve) => {
  const secret = step.authorization ? process.env[step.authorization] : "";
  const ws = new WebSocket(step.url, { headers: {
    ...(step.headers ?? {}), ...(secret ? { Authorization: secret } : {}) } });
  const row = { label: step.label, scopes: null, refusal: null };
  const done = () => { clearTimeout(timer); resolve(row); };
  const timer = setTimeout(() => { row.refusal ??= "timeout"; ws.close(); done(); }, 20000);
  ws.onmessage = (event) => {
    const message = JSON.parse(String(event.data));
    if (message.event === "connect.challenge") {
      // Later, only the rights it was given: a refusal is then about the credential itself.
      const token = step.issue ? "" : kept.token;
      const scopes = step.issue ? plan.scopes : kept.scopes;
      ws.send(JSON.stringify({ type: "req", id: "1", method: "connect", params: {
        minProtocol: 3, maxProtocol: 99,
        client: build ? { ...plan.client, buildId: build } : plan.client, role: "operator",
        scopes, caps: [], commands: [], permissions: {}, locale: "fr-FR",
        auth: token ? { deviceToken: token } : {}, userAgent: "g05-device-credential",
        device: device(step.otherKey ? newKey() : kept.key, token, message.payload.nonce,
          scopes) } }));
    } else if (message.type === "res" && message.id === "1") {
      if (message.ok) {
        const auth = message.payload?.auth ?? {};
        row.scopes = [...(auth.scopes ?? [])].sort();
        if (step.issue) {
          kept.token = auth.deviceToken ?? "";
          kept.scopes = auth.scopes ?? [];
          row.issued = Boolean(kept.token);
          writeFileSync(plan.store, JSON.stringify(kept), { mode: 0o600 });
        }
      } else {
        row.refusal = [message.error?.code ?? null, message.error?.details?.code ?? null];
        // The Gateway only talks to its own page, and names its build: what a reload brings.
        const named = message.error?.details?.gatewayBuildId;
        if (named && !build) { build = named; row.reload = true; }
      }
      ws.close();
    }
  };
  ws.onerror = () => { row.refusal ??= "ws_error"; };
  ws.onclose = done;
});

for (const step of plan.tries) {
  if (!step.issue && !kept.token) {
    out({ label: step.label, refusal: "no credential to try", scopes: null, skipped: true });
  } else if (step.http) {
    const answer = await fetch(step.http, { method: "POST", body: "{}", headers: {
      ...(step.headers ?? {}), Authorization: `Bearer ${kept.token}` } });
    out({ label: step.label, status: answer.status });
  } else {
    let row = await attempt(step);
    if (row.reload) row = await attempt(step);
    out(row);
  }
}
