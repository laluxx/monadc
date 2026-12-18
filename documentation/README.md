# Local Monad documentation

Run the local site from the repository root:

```sh
python3 documentation/serve.py --port 8000
```

Open <http://127.0.0.1:8000/>. The loopback-only server serves the guide,
source catalog, GNU Info node reader, local blog APIs, and live-reload endpoint. It reloads open pages
when files under `documentation/` or Monad `.mon` sources under `core/` change.

The shared site header, command palette, global keyboard controls, and landing
dashboard controls are rendered by the React shell. For live React development,
leave the Python server running at port 8000, then start Vite:

```sh
cd documentation
npm ci
npm run dev
```

Open <http://127.0.0.1:5173/documentation/index.html>. Vite proxies the local
API and live-reload endpoints to the Python server.

Build the production bundle after changing `src/`:

```sh
cd documentation
npm ci
npm run build
```

The build writes `assets/react-shell.js`, which `serve.py` serves with the
site. Page-specific readers and tools still use their existing implementations.

## Scriptable HTTP API

The local server exposes its versioned endpoint catalog at `GET /__api`.
Requests stay on loopback; JSON errors use normal HTTP status codes. Use
`--data-urlencode` for type expressions, Unicode, and source paths:

```sh
BASE=http://127.0.0.1:8000
API=$BASE/__api
curl -fsS "$API" | jq

match=$(curl -fsSG "$API/type-search" \
  --data-urlencode 'q=(a -> b) -> List a -> List b' |
  jq -c '[.results[] | select(.name == "map")][0]')
path=$(jq -r '.path' <<<"$match")
line=$(jq -r '.line' <<<"$match")
curl -fsSG "$API/source" --data-urlencode "path=$path" |
  jq --argjson line "$line" -r '.content | split("\n")[$line - 1]'

curl -fsSG "$API/unicode-search" --data-urlencode 'q=U+03BB' | jq

archive=documentation.tar.gz
catalog=$(curl -fsSG "$API/archive" --data-urlencode "path=$archive")
index=$(jq -r '.entries[] |
  select(.name == "documentation/README.md") | .index' <<<"$catalog")
curl -fsSG "$API/archive-member" \
  --data-urlencode "path=$archive" --data-urlencode "index=$index" | jq
curl -fsSG "$API/archive-member" \
  --data-urlencode "path=$archive" --data-urlencode "index=$index" \
  --data-urlencode 'download=1'

curl -fsS "$API/diff" \
  -H "Origin: $BASE" \
  -H 'Content-Type: application/json' \
  --data '{"path":"core/Control/Arrow.mon","original":"before\n","current":"after\n"}' |
  jq
```

The same JSON API covers file catalogs, working-tree changes, Core symbols and
types, Unicode, Mark manual search, GNU Info, Org parsing and link audits, local
Wiki lookup, commit history and diffs, blog/community data, compiler discovery,
and tar member previews/downloads. `/__api/archive-member` returns JSON for a
preview and raw bytes with `download=1`. The `/__api` catalog lists methods,
paths, query or JSON body fields, and curl examples.

POST requests for save, formatting, diffs, blog, and community actions require
`Origin: $BASE`; `curl` can send that header explicitly. Source saves also
require the SHA-256 revision returned by `GET /__api/source`, preventing a
stale script from overwriting a newer edit. Formatting and diffs do not save
files. The REPL capability endpoint reports unavailable until a sandboxed
Monad evaluator exists; its evaluate route never runs submitted code.

## Focused pages

- `index.html` — Monad overview, quick start, language surface, and route cards.
  Its opening Sigma explorer combines a source-linked definition with an
  accessible interactive type-shape graph. Three.js is loaded locally and only
  when the graph approaches the viewport; a static diagram remains available
  when WebGL is unavailable or reduced motion is requested.
- `core.html` — Core signature search by type, the connected Unicode glyph
  keyboard, every indexed source definition, and compiler source atlas.
- `history.html` — Full-page local commit explorer; search commit messages or
  changed paths, open a patch, expand it across the page, and fold individual
  or all hunks. Use `n` / `p` to move between hunks. Additions are green;
  removals are red. Search never contacts a remote Git service.
- `changelog.html` — Curated project notes rendered from `changelog.md`.
- `blog.html` — Local Markdown publication, upvotes/downvotes, and comments.
  Posts with no comments show no comment list. The RSS 2.0 feed is
  `/__api/blog-feed`; it includes only published posts and uses the active
  loopback server port.
