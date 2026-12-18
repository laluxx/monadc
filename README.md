# Monad

Monad is an experimental functional systems language implemented in C and LLVM.
It combines S-expression and indentation-friendly Wisp syntax, Hindley-Milner
inference, dependent-type experiments, algebraic data types, type classes, C
FFI, inline assembly, a REPL, language-server tooling, and a large executable
language specification.

Monad is a language where you can love or hate parentheses as much as you want.

The repository is deliberately split between **implementation**, **language
source**, and **generated state**. Generated state does not belong beside source
files.

## Quick Start

The canonical developer front door is `./make`:

```sh
./make deps
./make all
./make test
./make bootstrap
```

The compiler produced by the Python build frontend lives at:

```text
build/bin/monad
```

`./make bootstrap --until stage1` builds a runnable compiler written in
Monad, then uses it to compile native programs returning 42 and 23 and to
reject unsupported source. The experimental driver is
`core/Compiler/Driver/Cli.mon`; its existing text frontend lowers to RuntimeHIR,
and its Monad assembly backend targets Linux x86-64. It invokes `cc` only to
assemble and link, without calling the C Monad compiler on input programs.
The stage-one executable accepts `SOURCE.mon -o EXECUTABLE` and `--version`.

`./make bootstrap` requests the full stage-0 → stage-1 → stage-2 chain.
Stage zero is C; stage one is the Monad compiler built by C; stage two must
be built by stage one from the same compiler source and pass the executable
checks. **Stage one currently passes; stage two rejects the compiler's own
source.** The restricted grammar still lacks the recursive data, lists,
strings, pattern matching, imports, and effects used by its implementation.
This is an executable first compiler stage, not full self-hosting or the
kernel-admitted compiler route. Missing files are not the only remaining work.

Logs, source hashes, exact commands, stage binaries, generated assembly,
canary executables, and machine-readable results live under `build/bootstrap/`.
`--until stage0` stops after building C and running the native frontend
assertions. Failed stages return a nonzero status; partial stages do not
establish a self-rebuild.

Inspect the available workflows with:

```sh
./make help
./make doctor
./make targets
```

On supported Linux distributions and macOS, `./make deps --install` can install
common host build tools. Project libraries may still require the platform's LLVM,
libclang, readline, GMP, and pthread development packages.

## Documentation

Run the local Monad guide, Mark-authored Monad manual, and repository source
reader/editor with:

```sh
python3 documentation/serve.py --port 8000
```

Open <http://127.0.0.1:8000/>. Focused pages cover Core type search, commit
history and diffs, curated changelog, the local compiler blog and RSS feed,
Downloads, keyboard shortcuts, and source-checked Mark documentation. The
Downloads page reads actual GitHub releases and provides source-build steps
when no release artifacts are published. Settings reports discovered Monad
executable paths without scanning the filesystem or running binaries. The
Source Desk browses and edits local project files; HTML pages open as rendered
previews with source editing available explicitly. See
[`documentation/README.md`](documentation/README.md) for routes, search
coverage, keyboard controls, themes, save behavior, and Mark authoring.

The `Ctrl+K` keyboard overlay uses the checked-in ArrayBox Git submodule. After
a normal clone, initialize it with `git submodule update --init`; alternatively,
clone with `--recurse-submodules`.

The web/API contracts run in `./make test`; the loopback delivery benchmark is
`./make benchmark web --repeat 5 --warmup 1`. The site includes page-specific
key help, a local `/trace` PerformanceObserver panel, Pretext-backed text
layout, Core Monad syntax highlighting, and source-definition navigation.

## REPL

`monad repl` starts the Readline interactive REPL on a terminal. It provides
electric pairs, Wisp multiline continuation, Emacs-style editing and history,
tab completion, and `Ctrl+C` cancellation for active evaluation. Piped input
uses the plain accumulation loop for complete forms. Use
`monad repl --attach PID` to attach to a live Monad REPL control session.

