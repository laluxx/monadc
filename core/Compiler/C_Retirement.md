# C retirement ledger — replacing the C compiler with `core/Compiler`

This is the migration ledger for retiring the C99 host compiler
(`src/`) in favor of the self-hosted rewrite under `core/Compiler/`. It
complements `ARCHITECTURE.md` (canonical rewrite topology) and follows the
`Migration/` conventions: checksum-verified deletions, one owner per
responsibility, no fabricated equivalences.

The premise (recorded decision): the rewrite is the quality bar; the C tree
is the bootstrap and legacy fallback until every gate below passes.

The immediate priority is the earliest executable self-rebuild. Bootstrap
the subset used by the compiler's own dependency closure before pursuing
parity with every C compiler feature. Feature-parity gates still govern C
retirement; they are not prerequisites for the first self-hosted stage.

## Why the C tree cannot be deleted today

Verified obligations still owned by C:

1. **Bootstrap.** The C compiler is the stage-zero toolchain for building
   native Monad compiler modules. Each module still needs observed native
   compilation and execution; a source inventory or Python model is not that
   evidence. The rewrite consumes programmatic
   `SourceCFG`/`EffectCFG`/`RuntimeHIR` values; no removed C stage may go
   before a native Monad compiler exists to build the next stage.
2. **Written artifacts.** `Target.X64`/`Format.ELF64` produce bytes in
   memory; "actual writing of emitted byte vectors" remains an open
   obligation in `ARCHITECTURE.md`.
3. **Surface parser.** The language reader (`reader.c`, `wisp.c`,
   `reader_syntax.c`, `wisp_arity.c`, `macro.c` — S-expr + Wisp layout +
   sugar) is not fully replaced. `Bootstrap.Text` implements a restricted
   textual frontend for first-order `Signed64` declarations. Its grammar
   does not yet express the compiler's own source closure.
4. **HM typechecker.** `infer.c`, `types.c`, `typeclass.c`, `infer_env.c`,
   `+pmodule` +qt (qua+nt) — quantitative/dependent analysis (`src/qtt/`)
   are outside the rewrite; per `ARCHITECTURE.md`, "kernel typing is not
   established by IR" and the kernel-frontend route is a restricted,
   independently-replayed boundary.
5. **Head-of-line tooling.** REPL, LSP, debugger, live eval, diagnostics,
   editor tooling (`src/tooling/`, `src/debugger.c`, `src/live_*.{c,h}`,
   `src/completion.c`) are all C today.

## Ownership ledger

Each C responsibility maps to exactly one future owner. `fate` is the
recorded decision; `until` is the gate that releases it.

