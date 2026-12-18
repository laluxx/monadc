# Agda 2.9.0-rc3 → Monad reference: exact installation status

This checkout contains the complete **local chapter map**, not the Agda
2.9.0-rc3 source prose. The canonical map has 76 Agda-reference entries and
five Monad-specific extensions. The 76 upstream prose pages are imported only
when the upstream pinned HTML collection has been obtained successfully.

## Port the original documentation into this local website

From your repository root, with a network connection:

```sh
python3 documentation/install_full_agda_manual.py
```

Or, if you already downloaded Agda's pinned HTML ZIP or extracted Sphinx HTML
folder:

```sh
python3 documentation/install_full_agda_manual.py --archive /path/to/agda-html.zip
```

The importer obtains the pinned **v2.9.0-rc3** manual, preserving examples,
mathematics, reference links and image assets, translating visible page names
to Monad while leaving code examples unchanged for subsequent language review.
It backs up replaced pages under `documentation/manual/_before_agda_import/`.

A strict preflight rejects incomplete releases **before writing any pages**.
Following import, a second independent verifier checks that all 76 canonical
chapters are credited Agda-derived HTML rather than placeholder scaffolds and
that internal links resolve:

```sh
python3 documentation/verify_agda_parity.py --require-content
```

No claims about Monad support are automatically verified by the importer.
Retain the original Agda license and copyright notice in `AGDA-LICENSE.txt`.

## What the reader shows

- `/documentation/reader.html?manual=mark%2Findex.html` — main editable reference.
- `/documentation/reader.html?manual=mark%2Fgenerated%2Findex.html` — generated Mark manual, when built.
- `GET /__api/manual/catalog` — JSON includes separate `reference_pages`,
  `generated_pages` and `content_parity` fields.
- The search dialog searches both collections. The chapter tree is grouped,
  uses theme-aware Nytrix icons, and retains all existing reader features.

**Do not mistake an 81-entry chapter map for 81 pages of imported prose.**
Before a successful installation of the pinned HTML archive,
`content_parity` will accurately remain `false`.

## Cycle 37 — Transparent chapter provenance and reference atlas

The reader's **Reference Atlas** (`a` or the layers icon in the chapter toolbar)
provides one searchable, icon-coded view of the entire local catalog. It separates
Agda-aligned chapters, compiler-generated Mark pages, Monad extensions and saved
chapters. Only locally resolvable chapter paths are offered as navigation targets.

The catalog now includes `pages[].origin` and `draft_pages`. Each chapter is
classified individually as `local-draft`, `agda-draft`, `monad-native` or
`generated`. A provenance-labelled Agda import is verified against the actual
chapter HTML; a stale manifest cannot silently promote a scaffold to imported
prose. In the reading header, source status reflects the **selected chapter**,
not the global imported-chapter count.

The original Agda 2.9.0-rc3 HTML content is **not bundled by Cycle 37**.
Install the upstream archive on a network-connected machine with:

```sh
python3 documentation/install_full_agda_manual.py
python3 documentation/verify_agda_parity.py --require-content
```

This is separate from the React reader build. Replacing Agda explanations
with verified Monad-specific details remains an editorial task.