## Repository Layout

```text
src/                         host implementation source
├── *.c, *.h                 compiler/runtime/frontend/backend
├── emit/                    verified HIR modules and native emission
├── qtt/                     quantitative/dependent compiler pipeline
├── effects/                 effect-system implementation
├── concurrency/             concurrency runtime/compiler support
├── embed/                   embedding and compiler APIs
├── tooling/                 developer-facing tools
│   ├── lsp.c/.h             language server
│   ├── repl.c/.h            REPL
│   ├── lsp_repl.c/.h        LSP/REPL bridge
│   └── console.py           shared terminal presentation
└── testing/                 host-side test infrastructure/contracts

core/                        shipped Monad core/prelude library
tests/                       authored Monad tests — .mon files only
how_to/                      focused executable examples
examples/                    larger language demonstrations
mark/                        exported sibling project (../mark): Mark-authored Monad manual
src/HIR/                     typed hierarchical graph IR, optional standalone build
etc/                         research/assets, optional for building
build/                       all generated build/test/editor state
```

Developer tooling is rooted at `src/tooling/`; host verification infrastructure is rooted at `src/testing/`.

The important boundary is simple:

- implementation code belongs under `src/`;
- authored language verification belongs under `tests/` and is `.mon`;
- host contracts that genuinely require Python/C/C++ belong under
  `src/testing/`;
- generated state belongs under `build/` and is disposable.

## Native Emit CLI

`monad emit-x86-64 <input.mdir> [-o <output.s>]` loads one versioned MDIR
function, verifies the untrusted IR artifact, and emits x86-64 assembly for the
host ABI under the entry symbol `monad_native_entry`. Without `-o`, it writes
an adjacent `.s` file. The native Emit subsystem is compiled into Monad, but
the source-language frontend does not yet lower Monad programs into this IR.
Ordinary `.mon` compilation remains on the LLVM path. This command does not
bypass QTT, source checking, or frontend lowering.

`src/emit/hir.h` also exposes verified multi-function HIR modules, canonical
MHIR transport, policy-sensitive artifact-cache keys, module optimization,
and x86-64 relocatable-object emission. This API is separate from the CLI's
single-function MDIR assembly command; source-to-HIR lowering remains
unimplemented.

## Quantitative Source Analysis

Source-grade extraction refines an accepted Hindley–Milner scheme when the
source AST has the binder identities and shape required by the QTT analyzer.
If that optional extraction cannot interpret evaluator-generated or
macro-shaped source, compilation keeps the accepted HM scheme and omits the
grade refinement; only allocation failure is a hard analysis error.

## Building

### Canonical Python build

```sh
./make all
./make debug
./make release
```

The Python frontend keeps objects, libraries, and executables under `build/`:

```text
build/obj/
build/lib/
build/bin/
```

The Python script is the only build implementation. There is intentionally no
root `Makefile`; invoke it directly for all workflows:

```sh
./make all
./make release
./make asan
./make ubsan
./make test
./make core
./make clean core
./make core tar
./make how_to
./make test-embedding
```

`./make clean core` removes generated core interfaces, state, bytecode, and
extensionless native executable outputs while preserving authored files and
test scripts. `./make core tar [tar options]` runs that scoped cleanup before
delegating to the standard full-workspace `tar` handoff command.

### CMake build

CMake remains a supported portable/CI build path:

```sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Debug
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

CMake exports a compilation database automatically.

## Editor / clangd Support

`./make` maintains `compile_commands.json` for the Python build so clangd can
understand files at any depth under `src/` without changing source includes to
editor-only paths such as `../../...`.

```sh
./make compdb
```

The canonical database is written to:

```text
build/compile_commands.json
```

and a root `compile_commands.json` link is published for normal clangd ancestor
discovery.

The compilation database is generated directly from the Python build plan; GNU
Make and Bear are not involved in its generation.
Successful `./make all`, `./make debug`, and `./make release` refresh the
database automatically. Set `MAKE_COMPDB=0` only when you explicitly do not want
that behavior.

### OMP language server

This repository includes a project-level OMP LSP configuration at
`.omp/lsp.json`. It starts `monad lsp` for `.mon` files when OMP is launched
from this repository. Install or build Monad so `monad` is available on
`PATH`; OMP's `lsp` tool then connects to the Monad server. Check discovery
with the OMP `lsp` tool's `status` action and request diagnostics with its
`diagnostics` action. The server runs the Monad reader/parser and HM inference
for open documents, publishes parser diagnostics and lint findings, and
provides source-backed document symbols, inferred top-level types, hover,
definition, workspace-index entries, lint quick fixes, lexical semantic
tokens, top-level inferred-type hints, and indentation-based folding ranges.
HM inference currently supplies symbol type details, not a complete compiler
diagnostic pass; dependent/QTT compilation phases are not run. The LSP must
not be treated as a complete build check. OMP's `lsp` tool owns the editor-facing
diagnostics and navigation requests; compiler and lint rules remain implemented
by their respective Monad subsystems.

## Tests

The public test front doors are:

```sh
./make test
./make test --no-contracts
build/bin/monad test list
build/bin/monad test runner
build/bin/monad test core
```

`./make test` builds the compiler, runs the authored `tests/**/*.mon` fixtures,
then runs the host-level contracts. The latter are shown with their own hollow
diamond marker; pass `--no-contracts` when iterating on authored fixtures only.
The UI keeps its Unicode glyphs when output is redirected, so Emacs
`compilation-mode` receives the same readable hierarchy as an interactive
terminal. Use `./make --glyphs ascii test` (or `MONAD_GLYPHS=ascii`) only for
logs or environments that require a plain-ASCII stream.

`tests/` is intentionally data, not test infrastructure. Every authored file in
that tree is a `.mon` fixture. Expectations live in fixture metadata rather than
parallel `.stdout`, `.json`, or ad-hoc Python sidecars.

### Host C compiler differential fuzzing

`./make fuzz-csmith` runs a reproducible differential campaign over Csmith-
generated C (or C++ when that Csmith mode is selected). By default it compiles every program with the compiler selected by
`$CC` (or `cc`) and compares execution against `clang`, at `-O2`. This exercises
the host C compiler toolchain used to build Monad; it does **not** send C code
to Monad's `.mon` frontend. See the [Csmith project documentation](https://github.com/csmith-project/csmith/blob/master/README.md)
for the generator and its differential-testing model.
This optional command requires Csmith, its `csmith.h` runtime header, and two
compatible C compilers; other `./make` workflows do not depend on Csmith.

```sh
./make fuzz-csmith --cases 1000 --seed 500 --jobs 4 --timeout 30
./make fuzz-csmith --compiler clang --reference gcc --cases 200
./make fuzz-csmith --csmith-arg=--no-pointers --json build/test/csmith/report.json
./make -v fuzz-csmith --cases 1 --seed 41
./make fuzz-csmith --csmith-help all
./make fuzz-csmith --cache-dir build/test/csmith/cache --baseline build/test/csmith/older.json
```

Seeds increment from `--seed`; non-passing cases retain generated C, compiler
and runtime logs, and command metadata under `build/test/csmith/`. A one-sided
compile failure is a compiler-acceptance mismatch; completed runs with
different stdout or exit status are output mismatches. A one-sided runtime
timeout is reported separately as a possible performance/non-termination
divergence because the output oracle did not complete. If both compilers fail
or both executions time out, the case is inconclusive; Csmith programs can
contain infinite loops. `--keep` retains passing cases too. Use
`./make help fuzz-csmith` for all compiler, generator, parallelism,
timeout, artifact, and report options. Every Csmith generation option supported
by the installed executable is available through repeatable
`--csmith-arg=ARG`; `--csmith-help all` prints
Csmith's complete installed basic and advanced option reference. The campaign
owns each seed and output path, and isolates Csmith split-file output in each
seed workspace. `--nomain` runs compile-only comparisons; `--lang-cpp` with
optional `--cpp11` selects GNU++17 parsing and warns that generated C++
extensions can be compiler-specific.
Options that permit undefined behavior are passed through but reported as
unsafe for differential-oracle conclusions. Standalone Csmith delta/reduce
commands require an input and a reduction predicate; the seeded campaign
rejects those utility modes rather than misreporting them as generated cases.

By default reports roll under `build/test/csmith/cache/latest.json` and
`previous.json`. Each new run compares overlapping seeds only when the complete
generated source set has the same SHA-256. Reports distinguish output fixes and
regressions, timeout resolutions and performance regressions, resolved
inconclusive cases, coverage loss, changed source, and runner errors. A
configuration fingerprint prevents causal claims when Csmith, compiler flags,
timeout, host, outcome rules, or other settings changed; compiler version
changes remain visible so compiler upgrades can be compared. Disable persistence
with `--no-cache`, or select an explicit baseline with `--baseline PATH`.
Existing Monad-source fuzzing remains available through `./make fuzz-synthesis`.

### Layout and machine-code branch coverage

The [Mark test-authoring guide](documentation/reader.html?manual=mark/testing.html)
describes fixture metadata, tiers, runner commands, and test organization. The
manual lives in the exported sibling checkout `../mark`; the local reader serves
it from there (`../mark/build/html` is generated by `make -C ../mark docs`, and
the mark program reads this repository's `core/` for its module census).

Machine-code branch coverage of the compiler itself lives in
`tests/machine-code-branch-coverage/` (gcov branch-arc + MC/DC-style
condition coverage, an objdump conditional-branch census with redacted
review snapshots, a generated-code census, and optional perf PT/LBR/IBS
hardware tracing):

```sh
./make test-mcode-branch-coverage
```

The canonical language runner lives under `src/testing/runner.py`. The core
module runner lives under `src/testing/core_runner.py`. Host-level contracts for
embedding ABIs, portability, CMake, PTYs, packaging, and similar concerns live
under `src/testing/contracts/` because those concerns cannot honestly be tested
as Monad programs alone.

Useful selection commands include:

```sh
./make test --list
./make test codegen
./make test codegen errors reader
./make test --name 'pattern'
./make test --only-failed
./make test --rerun-first-failure
./make test --fail-fast
./make test --validate-metadata
./make test --jobs 8
./make test --no-contracts --profile --profile-output build/test/profile.json
```

For compiler throughput experiments, the native compiler also exposes a linear
batch protocol. Supply common flags once and send one tab-delimited source and
output path per line:

```sh
printf '%s\t%s\n' tests/a.mon /tmp/a tests/b.mon /tmp/b \
  | build/bin/monad batch -q
