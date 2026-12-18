# Fuzzing Tests

This directory contains deterministic fuzzing-style tests for compiler behavior.

The first harness, `fuzz_codegen.py`, is a small QuickCheck-style codegen
runner. It loads property files from `tests/fuzzing/properties`, generates
typed Int and Bool programs from type-directed builders, adds typed helper
definitions such as `Int -> Int -> Int` and `Int -> Int -> Bool`, compiles them
with `monad`, runs the resulting binary, and checks stdout against generated
algebraic laws.

The default property set covers stable codegen/type-system paths:
commutativity, associativity, arithmetic identities, inverse laws, typed
identity functions, comparison reflexivity/duality, equality reflexivity, `if`,
`do`, `with`, typed min/max helpers, Bool identity, and negative properties
that intentionally expect `False`. Bool helper functions are named as
predicates with a trailing `?`, matching the compiler rule for Bool-returning
functions. Direct Bool literal generation is intentionally still excluded from
the default generator because it exposed a separate `False` codegen gap.

Each `.fuzz` file is a real test asset. The runner reports the property
inventory first, then prints one row for each generated law with the source
property location, seed, expected/actual value, and microsecond generation
timing. It also prints per-seed compile and run timings. Every diagnostic-like
row starts with `path:line:column:` so Emacs compilation-mode can jump to the
property. Failing runs are copied into `tests/fuzzing/last` for replay.
On failure, the runner also performs a small source-level shrink pass: it first
tries to isolate a one-law counterexample, then tries to find the smallest
failing prefix of the generated law list.

The runner intentionally uses the same terminal style as `tests/run.py`:
shared-width Unicode dividers, aligned clickable locations, PASS/FAIL status,
and colorized durations. The `--no-rich` flag is accepted only for command
compatibility; Rich is not required.

Run it through Make. The Makefile is the front door for repository helper
scripts:

```sh
make fuzzing
```

Useful replay options:

```sh
python3 tests/fuzzing/fuzz_codegen.py --seed 41 --cases 1 --keep
python3 tests/fuzzing/fuzz_codegen.py --properties int_add_commutative,comparison_duality
python3 tests/fuzzing/fuzz_codegen.py --list-properties
python3 tests/fuzzing/fuzz_codegen.py --show-expr
python3 tests/fuzzing/fuzz_codegen.py --no-rich
```

Property file shape:

```text
name: int_add_commutative
section: arithmetic
args: a:Int b:Int
type: Bool
expect: True
description: Addition must be commutative for generated Int expressions.
law: (= (fuzz-add {a} {b}) (fuzz-add {b} {a}))
```

Negative property shape:

```text
name: comparison_lt_self_false
section: negative
args: a:Int
type: Bool
expect: False
description: Strict less-than of an Int expression against itself must be false.
law: (fuzz-lt? {a} {a})
```

## Type-directed synthesis fuzzing

`./make fuzz-synthesis` complements the property corpus with generated programs
that are well typed by construction.  It rotates through four deterministic
profiles:

- `judgment`: synthesizes explicit `Γ ⊢ e : A` proofs from a typed expression grammar;
- `conversion`: synthesizes beta-equivalent terms and asks the ITT/NbE checker for `Γ ⊢ l ≡ r : A`;
- `refinement`: generates inhabited refinement types and exercises the dependent-to-HM bridge through code generation;
- `qtt`: generates only the independently checked QTT common fragment (`with`, `begin`, variables, literals, and direct integer lambdas), requires `verdict: VERIFIED`, then executes the program and compares stdout with the construction-time value oracle.

The synthesis runner is also a first-class terminal interface.  By default every
case prints its profile and deterministic seed, then a bordered `generated.mon`
block containing the exact generated Monad source in bright white, followed by
compact `check`, `compile`, `run`, oracle, and QTT-verification timings.  The
final results panel aggregates pass rates by semantic profile and campaign
throughput.  It inherits `./make` color, width, and Unicode/ASCII policy, so
`./make --no-color` and `./make --glyphs ascii` remain clean for logs and CI.

Examples:

```sh
./make fuzz-synthesis
./make fuzz-synthesis --seed 41 --cases 100 --depth 6
./make fuzz-synthesis --profiles qtt,conversion --fail-fast -v
./make fuzz-synthesis --source failures   # full source only for counterexamples
./make fuzz-synthesis --no-source         # compact campaign view
```

