# Testing architecture

The test system has one deliberate authoring surface: **Monad source**.

## Authored tests

`tests/` contains only `.mon` files. Expectations that used to live beside a
fixture as `.stdout`, `.json`, or `.desugar` sidecars are stored in that
fixture's `TEST-*` metadata, so a test is one source file and one source of
truth.

Reader corpus rows that used to live in TSV files are normal `.mon` fixtures
under `tests/reader/`. Core law programs are normal `.mon` fixtures under
`tests/laws/`.

Run them with:

```sh
./make test
./make test --list-targets
./make test codegen errors reader
./make test --only-failed
```

Generated results and preserved failures live under `build/test/`; they never
belong in `tests/`.

## Test implementation

- `runner.py` — canonical `.mon` suite discovery/execution and terminal UI.
- `monad_binary.py` — compiler binary resolution.
- `core_runner.py` — exhaustive role accounting for every non-hidden `.mon`
  under `core/`. Every positive module is isolated and compiled/tested,
  regardless of its historical execution role. Negative specifications run
  too and must produce their expected semantic diagnostic in the fixture;
  parser errors, crashes, and dependency failures never count as successful
  rejection. An unfiltered `./make core` must execute the whole inventory.
- `core_manifest.py` — source-role classification and explicit semantic
  rejection expectations. Roles do not filter execution. An unclassified
  source fails `./make core`.
- `core_inventory.py` — module declaration, native import-resolution, and
  role-coverage audit for the complete Core source tree.
- `contracts/test_dependent_kernel.py` — compiler-link-boundary checks for
  transparent versus opaque function conversion, opaque runtime execution,
  symbolic max-plus universe equality/order/cumulativity, and fail-closed
  metavariable scope/occurs handling.
- `contracts/` — Python host/toolchain/API contracts that cannot honestly be
  expressed as Monad programs (PTY behavior, C embedding ABI, build-system
  policy, platform checks, optional external Agda proof checking, and similar
  boundaries).
- `contracts/fixtures/` — C/C++/shader inputs owned by those host contracts.
- `data/` — non-test input corpora such as property/fuzz descriptions and
  generated documentation data.

Python is infrastructure here, not the language-level test format.