| C owner (current path)                                     | Fate        | Future owner in rewrite            | Release gate |
|------------------------------------------------------------|-------------|------------------------------------|--------------|
| `src/runtime*.c`, `src/arena.c`, `src/env.c`               | **keep**    | Native substrate for compiled Monad | `core/Compiler` routes execute produced binaries (via `NativeLab` ELF write) |
| `src/embed/`                                               | **keep**    | Public C embedding boundary         | explicitly long-term (public contract) |
| `src/reader.c`, `src/wisp.c`, `src/reader_syntax.c`, `src/wisp_arity.c`, `src/macro.c`, `src/string_index.c` | **supersede** | surface parser library (new `Compiler.Frontend.Text`) | produces `SourceCFG` for the full test gallery of surface cases |
| `src/infer.c`, `src/types.c`, `src/infer_env.c`, `src/typeclass.c`, `src/pmatch.c` | **supersede** | kernel-based source typing + runtime-HIR admission | all 1,700 core/language `.mon` fixtures type-check through the pipeline |
| `src/qtt/`                                                 | **supersede** | quantitative/dependent analysis (new `Compiler.Analysis.Usage`) | usage/compound discipline fixtures pass |
| `src/codegen.c`, `src/asm.c`, `src/module_object.c`, `src/linker_config.c` | **supersede** | `Target.X64` + `Format.ELF64` + a monad-native link step | `codegen.*` suite (1091 fixtures, today's largest tier) |
| `src/module.c`, `src/module_export.c`, `src/dep.c`, `src/buildsystem.c`, `src/config.c` | **supersede** | driver + registry: file-driven `.mon` compile, deps, core cache | `modules.*` + `tests/` suite contracts |
| `src/main.c`, `src/cli.c`, `src/compiler_diagnostic.c`     | **port**    | `Compiler.Driver.Cli` (argv, file IO, exit codes) | CLI parity contract suite |
| `src/tooling/*` (REPL/LSP/console), `src/debugger.c`, `src/completion.c` | **port** | tools in Monad via `embed` API debt for <$30-kit | REPL/LSP smoke contracts |
| `src/live_eval.c`, `src/live_main.c`, `src/bytecode*.c`, `src/optimizations.c`, `src/features.c` | **retire or port** | feature-parity decision per feature | same as above |
| `src/spirv.c`, `src/typst_emit.c`                          | **retire**  | — (non-core emitters)               | owner confirms no shipped user |
| `src/emit/` (C native-emitter cycles)                      | **retire**  | superseded by `Target.X64`          | `Target.*` tests green |
| `src/HIR/`, `src/effects/`, `src/concurrency/`             | **retire**  | separate C experiments, superseded by `IR.RuntimeHIR`, `Pass/Effects`, analysis | checksum-verified deletion, `Migration/` flow |
| `src/testing/` (Python contracts)                          | **keep**    | host contracts may test either host |languages: language tests stay `.mon` fixtures |
| `*.o`, `*.a`, generated-bybuild | not source — see `./make clean` | — | — |

## Required milestones, in dependency order

1. **Driver CLI** (`Compiler.Driver.Cli`): argv, `.mon` file ARE read
   via `IO.File`, emit ELF to a file, exit codes; still requires the C
   compiler to build itself (fine — bootstrap).
2. **Artifact writing**: prove `Format.ELF64` writes and produces a
   loadable object/file that the runtime can execute for a canary.
3. **Surface parser** in Monad (`Compiler.Frontend.Text`): reader for the
   S-expression and Wisp surface; target is C-reader behavioral parity on
   the `.parser`/`reader.*` fixture tiers.
4. **Bootstrap source typing**: check the subset used by the compiler's
   actual source closure, retaining explicit rejection of unsupported forms.
5. **Self-hosting bootstrap**: `Compiler` compiles `core/Compiler` and the
   core prelude registry; stage-2 binary recompiles itself and is bit-level
   equivalent to stage-1 output when possible.
6. **C deletion phases** (checksum-verified, in order): codegen+asm →
   reader/wisp → infer/types/qtt → modules/dep/buildsystem → tooling.
   The runtime, embed API, and Python testing infrastructure stay until a
   separate decision names their successors.

Expand parser, typing and code-generation fixture parity after the first
self-rebuild, before releasing the corresponding C retirement gates.

## Native stage-zero regression checks

Run the frontend's actual assertions with:

```sh
./make bootstrap --until stage0
./make test --name 'generic-list-layout-elements|generic-list-nested-sets|generic-adt-error-payload|nat-case-result-literals'
```

The frontend checks lexing, parsing, resolution and typed HIR lowering,
including error paths. The authored native fixtures check quantified list
elements, canonical nested sets, forwarded nominal error payloads, and
structural `Nat` branch results. The Wisp host contracts additionally cover
wrapped call arguments, application precedence and nested guarded patterns.
These are stage-zero compatibility checks. Self-hosting acceptance requires
an observed compiler executable building its successor from Monad source.

The full `./make bootstrap` command requests stage two. It checks the selected
source roots and their missing imports before building a supplied
`Compiler.Driver.Cli` entry point as stage one. Stage one must compile the
same entry source into stage two. Each compiler must compile two ordinary
text programs whose executables return 42 and 23, and reject an unsupported
type. A zero compiler exit without an executable, an incorrect result, or a
nonterminating canary fails the stage. Stopping explicitly at stage one
does not claim a self-rebuild.

When the CLI entry exists, it is the selected source root and its imports
determine the compilation prerequisites. While it is absent, the text
driver and RuntimeHIR checks provide component diagnostics.

Each run records commands, diagnostics, copied/generated compilers, stage
results, and a source-import inventory under `build/bootstrap/`. The
inventory resolves canonical Builtin paths and records source hashes plus
missing modules with their importers. It is a source inventory, not native
acceptance evidence; implicit compiler dependencies are resolved by the
actual compilation checks.

## Verification doctrine

- No phase is "done" by test-presence alone: the fixture tier it claims to
  replace must run through the new owner WITH the old owner removed from
  that phase's path.
- Deletions use `Migration/` checksums against the C files, exactly like
  the monad-module migrations.
- The `./make test` gate and `ctest` contracts remain the doc's truth; a
  red variance is a blocker for the corresponding `until` clause.

## Status (2026-11-26)

- An experimental stage-one compiler now exists at `Compiler.Driver.Cli`.
  The C compiler builds it from Monad source. It uses the existing textual
  lexer/parser/resolver/lowerer, then `Bootstrap.Text.Assembly` emits Linux
  x86-64 assembly from canonical RuntimeHIR. External `cc` only assembles
  and links. Input compilation does not invoke the C Monad compiler or read
  core sources at runtime. This route does not claim kernel admission or
  verification and does not replace the proof-oriented drivers.
- `./make bootstrap --until stage1` passes real native acceptance: generated
  programs return 42 and 23, and an unsupported type is rejected. Each run
  preserves the stage-one compiler, input programs, `.s` outputs, ELF
  executables, exact subprocess records, and `result.json`. A successful run
  is `build/bootstrap/20261126T054741Z-36899/`.
- The full command reaches stage two and fails honestly: stage one rejects
  `core/Compiler/Driver/Cli.mon` as outside its textual word subset. The
  recorded run is `build/bootstrap/20261126T054656Z-36006/`. There is no
  self-compiled stage-two executable. The first required expansion is the
  source language needed by the implementation: recursive ADTs, lists,
  strings, pattern matching, imports, and effects/FFI. Missing kernel modules
  remain separate from this language implementation gap.
- New host support exposes native argv, checked bounded text-file IO, shell
  execution status, and process exit through `<monad/process.h>`. Bootstrap
  pins the checkout runtime archive for the copied stage-zero compiler so
  it cannot accidentally link an older installed runtime.
- Native execution exposed and fixed three C boundary defects: specialized
  generic string fields retained their runtime box; mathematical `Int` lost
  its nominal ABI; and imported list-append specialization resolved its
  recursive call through an unrelated string-append import. Constructor
  principal schemes are installed in inference as well as code generation.
- The real native contract builds the actual CLI and runs constants,
  nested arithmetic/calls, negative and bitwise expressions, six-register
  calls, quoted paths, detached compilation, error paths, version/usage,
  and the current self-rebuild rejection. It is registered with CTest and
  is separate from mocked build-orchestration contracts.
- Final validation: 38 focused host contracts pass (including the 12 real
  native compiler/runtime tests); 30 selected FFI/type fixtures and seven
  bootstrap ABI fixtures pass. Mark tests and citation validation pass.
  The exact public stage-one command passes again after the final runtime
  build. A preserved additional arithmetic demo compiles with unavailable
  `MONAD_CORE`/`MONAD_BINARY` paths and returns 42; its source, assembly,
  binary hash, and command record are in `arithmetic-demonstration.json`.
- The full `./make test --no-build --fail-fast` attempt reproduces the
  earlier `superset.class_instance_define` failure. Its host phase passes
  `test_run` (28 tests), then fails `test_run_core` (two failures, seven
  errors), including unbalanced compiler test drawers and an installed
  `/usr/local` Primitive module mismatch. See
  `build/bootstrap-visible-main-gate.log`; the full gate is not green.
- This is progress toward milestone 5, not satisfaction of all retirement
  gates. The earlier full repository gate remains unestablished as green;
  its recorded failures are retained in the historical checkpoint below.

## Previous compatibility checkpoint (2026-11-25)

- Milestones 1–5: no complete acceptance gate has passed. The restricted
  textual frontend has native regression coverage, but a complete compiler
  executable and a self-rebuild have not been demonstrated. Source inventory
  and model tests do not establish those milestones.
- Native checkpoint: `Compiler.Test.TextFrontend` passes 20 assertions;
  the four stage-zero fixtures above pass; `Data.Set` passes 46 assertions.
  These checks exercise emitted native code, not just source-shape models.
- `./make bootstrap` is registered in the Python frontend. Its default
  stage-2 request builds stage 0, executes
  `Compiler.Test.TextFrontend`, then performs stage-zero checks of the
  selected text driver and RuntimeHIR backend. Once prerequisites pass,
  the command builds stage one, executes its compiled canaries, and uses
  that compiler to build and test stage two; it no longer stops
  unconditionally before constructing either stage. The recorded current
  run is `build/bootstrap/20261125T102348Z-53301/`: stage 0 passed;
  stage 1 is blocked; stage 2 was not reached. The copied stage-zero binary
  is in that run's `stage0/monad`. The earlier explicit
  `./make bootstrap --until stage0` result is
  `build/bootstrap/20261125T051200Z-72947/result.json`; it reports only
  “stage 0 built and smoke-tested.”
- The selected source-import inventory contains 265 present files and
  four unresolved imports: `Compiler.Bootstrap.Kernel.Compile`, `.Plan`,
  `.Replay`, and `.Source`. Their importers and present-source hashes are
  recorded in `source-inventory.json`. The CLI entry remains absent.
- Native host regressions now cover `/=` guards, registered lowercase
  pattern aliases with nested guards, grouped parameter annotations and
  forwarding aliases. The previous apparent Nat arithmetic error in
  `Audit.mon` came from parsing `/=` as division and assignment. That
  failure is fixed; the backend now reaches `MON-90027` for the hidden
  `Nothing` constructor behind an imported `Builtin.Maybe` pattern alias.
  A local alias with an available target constructor compiles and executes.
- Present-source failures remain distinct from missing inputs. The
  `Bootstrap.Text.Driver` check currently stops at
  `Compiler.Frontend.Kernel.Source:388` because unqualified `_+_` selects
  mathematical Int addition for Nat counts. A direct `RecursorGuard.mon`
  check now passes the former grouped-argument parser failure and reaches
  a dependent-checker occurs/scope error (`MON-00092`) at line 167.
- Validation at this checkpoint: 31 build-command contracts pass;
  82/84 affected Wisp host contracts pass, with the two previously observed
  Vec failures remaining. The four native ABI/Nat fixtures pass again.
  A new parenthesized `/=` fixture also passes, checking equality,
  inequality, ordinary division and unchanged quoted text. The latest
  stage-zero-only run is `build/bootstrap/20261125T102951Z-56692/`.
  The authored reader/Wisp/Agda selection passes 239/253 fixtures, with
  14 failures retained in `build/bootstrap-resume-reader-gate.log`.
  These results do not establish a clean full repository gate. Mark tests
  and source-citation validation pass.
- The full `./make test --no-build --fail-fast` attempt reaches the
  previously recorded `superset.class_instance_define` parse failure after
  four passing fixtures. Its subsequent host-contract phase also fails in
  `test_run_core` (2 failures and 7 errors), including workspace/source
  integration defects. The command exits nonzero; remaining fixture and
  contract suites are not established as passing. Diagnostics are preserved
  in `build/bootstrap-resume-main-gate.log`.
- The selected route also lacks `core/Compiler/Driver/Cli.mon`. More
  fundamentally, `Bootstrap.Text.Driver` requires an existing
  `KernelSourceManifest` and only checks text against its original
  Core-backed declarations. The restricted grammar accepts first-order
  `Signed64` expressions, not the compiler's own recursive data, string,
  list, pattern-matching and module implementation. There is no file-driven
  source-to-executable entry path, so these checks cannot produce stage 1.
  No stage-1 executable or self-compiled stage 2 exists.
- A focused `./make core` attempt initially stopped during global test
  workspace materialization because `Compiler/Test/OptimizeCycle22.mon`
  has an unclosed `:cycle22-optimization:` drawer. The bootstrap smoke uses
  the direct compiler test entry for `TextFrontend.mon` instead; this does
  not establish that the broader core runner is clean.
- This ledger is authoritative for what may and may not be deleted from
  `src/`. Update it in the same commit as each phase landing.
