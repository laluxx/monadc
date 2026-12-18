# Monad manual — Agda 2.9.0-rc3 content migration

Cycle 32 adds the complete-version acquisition and import machinery, not just an
outline mapper. **The upstream Agda HTML was unavailable in the provided project
and could not be downloaded from the build environment**, so its full prose is
not embedded in this incremental TAR.GZ. Do not describe the 81 existing local
scaffold chapters as imported upstream content.

## One command, run from the repository root

```sh
python3 documentation/sync_agda_290rc3.py --replace
```

This fetches the **pinned Agda 2.9.0-rc3** HTML export into
`documentation/manual/_upstream/agda-2.9.0-rc3-html.zip`, then imports it into
the editable manual. The synchronization first tries the official Read the Docs
HTML ZIP; if unavailable, it crawls the exact release's same-origin Sphinx HTML
pages and linked illustrations. It does not fetch arbitrary external sites,
require npm, or depend on the developer running an interactive browser.

**If you already have the offline HTML ZIP or extracted directory:**

```sh
python3 documentation/sync_agda_290rc3.py --archive /path/to/agda-html.zip --replace
```

Preview changes without writing to the manual:

```sh
python3 documentation/sync_agda_290rc3.py --archive /path/to/agda-html.zip --dry-run
```

After a completed import, check the count and provenance via
`http://127.0.0.1:8000/__api/manual/catalog` and search with
`http://127.0.0.1:8000/__api/manual-search?q=cubical&manual=mark`.
Open the reader at
`http://127.0.0.1:8000/documentation/reader.html?manual=mark%2Findex.html`.
The catalog includes `imported_pages`, which is zero before import.

## Exact scope and integrity

- Preserve **every HTML page** within the pinned upstream export, not only the
  initially curated 81 top-level entries. Auxiliary pages are appended to the
  local catalog; cross-links are translated to the local manual route.
- Preserve image resources, headings, footnotes, formulas, tables, and
  syntax-highlighted code. Prose and chapter titles become Monad-branded,
  **but source examples are retained verbatim**: replacing identifiers in
  unverified code would make examples invalid.
- Preserve original Agda authorship and full permission notice in
  `manual/AGDA-LICENSE.txt`. The upstream team/license page is not rebranded
  internally; each imported chapter carries visible provenance.
- Back up existing local files to `manual/_before_agda_import/` before any
  replacement; `--replace` is explicit, and backups are never overwritten.
- Imported pages are **draft reference material**. A claim present in Agda's
  documentation is not evidence that the same feature is implemented in Monad.
  Review syntax, claims, compiler flags, code examples, and cross-references.

## Generated Mark manual precedence

When a real `mark/build/html/index.html` exists, the existing server intentionally
serves it as the authoritative manual. Imported Agda-derived material lives in
`documentation/manual/` and is used by the reader only when compiled Mark output
is not active. This precedence is unchanged from Cycles 29–31.

## The redesigned reader

The new reader adds local bookmarks, a private reading desk, a resumable reading
position for previously opened chapters, accessible section permalinks, rich
code blocks, tables, figures, admonitions, full-text search, and Nytrix icons.
Keyboard commands are documented in the reader's help panel. Source links remain
available; importing Agda material does **not** modify the Monad compiler.


Cycle 36: the short generated Mark catalog no longer masks this manual. To import and verify the full pinned upstream HTML in one command run `python3 documentation/install_full_agda_manual.py` from the repository root. The resulting pages are marked as draft Agda-derived content, not compiler-verified Monad behavior.
