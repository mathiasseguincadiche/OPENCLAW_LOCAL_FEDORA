// G05-T1 Control UI driver (Chromium through Playwright), loopback only.
// usage: node browser.mjs <plan.json>  -> one JSON object per line on stdout.
// Playwright is optional: without it the probe reports the browser cases NOT_RUN.
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const out = (value) => process.stdout.write(JSON.stringify(value) + "\n");
const redact = (text) => String(text).replace(/(token|bootstrapToken)=[^&\s]+/g, "$1=<masqué>");
let chromium;
try {
  ({ chromium } = require(process.env.G05_PLAYWRIGHT_MODULE || "playwright"));
} catch {
  out({ kind: "unavailable", reason: "playwright introuvable" });
  process.exit(0);
}
const plan = JSON.parse(readFileSync(process.argv[2], "utf8"));
const browser = await chromium.launch({ args: ["--no-proxy-server"] });
const context = await browser.newContext({ viewport: { width: 1280, height: 860 } });
const page = await context.newPage();
const external = new Set();
let sockets = 0;
page.on("websocket", () => { sockets += 1; });
page.on("request", (request) => {
  const host = new URL(request.url()).hostname;
  if (!["127.0.0.1", "localhost", "[::1]"].includes(host)) external.add(host);
});
try {
  for (const step of plan.steps) {
    const row = { kind: "step", label: step.label ?? Object.keys(step)[0] };
    try {
      if (step.signal) writeFileSync(step.signal, "ready");
      if (step.waitFile) {
        const deadline = Date.now() + (step.timeout ?? 60000);
        while (!existsSync(step.waitFile)) {
          if (Date.now() > deadline) throw new Error("waitFile timeout");
          await page.waitForTimeout(250);
        }
      }
      if (step.reload) await page.reload({ waitUntil: "domcontentloaded", timeout: 30000 });
      if (step.goto) await page.goto(step.goto, { waitUntil: "domcontentloaded", timeout: 30000 });
      if (step.wait) await page.waitForTimeout(step.wait);
      if (step.waitText) {
        await page.getByText(step.waitText, { exact: false }).first()
          .waitFor({ timeout: step.timeout ?? 30000 });
      }
      if (step.fill) await page.locator(step.fill).first().fill(step.value);
      if (step.press) await page.locator(step.press).first().press(step.key);
      if (step.click) await page.locator(step.click).first().click({ timeout: step.timeout ?? 10000 });
      if (step.setFiles) await page.locator(step.setFiles).first().setInputFiles(step.files);
      if (step.text) {
        row.text = redact((await page.locator("body").innerText()).replace(/\s+/g, " "))
          .slice(0, step.chars ?? 600);
      }
      if (step.contains) row.contains = (await page.locator("body").innerText()).includes(step.contains);
      if (step.labels) {
        row.labels = await page.locator(step.labels).evaluateAll((nodes) => nodes
          .map((node) => node.getAttribute("aria-label") || node.getAttribute("title") || "")
          .filter(Boolean).slice(0, 80));
      }
      if (step.count) row.count = await page.locator(step.count).count();
      if (step.shot) await page.screenshot({ path: step.shot });
      row.ok = true;
    } catch (error) {
      row.ok = false;
      row.error = redact(String(error.message).split("\n")[0]).slice(0, 240);
    }
    out(row);
  }
} finally {
  out({ kind: "network", websockets: sockets, externalHosts: [...external].sort() });
  await browser.close();
}
