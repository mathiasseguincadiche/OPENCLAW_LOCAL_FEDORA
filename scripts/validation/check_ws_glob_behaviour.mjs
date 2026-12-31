// The two packages replaced in the candidate, ws (OpenClaw) and glob (npm), run for real.
// Synthetic data, loopback only. Every case states its expected result: two versions that
// fail alike are both refused. The published advisories are replayed the same way, so the
// former candidate fails exactly on them.
// Usage: node check_ws_glob_behaviour.mjs STAGED_NODE_MODULES REPORT.json
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import v8 from "node:v8";
import vm from "node:vm";
import zlib from "node:zlib";

v8.setFlagsFromString("--expose_gc");
const gc = vm.runInNewContext("gc");
const HERE = fileURLToPath(import.meta.url);
const [modules, output] = process.argv.slice(2).map(item => path.resolve(item));
const openclaw = path.join(modules, "openclaw");
const WebSocket = createRequire(path.join(openclaw, "package.json"))("ws");
const { WebSocketServer, Receiver, Sender } = WebSocket;
const KEY = "dGhlIHNhbXBsZSBub25jZQ==";
const TOKEN = "synthetic-token";
const MIB = 1024 * 1024;
const flush = { finishFlush: zlib.constants.Z_SYNC_FLUSH };
const once = (target, name) => new Promise((done, fail) => {
  target.once(name, (...args) => done(args));
  if (name !== "error") target.once("error", fail);
});
const sleep = ms => new Promise(done => setTimeout(done, ms));

// The codec the Gateway puts on each connection reads private fields of ws: the shipped
// module itself is used here, not a copy. Export names are minified, function names are not.
async function gatewayCodec() {
  const dist = path.join(openclaw, "dist");
  const files = fs.readdirSync(dist).filter(name => /^ws-compression-.*\.mjs$/.test(name));
  assert.equal(files.length, 1, "Gateway compression module");
  const found = Object.values(await import(pathToFileURL(path.join(dist, files[0]))));
  const named = name => found.find(item => item?.name === name);
  return { install: named("installGatewayDeflateCodec"), raise: named("raiseGatewayReceiverPayloadLimit"),
    options: found.find(item => item?.serverNoContextTakeover === true) };
}

async function gateway(codec, port = 0) {
  const wss = new WebSocketServer({ noServer: true, maxPayload: 64 * 1024,
    allowSynchronousEvents: false, perMessageDeflate: codec.options });
  const server = http.createServer();
  const seen = { accepted: 0, refused: 0, closes: [], installed: [], raised: [] };
  server.on("upgrade", (request, socket, head) => {
    if (request.headers.authorization !== `Bearer ${TOKEN}`) {
      seen.refused += 1;
      socket.end("HTTP/1.1 401 Unauthorized\r\nConnection: close\r\nContent-Length: 0\r\n\r\n");
      return;
    }
    wss.handleUpgrade(request, socket, head, ws => {
      seen.accepted += 1;
      const installed = codec.install(ws);
      seen.installed.push(installed ? installed.compress(Buffer.alloc(4096, 97)) !== undefined : false);
      ws.on("error", () => {});
      ws.on("close", code => seen.closes.push(code));
      let stop = false;
      ws.on("message", async (data, binary) => {
        if (binary) return ws.send(data);
        const order = JSON.parse(data);
        if (order.raise) { seen.raised.push(codec.raise(ws, order.raise)); return ws.send("raised"); }
        if (order.echo !== undefined) return ws.send(JSON.stringify({ echo: order.echo }));
        if (order.abort) { stop = true; return undefined; }
        if (order.drop) return ws.terminate();
        stop = false;
        for (let seq = order.from ?? 0; seq < order.stream && !stop; seq += 1) {
          ws.send(JSON.stringify({ seq, text: `é${seq} `.repeat(400) }));
          if (seq % 5 === 0) await sleep(1);
        }
        return ws.send(JSON.stringify({ end: stop ? "aborted" : "complete" }));
      });
    });
  });
  server.listen(port, "127.0.0.1");
  await once(server, "listening");
  return { server, wss, seen, port: server.address().port, stop: async () => {
    for (const client of wss.clients) client.terminate();
    server.closeAllConnections();
    await new Promise(done => server.close(done));
  } };
}

