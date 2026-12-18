# Local Monad manual — authoring scaffold

This directory is a self-contained, editable starting point for the Monad manual.
Its chapter taxonomy is informed by the publicly documented Agda manual, but
**the source text here is original placeholder/editorial prose, not a copy of
Agda’s manual or a compiler-verified specification.** This distinction prevents
features of Agda from being mistakenly presented as implemented in Monad.

* Edit `*.html` files in place to write the Monad manual, keeping the `.document`
  wrapper and stable heading IDs so the search index and deep links work.
* Add or reorder navigation in `catalog.json` (`path`, `title`, `group`).
* Visit `/documentation/reader.html?manual=mark/index.html` to read locally.
* If the compiler checkout has `mark/build/html/index.html`, that generated
  Mark output takes precedence automatically. This scaffold remains untouched.
* The Mark source of truth remains `mark/docs/` when available. This is not a
  substitute for a successfully generated, checked Mark manual.
* Reference outline inspiration: https://agda.readthedocs.io/en/stable/index.html
  and https://github.com/agda/agda/tree/master/doc/user-manual.

There is no bundled third-party manual content. Replace placeholders using the
actual compiler source, tests and validated language examples.
