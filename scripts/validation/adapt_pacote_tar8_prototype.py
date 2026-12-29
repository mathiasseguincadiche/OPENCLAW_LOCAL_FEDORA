"""Apply a bounded pacote stream migration to a disposable tar 8 prototype."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path


def replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise ValueError(f"unexpected upstream source anchor: {old[:80]}")
    return source.replace(old, new, 1)


def migrate_dir(source: str) -> str:
    source = replace_once(
        source,
        "const tar = require('tar')",
        "const tar = require('tar')\nconst { once } = require('node:events')",
    )
    source = replace_once(
        source,
        "const { resolve, join } = require('node:path')\n"
        "const { mkdtemp, writeFile, rm } = require('node:fs/promises')\n"
        "const { tmpdir } = require('node:os')",
        "const { resolve } = require('node:path')\n"
        "const { lstat } = require('node:fs/promises')",
    )
    source = replace_once(
        source,
        "const { options, cleanup } = await this.#tarOptions()",
        "const { options, cleanup, manifestEntry } = await this.#tarOptions()",
    )
    source = replace_once(
        source,
        "const source = tar.c(options, files)",
        """const entries = manifestEntry
          ? files.map(file => file === 'package.json' ? manifestEntry : file)
          : files
        if (manifestEntry && entries.filter(entry => entry === manifestEntry).length !== 1) {
          throw new Error('tar8 prototype: expected exactly one top-level package.json')
        }
        const source = tar.create(options, entries)""",
    )
    source = replace_once(
        source,
        "// the strip temp file must outlive content consumption, "
        """so clean up once the stream is done
        source.once('end', cleanup)
        source.once('error', cleanup)
        return source.on('error', er => stream.emit('error', er)).pipe(stream)""",
        """// Bridge Web Streams explicitly into Minipass, respecting backpressure.
        try {
          for await (const chunk of source) {
            if (!stream.write(Buffer.from(chunk))) {
              await once(stream, 'drain')
            }
          }
          stream.end()
        } finally {
          await cleanup()
        }""",
    )
    # tar 8 accepts a WriteEntry with a memory body. Never mutate the source manifest.
    start = "    // serialize the package.json minus patchedDependencies"
    end = "\n  }\n\n  manifest ()"
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("unexpected pacote patchedDependencies implementation")
    head, tail = source.split(start)
    _, rest = tail.split(end)
    source = head + r"""    // Serialize only the top-level manifest into a memory entry.
    delete pkgJson.content.patchedDependencies
    const { content } = pkgJson
    const indent = content[Symbol.for('indent')]
    const newline = content[Symbol.for('newline')]
    const stripped = (JSON.stringify(content, null, indent) + '\n').replace(/\n/g, newline)
    const info = await lstat(resolve(this.resolved, 'package.json'))
    if (!info.isFile() || !options.filter('package.json', info)) {
      throw new Error('tar8 prototype: package.json must be a regular included file')
    }
    const manifestEntry = new tar.WriteEntry({
      path: 'package.json',
      mode: info.mode,
      mtime: info.mtime,
      nlink: 1,
    }, stripped)
    return { options, cleanup: () => {}, manifestEntry }""" + end + rest
    return source


def migrate_fetcher(source: str) -> str:
    start = "    const extractor = tar.x(this.#tarxOptions({ cwd: dest }))"
    end = "\n  }\n\n  // always ensure that entries"
    if source.count(start) != 1 or source.count(end) != 1:
        raise ValueError("unexpected upstream extraction implementation")
    head, tail = source.split(start)
    _, rest = tail.split(end)
    return head + """    return tar.extract({
      ...this.#tarxOptions({ cwd: dest }),
      input: tarball,
    }).then(() => ({
      resolved: this.resolved,
      integrity: this.integrity && String(this.integrity),
      from: this.from,
    }), er => {
      log.warn('tar', er.message)
      log.silly('tar', er)
      throw er
    })""" + end + rest


def migrate_npm_tar(source: str) -> str:
    """Await tar 8 archive listing before calculating npm pack metadata."""
    source = replace_once(
        source,
        "  const stream = tar.t({\n    onentry (entry) {",
        "  await tar.list({\n    input: tarball,\n    strict: true,\n    onEntry (entry) {",
    )
    return replace_once(source, "  stream.end(tarball)\n", "")


def migrate_node_gyp(source: str) -> str:
    """Preserve the checksum transform and use a promise-based pipeline destination."""
    return replace_once(
        source,
        """              tar.extract({
                strip: 1,
                cwd: tarExtractDir,
                filter: isValid,
                onwarn
              })""",
        """              async input => tar.extract({
                input,
                strip: 1,
                cwd: tarExtractDir,
                filter: isValid,
                onwarn
              })""",
    )


def migrate_diff_untar(source: str) -> str:
    source = replace_once(
        source,
        """const untar = ({ files, refs }, { filterFiles, item, prefix }) => {
  tar.list({
    filter: (path, entry) => {""",
        """const untar = async ({ files, refs }, { filterFiles, item, prefix }) => {
  await tar.list({
    input: item,
    strict: true,
    onEntry: async entry => {
      const path = entry.path""",
    )
    source = replace_once(
        source, "content = entry.concat()", "content = Buffer.from(await entry.bytes())"
    )
    source = replace_once(
        source,
        """    .on('error', /* istanbul ignore next */ e => {
      throw e
    })
    .end(item)""",
        "",
    )
    return replace_once(source, "    untar({", "    await untar({")


def migrate_diff_tarball(source: str) -> str:
    return replace_once(
        source,
        """    .then(files =>
      tar.c(tarCreateOptions(manifest), files).concat()
    )""",
        """    .then(async files => {
      const chunks = []
      for await (const chunk of tar.create(tarCreateOptions(manifest), files)) {
        chunks.push(Buffer.from(chunk))
      }
      return Buffer.concat(chunks)
    })""",
    )


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def prepare(root: Path) -> None:
    if not (root / "preparation.json").is_file():
        raise ValueError("prepared experimental root required")
    source = root / "candidate"
    target = root / "adapted"
    if target.exists() or target.is_symlink():
        raise ValueError("adapted tree already exists")
    for rel, name, version in (
        ("package.json", "npm", "12.2.3"),
        ("node_modules/tar/package.json", "tar", "8.1.12"),
        ("node_modules/pacote/package.json", "pacote", "22.0.1"),
        ("node_modules/node-gyp/package.json", "node-gyp", "13.0.0"),
        ("node_modules/libnpmdiff/package.json", "libnpmdiff", "9.0.5"),
    ):
        info = json.loads((source / rel).read_bytes())
        if (info["name"], info["version"]) != (name, version):
            raise ValueError("unexpected experimental input")
    changes = []
    patches = []
    for rel, migrate in (
        ("node_modules/pacote/lib/dir.js", migrate_dir),
        ("node_modules/pacote/lib/fetcher.js", migrate_fetcher),
        ("lib/utils/tar.js", migrate_npm_tar),
        ("node_modules/node-gyp/lib/install.js", migrate_node_gyp),
        ("node_modules/libnpmdiff/lib/untar.js", migrate_diff_untar),
        ("node_modules/libnpmdiff/lib/tarball.js", migrate_diff_tarball),
    ):
        old = (source / rel).read_bytes()
        new = migrate(old.decode()).encode()
        patches.append((rel, new))
        changes.append({"path": rel, "before_sha256": digest(old), "after_sha256": digest(new)})
    shutil.copytree(source, target)
    for rel, new in patches:
        (target / rel).write_bytes(new)
    report = {
        "schema": 1,
        "changes": changes,
        "unsupported": [
            "patchedDependencies full integration qualification",
            "full consumer API and security qualification",
        ],
        "production_lock_changed": False,
        "rebuilt": False,
        "deployment_approved": False,
    }
    (root / "pacote-adaptation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    prepare(parser.parse_args().root)
