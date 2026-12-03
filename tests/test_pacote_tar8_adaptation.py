from __future__ import annotations

import runpy
from pathlib import Path

import pytest

probe = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/validation/adapt_pacote_tar8_prototype.py")
)


def test_dir_migration_preserves_stream_error_forwarding_and_strips_patch_metadata() -> None:
    source = """const { resolve, join } = require('node:path')
const { mkdtemp, writeFile, rm } = require('node:fs/promises')
const { tmpdir } = require('node:os')
const tar = require('tar')
const { options, cleanup } = await this.#tarOptions()
const source = tar.c(options, files)
// the strip temp file must outlive content consumption, so clean up once the stream is done
        source.once('end', cleanup)
        source.once('error', cleanup)
        return source.on('error', er => stream.emit('error', er)).pipe(stream)
  async #tarOptions () {
    // serialize the package.json minus patchedDependencies
    old_hook()
  }

  manifest () {}
"""
    result = probe["migrate_dir"](source)
    assert "tar.create(options, entries)" in result
    assert "for await (const chunk of source)" in result
    assert "await once(stream, 'drain')" in result
    assert "stream.end()" in result
    assert "await cleanup()" in result
    assert "source.once('error', cleanup)" not in result
    assert "delete pkgJson.content.patchedDependencies" in result
    assert "new tar.WriteEntry" in result
    assert "file === 'package.json' ? manifestEntry : file" in result
    assert "expected exactly one top-level package.json" in result
    assert "lstat(resolve(this.resolved, 'package.json'))" in result
    assert "mkdtemp" not in result
    assert "old_hook()" not in result


def test_extract_migration_keeps_original_options_and_rejects_errors() -> None:
    source = """  #extract (dest, tarball) {
    const extractor = tar.x(this.#tarxOptions({ cwd: dest }))
    old_extraction()
  }

  // always ensure that entries
  #entryMode () {}
"""
    result = probe["migrate_fetcher"](source)
    assert "...this.#tarxOptions({ cwd: dest })" in result
    assert "input: tarball" in result
    assert "throw er" in result
    assert "old_extraction()" not in result
    assert "#entryMode () {}" in result


@pytest.mark.parametrize("function", ["migrate_dir", "migrate_fetcher", "migrate_npm_tar"])
def test_unexpected_source_is_refused(function: str) -> None:
    with pytest.raises(ValueError, match="unexpected"):
        probe[function]("unknown upstream implementation")


def test_duplicate_anchor_is_refused() -> None:
    with pytest.raises(ValueError, match="unexpected"):
        probe["replace_once"]("old old", "old", "new")


def test_npm_tar_listing_migration_awaits_entries_before_integrity_calculation() -> None:
    source = """  const stream = tar.t({
    onentry (entry) {
      files.push(entry.path)
    },
  })
  stream.end(tarball)

  const integrity = ssri.fromData(tarball)
"""
    result = probe["migrate_npm_tar"](source)
    assert "await tar.list({" in result
    assert "input: tarball" in result
    assert "strict: true" in result
    assert "onEntry (entry)" in result
    assert "files.push(entry.path)" in result
    assert "stream.end(tarball)" not in result
    assert result.index("await tar.list") < result.index("ssri.fromData")


def test_node_gyp_migration_preserves_checksum_pipeline_options() -> None:
    source = """              tar.extract({
                strip: 1,
                cwd: tarExtractDir,
                filter: isValid,
                onwarn
              })"""
    result = probe["migrate_node_gyp"](source)
    assert "async input => tar.extract({" in result
    assert "input," in result
    assert "filter: isValid" in result
    assert "onwarn" in result


def test_diff_reader_awaits_entry_bytes_and_each_archive() -> None:
    source = """const untar = ({ files, refs }, { filterFiles, item, prefix }) => {
  tar.list({
    filter: (path, entry) => {
        content = entry.concat()
    },
  })
    .on('error', /* istanbul ignore next */ e => {
      throw e
    })
    .end(item)
}
    untar({
"""
    result = probe["migrate_diff_untar"](source)
    assert "await tar.list" in result
    assert "Buffer.from(await entry.bytes())" in result
    assert "await untar({" in result
    assert "strict: true" in result
    assert ".end(item)" not in result


def test_diff_tarball_collects_web_stream_bytes() -> None:
    source = """    .then(files =>
      tar.c(tarCreateOptions(manifest), files).concat()
    )"""
    result = probe["migrate_diff_tarball"](source)
    assert "for await (const chunk" in result
    assert "Buffer.concat(chunks)" in result


@pytest.mark.parametrize("function", [
    "migrate_node_gyp", "migrate_diff_untar", "migrate_diff_tarball",
])
def test_consumer_migration_rejects_unknown_source(function: str) -> None:
    with pytest.raises(ValueError, match="unexpected"):
        probe[function]("unknown")