- `downloads.html` — Dedicated distribution page with live GitHub release
  metadata, attached assets, source archives, and repository build steps. It
  shows an explicit empty state instead of inventing binary releases.
- `shortcuts.html` — Complete key reference for navigation, source editing,
  Unicode/keymap input, file-glob completion, Core search, and history review.
- `settings.html` — Thirty persistent browser-local preferences for reading,
  interface density, navigation, code presentation, and Source Desk, plus
  two-pixel code line spacing and executable paths discovered by the local
  server. Motion can follow the system, be reduced, or be explicitly enabled.
- `editor.html` — Project file browser, Markdown/Org reader, UTF-8 editor, and
  Monad-aware mathematical glyph input. Read-only `.tar`, `.tar.gz`, `.tgz`,
  `.tar.bz2`, and `.tar.xz` files open in a nested archive explorer with
  searchable members, ownership/mode/date metadata, safe text previews, and
  member downloads. Archive links and special files are never followed or
  extracted. Markdown, Org, and Emacs-style `;;; Commentary:` headings in
  rendered read views are native keyboard-accessible section toggles.
- `info.html` — A separate, fully web-native GNU Info reader modeled on
  Emacs `M-x info`. It reads local `.info` nodes with real Next/Prev/Up
  pointers, menus, cross-references, an index, a manual library, and history.
  The bundled `info/monad-reader.info` introduces this interface; it is not a
  replacement for the Monad language manual.
- `reader.html` — The primary reader for Mark-authored Monad documentation.
  Its HTML is generated from `mark/docs/*.mark`, and source citations open the
  Source Desk at the cited file and line. This is the sole Monad-authored
  manual. It exposes only generated Mark pages and never falls back to external
  language documentation. It reuses the shared page-chrome source-pane host
  without adding a second site masthead.

All pages share the same command palette, destination catalog, result
selection, and theme picker. `Meta+K` opens global search; `Ctrl+.` opens the
shared command palette, and `/` opens the current interface's search scope.
Inside global search, `Meta+N` / `Meta+P` move through results with wrapping,
and `Meta+J` opens the selected result like `Enter`. `/page` filters the
full-screen destinations; `/theme` previews swatches for Pine & Paper, River
Stone, Night Garden, Lilac Press, Deep Tide, and Signal.
`/recent` opens recent project files. Every top-level page, including Source
Desk, Documentation, Downloads, and Settings, has a direct full-screen command;
`/page history` narrows the list to History. The shortcuts page lists every
`/page` destination; `?` opens the complete keyboard reference.

The shared header uses self-hosted inline SVG paths for page and action cues;
icons inherit the active site theme and remain decorative to assistive
technology, with labels and shortcuts providing the accessible names. The
Documentation reader keeps its paper surface when Source Desk opens beside it.
Generated `Source: path:line` links identify the target with a code glyph and
open the companion pane at that exact file and line instead of replacing the
reading context; the reader respects the Source-link opening preference.
Directory links open a structured listing in the same pane;
selecting a file replaces the listing with its source while keeping the current
page open. Embedded editor actions wrap to fit the split pane without a
horizontal toolbar scrollbar.

Settings groups its 30 live preferences into Paper & reading, Interface,
Navigation, Code, and Source Desk. Changes update the page immediately, persist
in browser `localStorage`, and are shared with the manual iframe and Source Desk
pane. Executable paths occupy full-width rows so labels and paths remain easy
to scan and copy.

On every page, `j` / `k` scroll down / up, `n` / `p` move between sections,
and `g` returns to the top. In History, `n` / `p` move between open patch
hunks, while `j` / `k` scroll the patch. These navigation keys pause while
focus is in a text field; the Source Desk editor keeps its native and Emacs
bindings.

`/` opens one shared palette in the current interface's search scope: local
Documentation passages only in the reader, Core definitions and types in the
Core explorer, commit messages and paths in History, matching files in the
Source Desk, release assets and build details in Downloads, and controls in
Settings. Editable source buffers keep `/` as text.
`Shift`+`g` starts a destination sequence: `h` Guide, `t` Core, `c` History,
`b` Blog, `l` Changelog, `d` Documentation, `e` Source Desk, `k` keyboard
reference, `q` Core type search, `m` the Monad language manual, `i` GNU Info,
`r` Downloads, or `s` Settings. `Alt+X` opens the global command palette with
an `M-x` prefix: type `info` and press Enter to open the web Info reader.
`/page` and `/recent` remain palette commands. The full key map is available
with `?`.