async function connect(port, token = TOKEN, options = {}) {
  const ws = new WebSocket(`ws://127.0.0.1:${port}`, { headers: token ? { Authorization: `Bearer ${token}` } : {}, ...options });
  const inbox = [];
  const waiting = [];
  ws.on("message", (data, binary) => {
    const item = binary ? data : String(data);
    if (waiting.length) waiting.shift()(item); else inbox.push(item);
  });
  ws.next = () => inbox.length ? Promise.resolve(inbox.shift()) : new Promise(done => waiting.push(done));
  await once(ws, "open");
  ws.on("error", () => {});
  return ws;
}

async function read(ws, untilSeq = Infinity) {
  const seqs = [];
  for (;;) {
    const item = JSON.parse(await ws.next());
    if (item.end) return { seqs, end: item.end };
    assert.equal(item.text, `é${item.seq} `.repeat(400));
    seqs.push(item.seq);
    if (item.seq === untilSeq) return { seqs, end: null };
  }
}
const range = (from, to) => Array.from({ length: to - from }, (_, i) => from + i);

async function refusal(port, token) {
  try { await connect(port, token); return "connected"; } catch (error) { return error.message; }
}

function frame(data, options = {}) {
  return Buffer.concat(Sender.frame(data, { fin: true, rsv1: false, opcode: 1, mask: true, readOnly: true, ...options }));
}

async function raw(port, headers = {}) {
  const request = http.request({ host: "127.0.0.1", port, headers: { Connection: "Upgrade", Upgrade: "websocket",
    "Sec-WebSocket-Key": KEY, "Sec-WebSocket-Version": 13, Authorization: `Bearer ${TOKEN}`, ...headers } });
  request.end();
  const [, socket] = await once(request, "upgrade");
  socket.on("error", () => {});
  socket.resume();
  return socket;
}

const ws = {
  "connexion, texte Unicode, binaire et fermeture": [{ echo: "été 日本 🦀", binary: true, code: 1000, codec: [true] },
    async codec => {
      const g = await gateway(codec);
      const c = await connect(g.port);
      c.send(JSON.stringify({ echo: "été 日本 🦀" }));
      const { echo } = JSON.parse(await c.next());
      const bytes = Buffer.from(range(0, 5000).map(i => i % 251));
      c.send(bytes);
      const binary = bytes.equals(await c.next());
      c.close(1000);
      const [code] = await once(c, "close");
      await g.stop();
      return { echo, binary, code, codec: g.seen.installed };
    }],
  "authentification : absente, fausse, valable": [{ none: "Unexpected server response: 401",
    wrong: "Unexpected server response: 401", good: "connected", accepted: 1, refused: 2 },
    async codec => {
      const g = await gateway(codec);
      const got = { none: await refusal(g.port, ""), wrong: await refusal(g.port, "x"), good: await refusal(g.port, TOKEN) };
      await g.stop();
      return { ...got, accepted: g.seen.accepted, refused: g.seen.refused };
    }],
  "réponse en flux, compressée et non compressée": [{ compressed: { seqs: range(0, 200), end: "complete" },
    plain: { seqs: range(0, 200), end: "complete" } },
    async codec => {
      const g = await gateway(codec);
      const got = {};
      for (const [name, perMessageDeflate] of [["compressed", true], ["plain", false]]) {
        const c = await connect(g.port, TOKEN, { perMessageDeflate });
        assert.equal(c.extensions, perMessageDeflate ? "permessage-deflate" : "");
        c.send(JSON.stringify({ stream: 200 }));
        got[name] = await read(c);
      }
      await g.stop();
      return got;
    }],
  "interruption demandée, puis connexion réutilisée": [{ end: "aborted", partial: true, after: "ok" },
    async codec => {
      const g = await gateway(codec);
      const c = await connect(g.port);
      c.send(JSON.stringify({ stream: 5000 }));
      await read(c, 20);
      c.send(JSON.stringify({ abort: true }));
      const rest = await read(c);
      c.send(JSON.stringify({ echo: "ok" }));
      const after = JSON.parse(await c.next()).echo;
      await g.stop();
      return { end: rest.end, partial: rest.seqs.length < 4900, after };
    }],
  "coupure brutale, puis reprise sans perte ni doublon": [{ client: 1006, server: [1006, 1006], seqs: range(0, 60), end: "complete", left: 0 },
    async codec => {
      const g = await gateway(codec);
      const a = await connect(g.port);
      a.send(JSON.stringify({ stream: 5000 }));
      const first = await read(a, 29);
      a.terminate();
      await once(a, "close");
      const b = await connect(g.port);
      b.send(JSON.stringify({ stream: 60, from: 30 }));
      const second = await read(b);
      b.send(JSON.stringify({ drop: true }));
      const [client] = await once(b, "close");
      await sleep(50);
      const left = g.wss.clients.size;
      await g.stop();
      return { client, server: g.seen.closes, seqs: [...first.seqs, ...second.seqs], end: second.end, left };
    }],
  "arrêt puis redémarrage du serveur sur le même port": [{ closed: 1006, during: "ECONNREFUSED", after: "ok" },
    async codec => {
      const g = await gateway(codec);
      const a = await connect(g.port);
      const closed = once(a, "close");
      await g.stop();
      const [code] = await closed;
      const error = await connect(g.port).then(() => null, item => item.code);
      const again = await gateway(codec, g.port);
      const b = await connect(g.port);
      b.send(JSON.stringify({ echo: "ok" }));
      const after = JSON.parse(await b.next()).echo;
      await again.stop();
      return { closed: code, during: error, after };
    }],
  "limite de taille, puis limite relevée par le Gateway": [{ plain: 1009, compressed: 1009, raised: [true], size: 300000 },
    async codec => {
      const g = await gateway(codec);
      const got = {};
      for (const [name, perMessageDeflate] of [["plain", false], ["compressed", true]]) {
        const c = await connect(g.port, TOKEN, { perMessageDeflate });
        c.send(JSON.stringify({ echo: "a".repeat(300000) }));
        [got[name]] = await once(c, "close");
      }
      const c = await connect(g.port);
      c.send(JSON.stringify({ raise: MIB }));
      await c.next();
      c.send(JSON.stringify({ echo: "a".repeat(300000) }));
      const size = JSON.parse(await c.next()).echo.length;
      await g.stop();
      return { ...got, raised: g.seen.raised, size };
    }],
  "messages en plusieurs trames et octet par octet": [{ text: "partie-un-deux", bytes: "abc", bad: 1007 },
    async () => {
      const got = {};
      const receive = chunks => new Promise((done, fail) => {
        const r = new Receiver({ isServer: true, maxPayload: MIB });
        r.on("message", data => done(String(data)));
        r.on("error", error => fail(error));
        for (const chunk of chunks) r.write(chunk);
      });
      got.text = await receive([frame(Buffer.from("partie-"), { fin: false }), frame(Buffer.from("un-"), { fin: false, opcode: 0 }),
        frame(Buffer.from("deux"), { opcode: 0 })]);
      got.bytes = await receive([...frame(Buffer.from("abc"))].map(byte => Buffer.from([byte])));
      got.bad = await receive([frame(Buffer.from([0xf8]))]).catch(error =>
        error[Object.getOwnPropertySymbols(error).find(s => s.description === "status-code")]);
      return got;
    }],
};

