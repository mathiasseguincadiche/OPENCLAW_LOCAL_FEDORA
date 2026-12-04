// Seed only integrity-pinned registry archives; no npm resolution or lifecycle scripts.
const fs = require('node:fs')
const https = require('node:https')
const { Transform } = require('node:stream')
const { pipeline } = require('node:stream/promises')
const [lockPath, cache, cacheModule] = process.argv.slice(2)
const cacache = require(cacheModule)
const { packages } = JSON.parse(fs.readFileSync(lockPath, 'utf8'))
const pinned = new Map()
for (const [key, entry] of Object.entries(packages)) {
  if (!key || key === 'node_modules/npm' || key.startsWith('node_modules/npm/') || entry.inBundle) continue
  const { resolved, integrity } = entry
  if (typeof resolved !== 'string' || typeof integrity !== 'string' ||
      !/^https:\/\/registry\.npmjs\.org\/(?:@[A-Za-z0-9._~-]+\/)?[A-Za-z0-9._~-]+\/-\/[A-Za-z0-9._~+-]+\.tgz$/.test(resolved) ||
      !/^sha512-[A-Za-z0-9+/]{86}==$/.test(integrity)) {
    throw new Error('Unapproved pinned registry entry: ' + key)
  }
  if (pinned.has(resolved) && pinned.get(resolved) !== integrity) {
    throw new Error('Conflicting registry integrity: ' + key)
  }
  pinned.set(resolved, integrity)
}
async function seed([url, integrity]) {
  const response = await new Promise((resolve, reject) => {
    const request = https.get(url, { signal: AbortSignal.timeout(180000) }, resolve)
    request.on('error', reject)
  })
  if (response.statusCode !== 200) {
    response.destroy()
    throw new Error('Registry HTTP ' + response.statusCode + ': ' + url)
  }
  let bytes = 0
  const limit = new Transform({
    transform(chunk, encoding, callback) {
      bytes += chunk.length
      if (bytes > 512 * 1024 * 1024) return callback(new Error('Registry archive exceeds limit'))
      callback(null, chunk)
    },
  })
  await pipeline(response, limit, cacache.put.stream(cache, 'pinned:' + url, {
    integrity, algorithms: ['sha512'],
  }))
  if (!(await cacache.get.hasContent(cache, integrity))) {
    throw new Error('Verified archive missing from cache: ' + url)
  }
}
async function main() {
  const queue = [...pinned]
  let index = 0
  await Promise.all(Array.from({ length: 8 }, async () => {
    while (index < queue.length) await seed(queue[index++])
  }))
  console.log('CLOSURE_PINNED_REGISTRY_CACHE=PASS archives=' + pinned.size)
}
main().catch(error => { console.error(error); process.exitCode = 1 })
