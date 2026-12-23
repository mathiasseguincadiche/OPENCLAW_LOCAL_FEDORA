// G05-T2b (CA-573-02), validation only: preloaded into the candidate Gateway with
// NODE_OPTIONS=--require, it records every non-loopback name resolution and socket
// connection target (host, port, coarse caller), never a payload, into the file
// named by G05_NET_WITNESS. Not shipped: the production unit never loads it.
"use strict";
const dns = require("node:dns");
const net = require("node:net");
const fs = require("node:fs");
const out = process.env.G05_NET_WITNESS;
const local = (host) => !host || host === "localhost" || /^127\./.test(host) || host === "::1";
function caller() {
  // Module names of the candidate's frames (hash suffix dropped), innermost first.
  const names = [];
  for (const line of (new Error().stack || "").split("\n").slice(3)) {
    const match = line.match(/dist\/([A-Za-z0-9_.-]+?)(?:-[A-Za-z0-9_-]{8})?\.m?js/);
    if (match && !names.includes(match[1])) names.push(match[1]);
  }
  return names.slice(0, 8).join(" < ") || "?";
}
function record(kind, host, port) {
  if (!out || local(String(host))) return;
  try {
    fs.appendFileSync(out, JSON.stringify({ kind, host: String(host), port: port ?? null,
      caller: caller(), at: Date.now() }) + "\n", { mode: 0o600 });
  } catch { /* witness only */ }
}
const lookup = dns.lookup;
dns.lookup = function (host, ...rest) { record("dns", host); return lookup.call(this, host, ...rest); };
const plookup = dns.promises.lookup;
dns.promises.lookup = function (host, ...rest) { record("dns", host); return plookup.call(this, host, ...rest); };
const connect = net.Socket.prototype.connect;
net.Socket.prototype.connect = function (...args) {
  const first = args[0];
  const options = Array.isArray(first) ? first[0] : first;
  if (options && typeof options === "object" && !options.path) record("connect", options.host, options.port);
  else if (typeof first === "number") record("connect", typeof args[1] === "string" ? args[1] : "localhost", first);
  return connect.apply(this, args);
};