Failures are deterministic and are written under
`build/test/synthesis-fuzz/last/` with source, expected output, metadata, and
phase logs.  `--depth` is a synthesis-fuel bound: branching constructors split
remaining fuel, so generated tree size grows linearly rather than exponentially.
Shrinking regenerates smaller candidates through the same typed constructor and
keeps only reductions that fail in the same compiler phase, so a reduced
reproducer never becomes invalid syntax merely to get smaller.

## Host C compiler differential fuzzing

`./make fuzz-csmith` is a separate Csmith integration for differential testing
the native C/C++ toolchain. Csmith generates C by default; `--lang-cpp` selects
the C++ compiler frontend. The runner compiles and executes each case with a
subject compiler and a reference compiler, then compares stdout and exit
status. It does not fuzz Monad's `.mon` frontend. The subject
defaults to `$CC` (then `cc`), and the reference defaults to `clang`.
The optional command requires the Csmith executable, its `csmith.h` runtime
header, and two compatible C compilers; the Monad-source fuzzers do not depend
on Csmith.

```sh
./make fuzz-csmith --cases 1000 --seed 500 --jobs 4 --timeout 30
./make fuzz-csmith --compiler clang --reference gcc --cases 200
./make fuzz-csmith --csmith-arg=--no-pointers --csmith-arg=--max-funcs --csmith-arg=4
./make fuzz-csmith --keep --json build/test/csmith/report.json
./make fuzz-csmith --csmith-help all
./make fuzz-csmith --baseline build/test/csmith/cache/previous.json
```

Cases use consecutive seeds, making each failure directly reproducible. The
runner discovers `csmith.h` from the common Csmith install locations or accepts
`--csmith-include DIR`; missing Csmith, compiler, or header prerequisites fail
before the campaign with an actionable message. Each generator, compiler, and
program execution has its own `--timeout` bound. Use `-j/--jobs` to bound
concurrent cases; the command inherits `./make`'s CPU/RAM-aware job count unless
overridden.

Non-passing cases are retained by default under a unique directory in
`build/test/csmith/`, including the generated source, exact arguments, process
status, stdout/stderr logs, source hash, and tool/version metadata. A one-sided
compile failure is a compiler-acceptance mismatch; different stdout or exit
status from completed runs is an output mismatch. A one-sided execution
timeout is reported separately as a possible performance/non-termination
divergence because the output oracle did not complete. If both compilers fail
to compile or both executions time out, the case is inconclusive; Csmith
programs can contain infinite loops. `--keep` additionally retains passing
cases and their binaries. `--json PATH` exports a versioned campaign report for
automation. `-v` or `--verbose` prints exact subprocess commands, per-phase
timing/status, and failed-process diagnostics.

Every Csmith generation option supported by the installed executable can be
passed with repeatable `--csmith-arg=ARG`; inspect `csmith --help` and advanced
`csmith -hh` through `./make fuzz-csmith --csmith-help all`. The campaign reserves Csmith's
seed and output arguments so that each input remains reproducible and isolated.
Generated split-file sources are collected from each per-seed workspace and
compiled together. `--nomain` switches to compile-only comparisons.
`--lang-cpp` with optional `--cpp11` selects GNU++17 parsing; Csmith C++ output
may rely on compiler extensions, so differences are candidates rather than
proof of a standard violation. Csmith options that enable undefined behavior
are called out because they invalidate the default defined-behavior assumption.
Standalone Csmith delta/reduction commands shown in `-hh` require an input
program and their own reduction predicate; they are not generation inputs to
this differential campaign, and are rejected with a direct diagnostic.

Campaign reports are cached by default in
`build/test/csmith/cache/latest.json` and `previous.json`. The next run compares
only overlapping seeds with the same complete generated-source hash. Reports
show output fixes/regressions, timeout resolutions/performance regressions,
resolved inconclusive cases, changed inputs, and coverage shifts. If the
configuration or outcome-model fingerprint differs, transitions remain
visible but are explicitly not attributed to a compiler-only change. Compiler
versions are recorded separately so compiler upgrades can be evaluated. Use
`--cache-dir DIR` to relocate the cache or `--no-cache` to disable it;
`--baseline PATH` selects an explicit comparison report.

See
`./make help fuzz-csmith` for the complete interface and the
[Csmith project documentation](https://github.com/csmith-project/csmith/blob/master/README.md)
for generator behavior and the differential-testing rationale.
