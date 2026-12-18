# Monad Manual — Cycle 36 status

The local documentation reader has the **complete published Agda 2.9.0-rc3
chapter hierarchy** (76 canonical entries) plus five Monad extensions.
The theme and application chrome are shared with the other Monad readers.
The URL `reader.html?manual=mark%2Findex.html` is unchanged.
Generated Mark chapters are added in a separate `generated/` namespace, never replacing the Agda-aligned reader catalog.

**The upstream prose has NOT been bundled in the Cycle 36 complete archive.** The pinned
HTML archive could not be downloaded in the build workspace. The editable local
manual still has scaffold pages. Never treat an Agda-derived rule as a
verified Monad feature without checking it against the compiler.

On your own networked machine, from the project root:

```sh
python3 documentation/install_full_agda_manual.py
```

The importer can also use an extracted official Sphinx tree or HTML ZIP:

```sh
python3 documentation/install_full_agda_manual.py --archive ~/Downloads/agda-html.zip
```

`--replace` backs up existing local chapters before writing; don't use it
without reviewing your manual edits. The source examples are preserved while
visible Agda branding is changed for editorial review, and the original
copyright and permission notice remains under `manual/AGDA-LICENSE.txt`.

## UI and navigation

- Chapters: left library, all official Agda subjects and Monad extensions.
- Current sections: right contextual outline with direct deep links.
- Linked concepts: link icons lead to real local manual chapter URLs.
- Examples: original text preserved; syntax colors use global semantic tokens;
  copy, fold (10+ lines), and wide scrolling are available.
- Settings: shared Monad theme and typography, comfortable/wide measure.
- Reading desk: bookmarks, progress and recent chapters stay local in browser.
- Keyboard: j/k scroll, n/p sections, [/] pages, / search, b bookmark, f
  focus, r recent, t table of contents, ? help. Shortcuts are disabled while typing.

## Auditing

`verify_agda_parity.py` independently checks chapter counts, local files,
internal links, presence of the Agda license and real import metadata. Use
`--require-content` when the original manual has been acquired: the auditor
returns exit code 2 if the remaining scaffold still blocks content parity.