const wsAdvisories = {
  "GHSA-rx28-c24h-x234 mémoire retenue par fragment": [{ bounded: true }, async () => {
    const pong = Buffer.concat([Buffer.from("8afd00000000", "hex"), Buffer.alloc(125)]);
    const pongs = Array(480).fill(pong);
    const r = new Receiver({ isServer: true, maxPayload: MIB });
    r.on("error", () => {});
    gc();
    const before = process.memoryUsage().arrayBuffers;
    for (let i = 0; i < 1024; i += 1) {
      const chunk = Buffer.allocUnsafeSlow(7 + pongs.length * pong.length);
      Buffer.concat([Buffer.from(i ? "00810000000061" : "02810000000061", "hex"), ...pongs]).copy(chunk);
      r.write(chunk);
    }
    await sleep(20);
    gc();
    const mib = (process.memoryUsage().arrayBuffers - before) / MIB;
    r.destroy();
    return [{ bounded: mib < 8 }, { retained_mib: Math.round(mib) }];
  }],
  "GHSA-w7p6-25gg-jppr arrêt du processus": [{ crashed: 0 }, async () => {
    // One process for each delay: the fault needs the second frame during decompression.
    let crashed = 0;
    let error = null;
    for (const delay of [2, 5, 10, 15, 25]) {
      const run = spawnSync(process.execPath, [HERE, modules, "--crash", String(delay)], { encoding: "utf8", timeout: 20000 });
      if (run.status !== 0 || run.stdout.trim() !== "alive") {
        crashed += 1;
        error ??= run.stderr.split("\n").find(line => /Error/.test(line)) ?? `status ${run.status}`;
      }
    }
    return [{ crashed }, { error }];
  }],
  "GHSA-25qv-j4h4-x525 boucle bloquée par de petits morceaux": [{ quick: true, length: 204800 }, async () => {
    const n = 204800;
    const header = Buffer.alloc(14);
    header[0] = 0x82; header[1] = 0xff; header.writeUInt32BE(n, 6);
    const r = new Receiver({ isServer: true, maxPayload: MIB, maxBufferedChunks: 256 * 1024 });
    const received = new Promise((done, fail) => { r.on("message", data => done(data.length)); r.on("error", fail); });
    r.write(header);
    const byte = Buffer.from("a");
    for (let i = 0; i < n - 1; i += 1) r.write(byte);
    await sleep(0);
    const start = performance.now();
    r.write(byte);
    const length = await received;
    const ms = performance.now() - start;
    return [{ quick: ms < 1000, length }, { ms: Math.round(ms) }];
  }],
  "GHSA-8862-65x6-997w décompression poursuivie après la limite": [{ error: "WS_ERR_UNSUPPORTED_MESSAGE_LENGTH", quick: true }, async () => {
    const limit = 4 * MIB;
    const tail = zlib.deflateRawSync(Buffer.alloc(400 * MIB, "c"), flush);
    const inner = Buffer.concat([Buffer.alloc(16384, 0xff), zlib.deflateRawSync(Buffer.alloc(1024, "b"), flush)]);
    const stored = Buffer.alloc(5);
    stored.writeUInt16LE(inner.length, 1);
    stored.writeUInt16LE(inner.length ^ 0xffff, 3);
    const payload = Buffer.concat([zlib.deflateRawSync(Buffer.alloc(limit, "a"), flush), stored, inner, ...Array(8).fill(tail)]);
    assert.ok(payload.length < limit);
    const wss = new WebSocketServer({ port: 0, host: "127.0.0.1", maxPayload: limit, perMessageDeflate: true });
    await once(wss, "listening");
    const refused = new Promise(done => wss.on("connection", c => c.on("error", done)));
    const socket = await raw(wss.address().port, { "Sec-WebSocket-Extensions": "permessage-deflate" });
    const start = process.cpuUsage();
    socket.write(frame(payload, { rsv1: true, opcode: 2 }));
    const { code } = await refused;
    await sleep(100);
    const cpu = process.cpuUsage(start);
    wss.close();
    const ms = Math.round((cpu.user + cpu.system) / 1000);
    return [{ error: code, quick: ms < 1000 }, { cpu_ms: ms }];
  }],
};

