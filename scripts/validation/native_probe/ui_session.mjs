// G05-T2b Control UI session driver (Chromium through Playwright), loopback only.
// usage: node ui_session.mjs <plan.json>  -> one JSON object per line on stdout.
// One persistent page across steps, so the harness can act between them (signal and
// waitFile). Logged: the role and scopes of each hello-ok and the codes of refused
// frames, never a token. "storage" reports key names, lengths and whether a value
// contains the shared secret (G05_SHARED) or any of G05_SECRETS, never the values. "rpc" sends one request
// over the page's own Gateway socket, with the authority of that browser.
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const out = (v) => process.stdout.write(JSON.stringify(v) + "\n");
const { chromium } = require(process.env.G05_PLAYWRIGHT_MODULE || "playwright");
const plan = JSON.parse(readFileSync(process.argv[2], "utf8"));
const browser = await chromium.launch({ args: ["--no-proxy-server"] });
// G05-T2b (CA-573-03): HTTP credentials for an authenticating local proxy, taken only
// from this process's environment (never from the plan file), and the proxy's own
// address counted as local rather than external.
const httpUser = process.env.G05_HTTP_USER, httpPassword = process.env.G05_HTTP_PASSWORD;
const context = await browser.newContext({ viewport: { width: 1280, height: 860 },
  ...(httpUser && httpPassword
    ? { httpCredentials: { username: httpUser, password: httpPassword } } : {}) });
const localHosts = ["127.0.0.1", "localhost", "[::1]", ...(plan.localHosts ?? [])];
const secrets = [process.env.G05_SHARED, ...(process.env.G05_SECRETS ?? "").split(",")]
  .filter((value) => value && value.length >= 8);
await context.addInitScript(() => {
  const Orig = window.WebSocket; window.__g05 = { socks: [] };
  const W = function (...a) { const s = new Orig(...a); window.__g05.socks.push(s); return s; };
  W.prototype = Orig.prototype; for (const k of ["CONNECTING","OPEN","CLOSING","CLOSED"]) W[k] = Orig[k];
  window.WebSocket = W;
});
const page = await context.newPage();
const external = new Set();
page.on("request", (r) => { const h = new URL(r.url()).hostname; if (!localHosts.includes(h)) external.add(h); });
page.on("websocket", (ws) => ws.on("framereceived", (f) => {
  try { const m = JSON.parse(f.payload);
    if (m.type === "res" && m.payload?.type === "hello-ok") out({ kind: "hello", role: m.payload.auth?.role, scopes: m.payload.auth?.scopes, deviceToken: Boolean(m.payload.auth?.deviceToken), roleAllowsAdmin: m.payload.auth?.roleAllowsAdmin });
    else if (m.type === "res" && !m.ok) out({ kind: "res_error", code: m.error?.code, message: String(m.error?.message).slice(0, 160), details: m.error?.details?.code ?? null });
    else if (m.type === "event" && /pair|device/.test(m.event)) out({ kind: "event", event: m.event, keys: Object.keys(m.payload ?? {}) });
  } catch {}
}));
for (const step of plan.steps) {
  const row = { kind: "step", label: step.label ?? Object.keys(step)[0] };
  try {
    if (step.signal) writeFileSync(step.signal, "ready");
    if (step.waitFile) { const d = Date.now() + (step.timeout ?? 90000); while (!existsSync(step.waitFile)) { if (Date.now() > d) throw new Error("waitFile timeout"); await page.waitForTimeout(300); } }
    if (step.reload) await page.reload({ waitUntil: "domcontentloaded", timeout: 30000 });
    if (step.goto) await page.goto(step.goto, { waitUntil: "domcontentloaded", timeout: 30000 });
    if (step.wait) await page.waitForTimeout(step.wait);
    if (step.waitText) await page.getByText(step.waitText, { exact: false }).first().waitFor({ timeout: step.timeout ?? 30000 });
    if (step.fill) await page.locator(step.fill).first().fill(step.value, { timeout: step.timeout ?? 10000 });
    if (step.press) await page.locator(step.press).first().press(step.key, { timeout: step.timeout ?? 10000 });
    if (step.click) await page.locator(step.click).first().click({ timeout: step.timeout ?? 10000 });
    if (step.text) row.text = (await page.locator("body").innerText()).replace(/\s+/g, " ").slice(0, step.chars ?? 600);
    if (step.storage) row.storage = await page.evaluate((list) => { const scan = (st) => Object.keys(st).map((k) => ({ k, len: st.getItem(k).length, hasShared: list.some((tok) => st.getItem(k).includes(tok)) })); return { local: scan(localStorage), session: scan(sessionStorage) }; }, secrets);
    if (step.shot) await page.screenshot({ path: step.shot });
    if (step.rpc) row.res = await page.evaluate(async ([method, params]) => {
      const s = [...window.__g05.socks].reverse().find((x) => x.readyState === 1);
      if (!s) return { noSocket: true };
      const id = "g05-" + Math.random().toString(16).slice(2);
      return await new Promise((done) => {
        const on = (e) => { try { const m = JSON.parse(e.data); if (m.id === id) { s.removeEventListener("message", on); done({ ok: m.ok, code: m.error?.code ?? null, message: m.error ? String(m.error.message).slice(0, 200) : null, payloadKeys: m.ok && m.payload && typeof m.payload === "object" ? Object.keys(m.payload).slice(0, 12) : null }); } } catch {} };
        s.addEventListener("message", on);
        s.send(JSON.stringify({ type: "req", id, method, params }));
        setTimeout(() => done({ timeout: true }), 20000);
      });
    }, [step.rpc, step.params ?? {}]);
    row.ok = true;
  } catch (e) { row.ok = false; row.error = String(e.message).split("\n")[0].replace(/(token|bootstrapToken)=[^&\s]+/g, "$1=<masqué>").slice(0, 240); }
  out(row);
}
out({ kind: "network", externalHosts: [...external].sort() });
await browser.close();
