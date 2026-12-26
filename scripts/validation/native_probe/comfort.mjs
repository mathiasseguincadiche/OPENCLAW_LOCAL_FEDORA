// G05-C Control UI comfort driver (Chromium through Playwright), relay addresses only.
// usage: node comfort.mjs <plan.json>  -> one JSON object per line on stdout.
// plan: {part, origin, shots?, stopFile?}. Credentials come from the environment, never from
// the plan. axe-core is read from G05_AXE: a tool of the check, not a dependency of ClawFedora.
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { chromium } = require(process.env.G05_PLAYWRIGHT_MODULE || "playwright");
const plan = JSON.parse(readFileSync(process.argv[2], "utf8"));
const out = (label, value) => process.stdout.write(JSON.stringify({ label, value }) + "\n");
const PAGES = { chat: plan.chat, sessions: "/sessions", projects: "/projects", skills: "/skills",
  appearance: "/settings/appearance" };
const RULES = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const browser = await chromium.launch({ args: ["--no-proxy-server"] });
const open = async (options = {}) => (await browser.newContext({
  viewport: { width: 1280, height: 860 }, locale: "fr-FR", ...options,
  httpCredentials: { username: process.env.G05_HTTP_USER, password: process.env.G05_HTTP_PASSWORD },
})).newPage();
const visit = async (page, path) => {
  await page.goto(plan.origin + path, { waitUntil: "domcontentloaded", timeout: 30000 });
  // Loaded: the text has not changed for two seconds.
  let last = null, same = 0;
  for (let i = 0; i < 60 && (same < 4 || i < 6); i++) {
    await page.waitForTimeout(500);
    const now = await page.locator("body").innerText();
    same = now === last ? same + 1 : 0;
    last = now;
  }
};
const shot = (page, name) => (plan.shots ? page.screenshot({ path: `${plan.shots}/${name}.png` }) : null);
// The page can keep the previous conversation, hidden: only the visible one counts.
const said = async (page) => (await page.locator("[role=log]").filter({ visible: true }).allInnerTexts()).join("\n");
const until = async (page, text, budget = 25000) => {
  for (const end = Date.now() + budget; Date.now() < end; await page.waitForTimeout(300))
    if ((await said(page)).match(text)) return true;
  throw new Error(`absent de la conversation : ${text}`);
};
const focused = (page) => page.evaluate(() => {
  let e = document.activeElement;
  while (e?.shadowRoot?.activeElement) e = e.shadowRoot.activeElement;
  if (!e || e === document.body) return null;
  const box = e.getBoundingClientRect();
  return { tag: e.tagName.toLowerCase(), box: [box.x, box.y, box.width, box.height],
    name: (e.getAttribute("aria-label") || e.innerText || e.placeholder || e.title || "")
      .trim().replace(/\s+/g, " ").slice(0, 60) };
});
// What the eye sees: the area around a control.
const area = async (page, [x, y, w, h]) => {
  const size = page.viewportSize(), left = Math.max(0, x - 14), top = Math.max(0, y - 14);
  const clip = { x: left, y: top, width: Math.min(size.width - left, w + 28),
    height: Math.min(size.height - top, h + 28) };
  if (clip.width < 1 || clip.height < 1) return null;
  return page.screenshot({ clip, animations: "disabled", caret: "hide" });
};
// Remember where every scrollable area is; given a rank, put them back as they were.
const scroll = (page, rank) => page.evaluate((wanted) => {
  const kept = (window.g05Scroll ??= []);
  if (wanted !== undefined) {
    for (const [e, top, left] of kept[wanted]) [e.scrollTop, e.scrollLeft] = [top, left];
    return wanted;
  }
  const all = [], walk = (root) => { for (const e of root.querySelectorAll("*")) {
    if (e.scrollHeight > e.clientHeight || e.scrollWidth > e.clientWidth) all.push([e, e.scrollTop, e.scrollLeft]);
    if (e.shadowRoot) walk(e.shadowRoot); } };
  walk(document);
  return kept.push(all) - 1;
}, rank);
const parts = {
  async rules() {
    const axe = readFileSync(process.env.G05_AXE, "utf8");
    for (const colorScheme of ["light", "dark"]) {
      const page = await open({ colorScheme });
      for (const [name, path] of Object.entries(PAGES)) {
        await visit(page, path);
        if (name === "chat") await until(page, "Réponse riche");
        if (name === "chat") out(`look ${colorScheme}`, await page.evaluate(() => ({
          lang: document.documentElement.lang, theme: document.documentElement.dataset.themeResolved,
          background: getComputedStyle(document.body).backgroundColor,
          rich: ["pre", "table", "ul"].every((t) => document.querySelector(`[role=log] ${t}`)) })));
        out(`rules ${colorScheme} ${name}`, await page.evaluate(async ([source, runOnly]) => {
          (0, eval)(source);
          const found = await window.axe.run(document, { runOnly });
          return { passed: found.passes.length, violations: found.violations.map((v) => ({
            id: v.id, impact: v.impact, count: v.nodes.length,
            where: v.nodes.slice(0, 3).map((n) => n.target.join(" ").slice(0, 120)) })) };
        }, [axe, RULES]));
        await shot(page, `${colorScheme}-${name}`);
      }
      await page.context().close();
    }
  },
  async sizes() {
    // A 200 % zoom of a 1280 x 860 window is a 640 x 430 page drawn twice as large.
    for (const [size, width, height, deviceScaleFactor] of [["320", 320, 700, 1],
      ["390", 390, 844, 1], ["zoom200", 640, 430, 2], ["1920", 1920, 1080, 1]]) {
      const page = await open({ viewport: { width, height }, deviceScaleFactor });
      for (const [name, path] of Object.entries(PAGES)) {
        await visit(page, path);
        if (name === "chat") await until(page, "Réponse riche");
        if (name === "chat") await page.waitForTimeout(1000);
        out(`size ${size} ${name}`, await page.evaluate(() => {
          const field = document.querySelector("textarea"), b = field?.getBoundingClientRect();
          const tabs = [...document.querySelectorAll("main a, main button")].filter((e) => {
            if (!e.checkVisibility({ opacityProperty: true, visibilityProperty: true })
              || getComputedStyle(e).pointerEvents === "none") return false;
            const r = e.getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2;
            if (!r.width || y < 0 || y > innerHeight || x < 0 || x > innerWidth) return false;
            const top = document.elementFromPoint(x, y);
            return top && !e.contains(top) && !top.contains(e) && !top.shadowRoot;
          }).map((e) => (e.getAttribute("aria-label") || e.innerText).trim().slice(0, 40));
          // A hidden overflow never widens the document: look for what the right edge cuts,
          // unless it can be scrolled into view.
          const scrolls = (e) => { for (let a = e.parentElement; a; a = a.parentElement)
            if (/auto|scroll/.test(getComputedStyle(a).overflowX) && a.scrollWidth > a.clientWidth) return true;
          return false; };
          const cut = [...document.querySelectorAll("main a, main button, main input, main textarea, main p, main li, main td, main th, main code")]
            .filter((e) => e.checkVisibility({ opacityProperty: true, visibilityProperty: true }))
            .filter((e) => { const r = e.getBoundingClientRect(); return r.width > 1 && r.right > innerWidth + 1 && !scrolls(e); })
            .map((e) => `${e.tagName.toLowerCase()} ${(e.getAttribute("aria-label") || e.innerText || "").trim().slice(0, 40)}`);
          return { overflow: document.documentElement.scrollWidth - innerWidth, covered: tabs, cut,
            rich: ["pre", "table", "ul"].every((x) => document.querySelector(`[role=log] ${x}`)),
            composer: b ? b.width > 100 && b.bottom <= innerHeight
              && document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2) === field : null };
        }));
        await shot(page, `${size}-${name}`);
      }
      await page.context().close();
    }
  },
  async keyboard() {
    const page = current = await open({ reducedMotion: "reduce" });
    await visit(page, "/");
    const ask = async (text) => {
      for (let i = 0; i < 60 && (await focused(page))?.name !== "Nouvelle session"; i++) await page.keyboard.press("Tab");
      await page.keyboard.press("Enter");
      let field = null;
      for (let i = 0; i < 40 && field?.tag !== "textarea"; i++) {
        await page.waitForTimeout(250);
        field = await focused(page);
      }
      await page.keyboard.type(text);
      await page.keyboard.press("Enter");
      return field?.tag;
    };
    const statuses = () => page.evaluate(() => [...document.querySelectorAll("[role=status]")]
      .map((e) => e.textContent.trim()).filter(Boolean));
    out("announced before", await statuses());
    out("new conversation", await ask("Expliquer le routage statique"));
    await until(page, "Réponse riche");
    await page.waitForTimeout(2500);
    out("focus after the answer", (await focused(page))?.tag);
    out("announced", await statuses());
    // The menu of commands may take the first Enter: count what a person has to press.
    const command = async (text, answered) => {
      await page.keyboard.type(text);
      let enters = 0, sent = false;
      while (!sent && enters < 3) {
        await page.waitForTimeout(700);
        if (enters === 0) await shot(page, "command-menu");
        await page.keyboard.press("Enter");
        enters += 1;
        await page.waitForTimeout(1500);
        sent = await page.locator("textarea").filter({ visible: true }).first().inputValue() === "";
      }
      if (answered) await until(page, answered);
      await page.waitForTimeout(1500);
      return { sent, enters };
    };
    out("command", await command("/etat", "Gateway OpenClaw"));
    out("command with a word", await command("/projet alpha-synth", "alpha-synth"));
    await page.keyboard.type(plan.slow);
    await page.keyboard.press("Enter");
    await until(page, /G05 flux .* 2 /);
    await page.keyboard.press("Escape");
    await page.waitForTimeout(3000);
    const text = await said(page);
    await page.waitForTimeout(2000);
    out("stopped", { still: text === await said(page), tail: text.slice(-160) });
    out("names", (await page.locator("aside").first().innerText()).replace(/\s+/g, " "));
    // A long conversation draws its last messages only: end with a rich one to walk through.
    await page.keyboard.type("Encore un exemple");
    await page.keyboard.press("Enter");
    await until(page, /Encore un exemple[^]*Réponse riche/);
    await page.waitForTimeout(1500);
    await page.reload({ waitUntil: "domcontentloaded" });
    await page.waitForTimeout(3500);
    // One full turn of the page, then the same areas once nothing has the focus.
    const steps = [];
    for (let i = 0; i < 80; i++) {
      await page.keyboard.press("Tab");
      await page.waitForTimeout(120);
      const at = await focused(page);
      if (!at) { if (steps.length) break; continue; }
      steps.push({ at, scroll: await scroll(page), image: await area(page, at.box) });
    }
    await page.evaluate(() => document.activeElement?.blur());
    await page.mouse.move(640, 300);
    await page.waitForTimeout(800);
    const tabs = [];
    for (const { at, scroll: to, image } of steps) {
      // Same scroll as when it had the focus: otherwise anything that moved would count.
      await scroll(page, to);
      await page.waitForTimeout(150);
      let quiet = await area(page, at.box), again = await area(page, at.box);
      for (let i = 0; i < 8 && quiet && again && !quiet.equals(again); i++) {
        await page.waitForTimeout(250);
        [quiet, again] = [again, await area(page, at.box)];
      }
      tabs.push({ tag: at.tag, name: at.name, size: at.box.slice(2).map(Math.round),
        steady: Boolean(quiet && again && quiet.equals(again)),
        visible: Boolean(image && quiet && !image.equals(quiet)) });
    }
    out("tabs", tabs);
    await shot(page, "keyboard");
  },
  async outage() {
    const page = await open();
    await visit(page, plan.chat);
    writeFileSync(plan.stopFile, "ready");
    for (let i = 0; i < 200 && !existsSync(plan.stopFile + ".done"); i++) await page.waitForTimeout(300);
    await page.waitForTimeout(6000);
    out("outage", (await page.locator("body").innerText()).replace(/\s+/g, " ").slice(0, 900));
    await shot(page, "outage");
  },
};
let current = null; // the page at work, to say what it showed if a step fails
try { await parts[plan.part](); } catch (error) {
  out("error", String(error).slice(0, 400));
  if (current) out("page", (await current.locator("body").innerText()).replace(/\s+/g, " ").slice(-700));
}
await browser.close();