async function crash(delay) {
  const wss = new WebSocketServer({ port: 0, host: "127.0.0.1", perMessageDeflate: true });
  await once(wss, "listening");
  wss.on("connection", c => c.on("error", () => {}));
  const socket = await raw(wss.address().port, { "Sec-WebSocket-Extensions": "permessage-deflate" });
  const payload = zlib.deflateRawSync(Buffer.alloc(15 * MIB, "a"), flush).subarray(0, -4);
  socket.write(frame(payload, { rsv1: true }));
  await sleep(delay);
  socket.write(frame(Buffer.from([0xf8])));
  await sleep(delay);
  socket.write("a");
  await sleep(700);
  // Alive also means that a new connection is still served.
  await once(new WebSocket(`ws://127.0.0.1:${wss.address().port}`), "open");
  console.log("alive");
  process.exit(0);
}

const FILES = [".hidden/in.txt", ".env", "a.js", "a[b]/child.txt", "ab/child.txt", "back\\slash/keep.txt",
  "back\\slash/private/token.txt", "back\\slash/skip.log", "lib/index.js", "lib/private-key.js", "lib/deep/x.ts",
  "e\u0301te\u0301/nfd.txt", "\u00e9t\u00e9/nfc.txt", "日本/🦀 x.txt", "x{y,z}/child.txt", "xy/child.txt", "(p) [q].js", "secret/canary.txt"];