```

Each successful job emits `BATCH OK <output>`; malformed or failed jobs make
the command exit non-zero. `./make test` uses this protocol automatically for
plain compile/run fixtures, while reader goldens, diagnostics, and test blocks
keep their specialized subprocess paths. Per-fixture HOME directories remain
isolated even inside the persistent compiler clients. Because the compiler's
frontend currently retains native allocations across batch jobs, the runner
recycles each client at four jobs or 512 MiB RSS, whichever comes first; this
keeps parallel testing bounded on memory-constrained machines.

All test frontends use the same restrained terminal presentation as `./make`.

Native fixture links automatically use LLVM's `lld` when `ld.lld` is on `PATH`.
Set `MONAD_LINKER=bfd` to reproduce the target-default linker when diagnosing a
toolchain issue, or `MONAD_LINKER=lld` to require `lld` explicitly. `perf stat`
and `perf record` are useful for separating front-end, link, and test-runner
costs when tracking suite regressions.
`--profile` is opt-in and records compiler versus fixture subprocess time for
each selected test. It is intentionally separate from the normal gate so
timing collection never changes the default test contract.
Fixture execution is automatically parallelized with a bounded worker pool;
`--jobs N` overrides the worker count. Early-stop modes such as `--fail-fast`
remain serial so their stopping semantics stay exact.
The runner prewarms one temporary core-object cache for the suite while keeping
each fixture's HOME and mutable FFI cache isolated.

## Clean-Tree Policy

`./make clean` means a repository-level scrub, not merely `make clean`:

```sh
./make clean
./make clean --check
```

It removes generated build/test/editor/compiler state such as build trees,
objects, archives, compiler intermediates (`.mqti`, `.ll`, `.bc`), Python
caches, generated core JSON, compilation databases, coverage/profiling files,
and editor debris.

`--check` is non-destructive and exits unsuccessfully if generated state is
present. Managed Git hooks enforce the policy:

```sh
./make hooks
```

The hooks use:

```text
pre-commit  ./make clean --check
pre-push    ./make verify-push
```

`verify-push` is the single build-frontend entry point for the push gate: it
checks generated-state hygiene and then runs the complete quality gate. The
frontend also treats the optional checkout-local `.hooks/` state directory as
generated output, so `./make clean` removes it without touching the tracked
`.githooks/` scripts.

When publishing an intentionally incomplete branch, pass
`./make verify-push --allow-failures` (or set
`MONAD_VERIFY_PUSH_ALLOW_FAILURES=1` for `git push`). The gate still reports
all failures and never permits generated-state violations; only the final
quality status is explicitly overridden.

This makes a dirty source tree visible before garbage reaches Git history.

## Quality Gate

```sh
./make check
```

The quality gate is fail-closed: source hygiene, build, and canonical tests.
Additional checks belong in the Python frontend, which is the single source of
truth for build, test, packaging, installation, and cleanup.

## Installation

Install into the checkout for a user-local toolchain:

```sh
./make install local
```

This writes the compiler to `./local/bin` (with libraries, headers, and core
sources beside it) and never needs `sudo`. To install system-wide, use:

```sh
./make install
```

The Python frontend builds first as the current user, then asks `sudo` for
administrator access only for the final copy/prewarm phase when `/usr/local`
(or a `PREFIX` override) is not writable. The same Unicode progress UI remains
visible while `sudo` prompts. `./make uninstall local` removes the checkout-local
tree; `PREFIX`, `BINDIR`, `LIBDIR`, `INCDIR`, and `COREDIR` continue to override
the system install locations.

Sanitizer workflows are first-class:

```sh
./make asan
./make ubsan
```

## LLM Handoff Archives

`./make tar` is the canonical round-trip development handoff, not a release tarball:

```sh
./make tar
```

The default archive contains the complete authored working tree (tracked files plus
unignored new files), including compiler/runtime sources, `core/`, tests, docs,
examples, design/research context, tooling, hooks, CI configuration, and any new
top-level source areas added later. It also bundles `build/vendor/`, the relocatable
dependency/toolchain closure needed to compile the compiler from the archive. `.git`,
caches, ordinary build products, and other generated state are excluded.

Every handoff carries two independent integrity layers:

- `HANDOFF_MANIFEST.json` records cryptographic base/current workspace snapshots and
  the exact base→returned delta used for safe patching.
- `SOURCE_MANIFEST.json` hashes the complete packaged archive, including the vendor
  closure.

The generated handoff contains `.agents/skills/monad-handoff/SKILL.md`, the canonical
reasoning-agent procedure. On intake the agent runs `./make doctor`, `./make all`, and
`build/bin/monad eval '1 + 1'`; the bundled vendor toolchain activates automatically.

Normal LLM returns are compact verified patches rather than replacement archives:

```sh
./make patch-create
```

If files from the original handoff were intentionally deleted, patch creation fails
closed until that intent is explicit:

```sh
./make patch-create --allow-delete
```

Apply the returned patch to the checkout that created the original handoff with:

```sh
./make patch path/to/change.mpatch --dry-run
./make patch path/to/change.mpatch
```

Patching is three-way and fail-closed. Only base→returned operations are applied. A
touched local path must still match the exported base (or already match the returned
version), unrelated local edits are preserved, patch payloads and the reconstructed
post-image snapshot are hash-verified, and a conflict aborts before source mutation.
Successful application writes a rollback backup under `build/patch-backups/` and a new
handoff receipt under `build/handoff/`. Full returned handoff tars remain accepted as a
legacy compatibility path.

Optional archive modes are deliberately narrow:

```sh
./make tar --with-binaries   # also bundle the portable built compiler
./make tar --thin            # omit build/vendor; not self-contained
```

`--with-vendor` and `--with-context` remain accepted as compatibility spellings;
vendor and authored context are part of the default full handoff now. Before emitting a
default full handoff, `./make tar` stages the exact package and proves `doctor`, a clean
compiler build, and execution of the freshly built compiler. `--no-verify` exists only
as a diagnostic escape hatch.

## Running Programs

Create `hello.mon`:

```monad
show "Hello, Monad"
```

Compile it:

```sh
build/bin/monad hello.mon -o hello
./hello
```

On MSYS2/Windows the compiler and generated executable use the `.exe` suffix.

## Package Builds

A Monad package can keep its own language source under its own `src/` directory:

```yaml
name: hello
executables:
  hello:
    main: Main.mon
    source-dirs: src
