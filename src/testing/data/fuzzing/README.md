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