// name: [pattern, options, expected]; `root` in the options is relative to the tree.
const GLOB = {
  "étoile sans fichiers cachés": ["*.js", {}, ["(p) [q].js", "a.js"]],
  "fichiers cachés demandés": ["{.*,.*/**}", { dot: true, nodir: true }, [".env", ".hidden/in.txt"]],
  "fichiers cachés jamais donnés par défaut": ["**/in.txt", {}, []],
  "double étoile et exclusion": ["lib/**", { nodir: true, ignore: ["**/private*", "**/*.ts"] }, ["lib/index.js"]],
  "accolades": ["{a,lib/index}.js", {}, ["a.js", "lib/index.js"]],
  "classe et négation": ["[!(]*.js", {}, ["a.js"]],
  "crochets échappés": ["\\(p\\) \\[q\\].js", {}, ["(p) [q].js"]],
  "accents composés": ["\u00e9t\u00e9/*", {}, ["\u00e9t\u00e9/nfc.txt"]],
  "accents décomposés": ["e\u0301te\u0301/*", {}, ["e\u0301te\u0301/nfd.txt"]],
  "japonais, émoji et espace": ["日本/*.txt", {}, ["日本/🦀 x.txt"]],
  "barre inverse dans un nom": ["back\\\\slash/*.txt", {}, ["back\\slash/keep.txt"]],
  "aucun résultat": ["absent/**", {}, []],
  "exclusion sous une racine sans barre inverse": ["**/*", { cwd: "lib", root: "lib", ignore: ["/private*", "/deep/**"] }, ["index.js"]],
};
const isSecret = { childrenIgnored: item => item.isNamed("secret") };
const GLOB_ADVISORIES = {
  "GHSA-c2rc-mfgr-7g6v exclusion perdue sous une barre inverse": ["**/*",
    { cwd: "back\\slash", root: "back\\slash", ignore: ["/skip.log", "/private/**"] }, ["keep.txt"]],
  "GHSA-ph72-6qx5-m2gq noms magiques et enfants": ["{a,x}*{,/**}", { includeChildMatches: false },
    ["a.js", "a[b]", "ab", "x{y,z}", "xy"]],
  "GHSA-w4g8-mp59-hhc3 exclusion d'un dossier nommé": ["secret/*", { ignore: isSecret }, []],
};

async function globCases(cases, glob, tree) {
  const rows = [];
  for (const [name, [pattern, given, expected]] of Object.entries(cases)) {
    const options = { ...given, cwd: path.join(tree, given.cwd ?? "") };
    if (given.root) options.root = path.join(tree, given.root);
    const got = { sync: glob.globSync(pattern, options).sort(), async: (await glob.glob(pattern, options)).sort() };
    const wanted = [...expected].sort();
    rows.push({ name, passed: [got.sync, got.async].every(item => JSON.stringify(item) === JSON.stringify(wanted)), expected: wanted, ...got });
  }
  return rows;
}

async function wsCases(cases, codec) {
  const rows = [];
  for (const [name, [expected, run]] of Object.entries(cases)) {
    let got;
    let measured;
    try {
      got = await Promise.race([run(codec), sleep(60000).then(() => { throw new Error("60 s dépassées"); })]);
      if (Array.isArray(got)) [got, measured] = got;
    } catch (error) { got = { error: String(error.message) }; }
    let passed = true;
    try { assert.deepStrictEqual(got, expected); } catch { passed = false; }
    rows.push({ name, passed, ...(passed ? {} : { expected, got }), ...(measured ? { measured } : {}) });
  }
  return rows;
}

async function main() {
  const npm = createRequire(path.join(modules, "npm/package.json"));
  const version = file => JSON.parse(fs.readFileSync(path.join(modules, file, "package.json"), "utf8")).version;
  const tree = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "ws-glob-")));
  try {
    for (const file of FILES) {
      fs.mkdirSync(path.dirname(path.join(tree, file)), { recursive: true });
      fs.writeFileSync(path.join(tree, file), "synthetic\n");
    }
    const codec = await gatewayCodec();
    const cases = {
      ws: await wsCases(ws, codec),
      ws_advisories: await wsCases(wsAdvisories, codec),
      glob: await globCases(GLOB, npm("glob"), tree),
      glob_advisories: await globCases(GLOB_ADVISORIES, npm("glob"), tree),
    };
    const failed = Object.values(cases).flat().filter(item => !item.passed);
    const tested = Object.values(cases).flat().length;
    fs.writeFileSync(output, JSON.stringify({ schema: 1, assessment: failed.length ? "REFUSED" : "EXPECTED_RESULTS",
      node: process.version, versions: { ws: version("ws"), glob: version("npm/node_modules/glob") }, tested, cases }, null, 2) + "\n");
    for (const item of failed) console.log(`  ${item.name}: ${JSON.stringify(item.got ?? item.sync).slice(0, 300)} ${JSON.stringify(item.measured ?? {})}`);
    console.log(`WS_GLOB_BEHAVIOUR=${failed.length ? "FAIL" : "PASS"} ws=${version("ws")} ` +
      `glob=${version("npm/node_modules/glob")} tested=${tested} failed=${failed.length}`);
    process.exit(failed.length ? 1 : 0);
  } finally {
    fs.rmSync(tree, { recursive: true, force: true });
  }
}

if (process.argv[3] === "--crash") await crash(Number(process.argv[4]));
else await main();