```

```monad
(module Main)
show "Hello, package"
```

Then:

```sh
/path/to/monadc/build/bin/monad build
./build/hello
```

The compiler resolves checkout-local `core/` and the runtime archive during
development, so installing Monad globally is not required first.

## Windows / MSYS2

Use an MSYS2 UCRT64 shell. Install the UCRT64 toolchain, CMake/Ninja, Python,
pkg-config, LLVM/Clang, readline, and GMP packages, then use either `./make` or
the CMake workflow above.

The checked-in GitHub Actions workflow builds and verifies Linux and MSYS2
Windows configurations.

## Language Surface

Compiler files, the REPL, and embedded compiler analysis use the same Wisp
parser. Wisp application grouping depends on function arities: source-local
definitions are discovered before parsing, and supported scalar native imports
are supplied to the embedded compiler's parser for that compilation only.
Declaration syntax such as `module Mat4` preserves the bare module name even
when a constructor has the same name. A `Mat4.mon` module can therefore declare
the `Mat4` type and its top-level `method` operations without rewriting the
source into parenthesized REPL forms.
Result-pattern lowering can synthesize multiline `match` forms after the
initial Wisp protection pass; those forms stay atomic through tokenization and
are restored before reader parsing, preserving nested parenthesized branches.
Simple, non-parameterized type aliases are transparent in type checking.
Aliases declared with a builtin spelling resolve to a user-defined target
without replacing an existing builtin scalar representation; imports preserve
that alias behavior.

Monad currently explores:

- S-expression and Wisp syntaxes for the same AST;
- functions, lambdas, pattern matching, ADTs, and type classes;
- variadic source lambdas with rest parameters, including immediate invocation, and
  tail-position-safe `let`/`let*` initializers;
- Hindley-Milner inference and monomorphized code generation;
- dependent, refinement, and quantitative type-system work;
- effects and concurrency;
- arrays, lists, sets, maps, paths, strings, characters, and numeric families;
- C FFI through libclang;
- inline assembly and low-level layout support;
- REPL/JIT workflows;
- compiler-checked test blocks and first-class verification metadata.

Start with the [Mark-authored Monad manual](documentation/reader.html?manual=mark/index.html).
Its records link claims to current source locations and form the documentation
served by the local web reader. The manual's source of truth is the exported
sibling checkout `../mark` (`../mark/docs/*.mark`); regenerate its output there
with `make -C ../mark docs`.