Each dedicated page shows its own key strip; the full reference is linked from
every strip. `/trace` opens a live, local-only view of browser
`PerformanceObserver` entries (FCP, LCP, CLS session windows, interaction
samples, long tasks, and same-origin resource timing). The interaction sample
is explicitly not reported as field INP. Nothing is sent or persisted.
The CLS session-window rule follows
[web.dev's CLS guidance](https://web.dev/articles/cls); the browser API is
[`PerformanceObserver`](https://developer.mozilla.org/en-US/docs/Web/API/PerformanceObserver).
See [INP's field-measurement definition](https://web.dev/articles/inp) before
interpreting a local interaction sample as a user-population metric.

Use `./make test` for the page/API contracts, including real HTTP requests to
the reader, scoped documentation search, Core type search/source links, safe
tar catalog/member access, and live-reload versioning. `./make benchmark web --repeat 5 --warmup 1` runs a separate
loopback-only server and reports cold, median, and p95 delivery times and body
sizes for the Guide, Source Desk, Settings, Downloads, compiler status, Core
APIs, Documentation reader/search, and the local code-widget, Sigma, Pretext,
and Three.js assets; it does not stop or replace the development server.

## GNU Info — a separate native-node web reader

Open <http://127.0.0.1:8000/documentation/info.html> or use `M-x info` from
any non-editable site surface: `Alt+X`, type `info`, press Enter. `G` then `I`
is an alternative. The reader uses native GNU Texinfo **Info** files; it does
not convert a PDF, Sphinx page, or Markdown document into a pretend Info node.
The upstream GNU Texinfo `makeinfo` tool builds the bundled reader guide from
`documentation/info/monad-reader.texi`. Regenerate it with:

```sh
makeinfo --no-split documentation/info/monad-reader.texi -o documentation/info/monad-reader.info
```

The Python standard library handles `.info`, `.info.gz`, `.info.xz`, and
`.info.bz2`, including indirect `manual.info-1` split subfiles. `.info.zst`
uses an optional local `zstd` utility. No external JavaScript packages,
network services, shell evaluation, or Emacs Lisp execution are required.
The native file is the source of truth; server-supplied text ranges become
safe DOM text and anchor elements, not trusted HTML.

The server discovers installed manuals under the checkout-local
`documentation/info/` and conventional system Info directories. Set
`MONAD_INFO_PATH` to a colon-separated list of other local manual directories
(additive). `INFOPATH` is also honored; its GNU-compatible trailing separator
includes defaults. Requests cannot select arbitrary filesystem paths.

The Info interface is three-pane: installed manuals, the text/node reader,
and the current manual's node graph. The minibuffer, modeline, and `M-x`
command palette preserve Emacs's document navigation model:

- `n`/`p`/`u` follow Next/Prev/Up; `t` goes Top; `d` opens the directory.
- `l`/`r` traverse reader history; browser Back/Forward restores deep links.
- `g` completes node names, including `(manual)Node` expressions; `m` picks
  menu entries and `f` selects cross-references; `1`–`9` choose menu items.
- `s` performs full-text search; `i` searches index nodes; `Tab`/`Shift+Tab`
  move between references when the reader is focused.
- `Space`/`Backspace` scroll; `[`/`]` traverse nodes in physical file order.
- `Alt+X` opens the Info command palette. `Info-validate` audits all resolvable
  node pointers and references; `Monad-validate-documentation` audits static
  project pages and fragment links. Both return diagnostic rows in the UI.

Direct links are stable: `info.html?manual=monad-reader&node=Keyboard`. The
local API offers `GET /__api/info/manuals`, `/__api/info/node`,
`/__api/info/search`, `/__api/info/audit`, and `/__api/documentation-links`.
Info reference auditing distinguishes **broken targets in installed manuals**
from **not-installed external manuals**. Documentation link auditing defers
Mark-generated pages while their build output is absent; it never counts
skipped validation as a pass.

This cycle intentionally does not implement Emacs Lisp active nodes, display
Info image directives, or claim full parity with `info.el`'s extensive
functions. These remain explicit follow-up compatibility areas. The reader's
keyboard, link, and history contracts are covered by source and API tests;
visual browser testing needs a browser that can access the local server.

In a documentation-only archive, the server starts even when `mark/` is absent
and prints that the authored Mark manual cannot be built. If the Mark build is
present and fails, startup still fails rather than serving silently stale
language pages.

Test the reader and static link validation without a compiler build:

```sh
python3 -m unittest documentation.test_info_reader documentation.test_link_integrity
python3 -m documentation.link_integrity
```

## Source Desk

Use **Source Desk** in the shared navigation or open
<http://127.0.0.1:8000/documentation/editor.html>. The catalog covers project
text and supported media while excluding generated build/cache trees.

Source Desk opens at a structured repository-root listing, not an arbitrary
source file. Open a directory by clicking it, use breadcrumbs or **Parent
directory** to move upward, or type a project-relative directory into the path
field. Each folder summarizes its recursive files, subfolders, byte size, and
working-tree changes; file rows show type, extension, size, modified time, and
`+n`/`−n` changes against `HEAD`. Deleted files remain visible as read-only
entries. Filter paths or glob patterns: `*.org` finds Org filenames anywhere;
`src/**/*.c` searches nested C sources. Arrow keys select matching path
completions; Enter opens the selected completion or first match; Escape
closes the completion list.
The embedded **LOCAL SOURCE** header uses a clickable path breadcrumb: folder
segments open that directory, and the final file segment opens the exact file,
including read-only media previews.

The standalone Source Desk fills the viewport with an independently scrollable
project explorer and a flexible workspace. Exact-path opening and the detailed
editor key list are compact disclosures rather than permanent header content;
on narrow screens the explorer and workspace stack vertically.

Markdown, Org, and reStructuredText open in the reading view. Their rendered
headings are keyboard-accessible disclosures; the table of contents reopens
collapsed sections before following a link. Emacs-style `;;; Commentary:`
section headers in archive-member previews use the same native toggle pattern.
Choose **Edit** to edit text or **Preview** to return to reading. Saves are
explicit and reject files changed since they were loaded. Other media remains
read-only. The editor fills its pane, focuses edit-mode files at the requested
source line (or the top-left for a new file), and hides line numbers and cursor
coordinates.

Source Desk opens `.tar`, `.tar.gz`, `.tgz`, `.tar.bz2`, `.tbz`, `.tbz2`,
`.tar.xz`, and `.txz` in a searchable, nested member explorer. It shows file
type, size, modification time, permissions, owner, and group, previews UTF-8
members up to 4 MiB, and downloads a selected member without unpacking it to
disk. Links and special files are metadata-only; absolute and parent-relative
member paths are never extracted. The local API returns a bounded index of at
most 20,000 members for archives up to 512 MiB; the browser renders 200 rows at
a time. `GET /__api/archive?path=...` indexes a project archive, and
`GET /__api/archive-member?path=...&index=...` previews or downloads a regular
member.

Project `.html` files open as rendered pages in the Source Desk workspace;
links to dedicated site pages such as the blog and changelog also open their
full page interfaces in the right pane instead of exposing HTML markup. The
preview fills the available pane width and height; use the divider to give it
more room. Choose **Edit source** to inspect or change markup. Local scripts
remain active in the embedded preview frame so page interactions keep working.
Site navigation and source links inside that preview reuse the same Source
Desk pane instead of opening another nested editor. Embedded reading mode
removes the duplicate Source Desk brand and headings while keeping its
contextual actions; its command palette, shortcut reference, and Escape-to-
close action remain connected to the outer page. The standalone editor retains
its full controls. The rendered page also drops its duplicate site masthead;
page navigation remains available in the outer shell, and in-page anchor links
stay in the current rendered document.

Embedded edit mode keeps the source path and close control in the outer split
header, then puts save state and editing actions in one compact toolbar row.
The redundant embedded editor title and Save-only header are omitted.

The guide reuses its source pane when at least 680 px remain for reading; its
initial width is clamped to preserve that reading area. Otherwise source links
open the Source Desk in the current tab. Page grids adapt to the actual
available content width, including when the pane is open. The divider supports
pointer dragging and arrow-key resizing, and opening the pane moves keyboard
focus into it; closing returns focus to its opener. No route spawns a new
browser window.

### Source Desk edit integrity

The browser edits LF-normalized Unicode while Source Desk retains a SHA-256
revision of the original file. Saves are conditional on that revision and are
serialized per path within the documentation server. The server stages a
replacement in the file's directory, fsyncs its content, retains POSIX mode
bits, verifies the opened revision again, atomically replaces the existing
file, and syncs the directory. It never creates a missing source file, follows
symlinked paths for writes, or attempts to write binary/media files. Text
files are limited to 4 MiB. External programs that do not participate in the
server's lock protocol can still race with its last validation; a fully
coordinated cross-process save protocol is not claimed.

Unmodified physical lines retain their original CRLF, LF, or CR endings,
even when those styles are mixed within one file. New and replaced lines use
the file's prevailing line-ending convention. Thus simply opening an
existing CRLF file never marks it dirty, and a normal save does not silently
rewrite the entire file into LF.

A stale edit receives HTTP 409. The Source Desk keeps the unsaved buffer
intact, exposes **Review conflict** to compare the opened revision, latest
disk version, and unsaved work, and offers **Export edits** to download a
local snapshot without changing the checkout. Reloading a dirty file always
requires confirmation, including after a conflict. The comparison preview
is bounded for large files; export captures the full editor buffer. Nothing
is automatically merged or silently overwritten. Source opening cancels
superseded requests, and a save response for an older buffer cannot mutate
another file's editor state.

Run the self-contained regression checks directly (even without a generated
Mark manual or compiled Monad core):

```sh
python3 -m unittest \
  documentation.test_source_transactions \
  documentation.test_source_save_http \
  documentation.test_manual_search
```

Source files open in read mode by default; the explicit Edit control enters
the editable buffer, and explicit `mode=edit` links remain honored. The editor
uses Maple Mono by default, with a system-monospace option and a
character-sized block cursor in edit mode. It supports `Ctrl+S`, `Ctrl+F/B/N/P`,
`Ctrl+A/E/Y`, `Ctrl+D/H/W`, `Alt+F/B/D/Backspace`, mark-and-region editing,
transpose, comment toggling, multi-cursor editing, undo/redo, and two-space
`Tab`. `Ctrl+K` opens the full-screen ArrayBox keyboard on pages that expose
it. In an editable Source Desk buffer, `Ctrl+K` keeps its Emacs
kill-to-line-end behavior; `Ctrl+.` opens the Source Desk command palette.
`Meta+K` opens global search where that palette is available.
`Ctrl+Shift+Up/Down` adds cursors and `Esc` returns to one. `Alt+Left/Right`
reopens the previous or next file. The block cursor blinks every 500 ms for
ten cycles, then remains solid; reduced-motion preference keeps it solid.

In read mode, resolved source names expose a hover affordance; clicking a
resolved identifier or operator opens its definition. Ambiguous names open an
in-buffer chooser with one aligned row per candidate, including kind, signature,
and source path/line. Choosing a row scrolls to the definition with a left-to-right
green arrival panel and a warm scanning trace; reduced-motion users receive a
brief static target. Read mode's local lexer distinguishes declarations,
keywords, types, type variables, numbers, strings, comments, delimiters, and
operators; Unicode mathematical glyphs expose their names, code points, and
keybindings. Edit mode keeps a plain editable text surface: clicks place or
extend the selection, and typing does not rebuild syntax highlighting or run
definition lookup.
**Format** runs the compiler formatter on the current `.mon` buffer without
saving. **Full screen** or `F11` expands the editor. The command palette can
copy a bounded PNG of the current buffer; font, directory, formatter, and image
actions are also available there.

Core and documentation links open in the existing right pane when the
remaining reading width is at least 680 px. Each opened definition is a browser-history
step: Firefox Back restores the previous file, caret selection, scroll
position, and any open definition chooser, or closes the pane. On
narrower screens, navigation reuses the current page rather than squeezing
either side.

The **Glyphs** button or `Alt+K` opens the connected mathematical glyph
keyboard from Core search or the Source Desk. Search the keyboard and its
keybindings by name, glyph, or sequence; the **Unicode** tab searches the
runtime Unicode Character Database and accepts direct `U+` code points,
including unassigned scalar values. The **Core** tab searches declarations and
opens exact source locations. In the embedded Source Desk, the workbench is
promoted above the whole site as a modal; the editor pane stays in place, and
choosing a glyph inserts it into the original field. A complete Unicode type
such as `(α → β) → List α → List β` can then use the existing structural Core
matcher.

The mathematical keymap uses a backslash leader: type `\alpha` followed by
Space to insert `α`. **Auto** is the default; it activates in editable Monad
`.mon`/`.wisp` buffers and Core type search. **Always on** and **Off** are
available in the glyph keyboard and persist for this browser profile.

`Ctrl+K` opens a full-screen keyboard overlay backed by the checked-out
ArrayBox `ArrayKeyboard` module. It uses ArrayBox's upstream APL keymap, glyph
names, and references for exploration. Its surfaces, text, and highlights use
the active site theme, including theme changes while open; the page behind it
is blurred, and `Escape` closes it. The Dyalog keyboard-layout reference opens
in a themed in-app reader rather than a new browser page. This is separate from
the Monad glyph workbench at `Alt+K` and the existing shortcut inspector, which
remains available from the visible **Keymap** header button.

Settings at `settings.html` adjusts code line spacing in two-pixel steps from
8 px tighter to 8 px looser, defaulting to 2 px tighter. The choice is stored
in browser-local storage and applies to Source Desk, rendered code widgets,
the local manual, terminal examples, and History diffs; prose leading is
unchanged. The installation section reports every executable discovered on
`PATH`, in configured `BINDIR`/`PREFIX`, the checkout build/local directories,
and `~/.local/bin`; it neither scans the filesystem nor executes binaries.
`GET /__api/compiler-status` serves this local-only status. When no path is
found, a site-wide banner links to Downloads. `G` then `S` opens Settings.

The Downloads page fetches the public `laluxx/monadc` Releases feed and lists
published files with their real release notes and sizes. If no releases exist,
it offers the current `main` source archive and the documented `./make` build
commands; a feed/network failure remains explicit and links to GitHub.
`/page downloads` or `G` then `R` opens the distribution page. Its small package
and compiler icons use the locally bundled Nytrix SVGs under their MIT license.

`unicode-input.js` exposes `window.MonadUnicode.attach(input, options)` for
registering another text field and `registerGlyphs([...])` for extending the
shared board and keymap. Each mapping supplies `glyph`, `key`, `name`, and an
optional `category`; Auto mode activates only for `kind: "core"` or a source
field whose context is set to `"monad"`.
The reusable JSON endpoints are `GET /__api/unicode-search?q=...` for
Unicode names and scalar values, `GET /__api/core-symbol-search?q=...` for
Core names, signatures, kinds, and source paths, and
`GET /__api/compiler-status` for executable locations visible to the loopback
server.

The local Core search and manual excerpts use vendored
[`@chenglou/pretext`](https://github.com/chenglou/pretext) for cached text/font
preparation and width-only layout updates. The browser bundle and exact upstream
license are under `vendor/pretext/`; there is no npm/CDN runtime dependency.
Core file groups render declaration links only when expanded, avoiding the full
declaration DOM on first paint. `text-layout.js` uses `ResizeObserver` for
width-only relayout, and the development server's hash-based live reload remains
enabled while editing.

## Code examples and interactive editing

Standalone `<pre><code>` examples across the site and local reference are
enhanced lazily as they approach the viewport. Snippets remain
source-markup-preserving paper text: no titlebar, card border, shadow, or nested
content frame. Hover or keyboard-focus a block to reveal its small floating
actions and pen control; the pen opens a local scratch editor without changing
repository files. The editor reuses `editor-features.js` for undo, multi-cursor
behavior, and editing operations, and loads the existing Monad syntax
highlighter only for Monad examples. Copy, reset, and source links remain
available where applicable. Large blocks stay readable but are not editable,
avoiding expensive text-buffer setup.

The opening Sigma definition is an example of the source-linked form:
`core/Syntax/Agda/Builtin/Sigma.mon` anchors point to their declaration lines,
while the pen opens a scratch copy using the same editor engine as Source Desk.
The Three.js r180 ES modules are vendored at `vendor/three/` with their MIT
license; the page does not load a runtime from a CDN.

## Vendored Nytrix visual assets

The upstream [Nytrix repository](https://github.com/nytrix-lang/nytrix) is
MIT-licensed. Its 53 website SVG icons and the site's favicon/logo are copied
under `vendor/nytrix-assets/assets/website/`; the upstream license is retained
at `vendor/nytrix-assets/LICENSE`. The Nytrix brand marks remain unused by the
Monad interface. The social-preview image and remote fonts/scripts are not in
that licensed asset tree, so they are not mirrored here.

## Core signatures and source links

Core search uses explicit annotations and links each result to its exact
source declaration. It accepts function arrows, lists, tuples, simple effect
arrows, and repeated type variables; name filters such as
`map :: (a → b) → List a → List b` narrow results. It does not infer signatures
for unsupported dependent forms. See [`type-search.md`](type-search.md) for the
matching model and Hoogle design references.

The Core directory is populated from the same local symbol index used by the
command palette. Expand a source file to browse its indexed declarations; each
name, signature, and source location opens in the editor. Rendered Markdown and
Org Core symbols link to definitions; repeated names show a definition picker.
The compiler atlas links to named implementation functions rather than generic
file starts.

The `Alt+K` Monad glyph-workbench interaction is generalized from ArrayBox’s
Glyphs keyboard ([MIT notice](vendor/ArrayBox-MIT.txt)); it is restyled for
Monad and loads no ArrayBox interpreter, language documentation, or branded
image assets. The separate `Ctrl+K` overlay uses ArrayBox's actual keyboard
module from the `vendor/array-box` submodule, under its upstream MIT license;
it runs from local files without an external runtime download. The Monad
workbench uses the local Maple Mono NF WOFF2 webfont; its SIL Open Font License
is in `vendor/MapleMono-OFL.txt`. The original TTF is retained in
`vendor/MapleMono-NF-Regular.ttf`; the site serves the smaller WOFF2 copy.

## Equations, changelog, and blog

Markdown and Org reading views render `$...$`, `\(...\)`, `$$...$$`, and
`\[...\]` with the locally vendored KaTeX 0.16.22 assets. Code blocks remain
literal. The `vendor/katex/` distribution and fonts are MIT-licensed; upstream
license and attribution are kept in `vendor/katex/LICENSE`.

`changelog.md` is the curated project log shown on `changelog.html`. Compiler
posts are Markdown files under `blog/posts/`; publish from `blog.html` or edit
an existing post through the Source Desk. The RSS endpoint serves a generated
RSS 2.0 document. Votes and comments stay in the ignored
`build/documentation-community.json`; they are local checkout state, not a
hosted discussion service.

The overview loads Core file, physical source-line, and indexed declaration
counts from `/__api/stats`. The history explorer queries this checkout’s Git
refs and supports literal repository-relative path filters. Patches over 5,000
lines or one million characters are truncated with a notice and a `git show
<hash>` command for the complete patch.

## Mark-authored Monad documentation

`mark/docs/*.mark` is the only documentation manual. `make -C mark docs`
validates stable document IDs, source citations, and local links, then
generates the HTML pages consumed by the reader. Open **Documentation** in
the shared navigation or visit
<http://127.0.0.1:8000/documentation/reader.html?manual=mark/index.html>.
Generated pages under `/documentation/reference/mark/` route through this
reader. Search and chapter-scoped search operate only on the local Mark
corpus; source citations open the Source Desk at the checked file and line.
The reader's links and section outline preserve browser history, so Back and
Forward restore the selected page and passage.

## Local Wikipedia (Cycle 3)

The **self-hosted Wikipedia reader** is at `documentation/wiki.html`. Every
Documentation, Info and Source Desk page loads the local lookup panel; select a
term and press **Alt+W**. The accompanying import program reads genuine
Wikimedia XML dumps and creates an offline SQLite FTS5 database. The dump
corpus is not included in this repository/delta archive.

For an explanation of licensing, corpus setup, limits and APIs, see
[`wiki-integration.md`](wiki-integration.md).

### Full Agda reference import (Cycle 32)

The Monad Mark reader uses the Agda 2.9.0-rc3 chapter hierarchy. To fill the
locally editable reference with **all available upstream documentation HTML**
(including cross-linked auxiliary chapters and illustrations), run:

```bash
python3 documentation/sync_agda_290rc3.py --replace
```

This requires access to Agda Read the Docs at the time of downloading, unless
an offline HTML archive is supplied with `--archive`. It preserves existing
chapters in `documentation/manual/_before_agda_import/`. Original Agda copyright
and license notices remain in `documentation/manual/AGDA-LICENSE.txt`. Imported
text is reference material for manual editing, **not verification of Monad's
current compiler features**. Detailed migration instructions are in
`documentation/manual/AGDA-MIGRATION.md`.
