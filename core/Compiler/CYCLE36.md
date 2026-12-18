# Cycle 36 — executable feedback, a real-world CLI, and growing regression coverage

## Release scope

This cycle changes the **host-facing engineering boundary**, not the Monad
language or the verified optimizer. It takes the existing
`Compiler.Driver.Cli` stage-one executable and makes it straightforward to
compile ordinary word programs safely, execute the produced ELF, measure
end-to-end compilation time, check the full returned word, preserve failures,
and run an expanding deterministic differential workload.

The native executable must be built by the actual Monad stage-zero host.
There is no alternative Python implementation of Monad and no C port of the
compiler in this cycle. The Python files are host/test tooling, which the
C-retirement ledger explicitly permits to remain separate from the compiler.

## Source-based assessment and influences

The supplied Compiler has 378 Monad source files (110,816 lines), with separate
IR, SSA, liveness, allocation, x86-64, ELF64 and proof/verification owners.
The existing experimental text-to-assembly route is substantial: it resolves
closed, typed Signed64 text, lowers to RuntimeHIR, emits stack-framed System V
x86-64 functions and writes assembly that the system C driver only assembles
and links. It is not yet a full self-hosting compiler. The proof-oriented
object routes and this experimental assembly route are distinct.

The supplied Nytrix backend has 131 C and 46 header files. The following
specific implementation mechanisms informed this cycle:

* `backend/passes/verify/differential.c`: bounded seeded scalar expression
  generation, nontrapping arithmetic, and distinct semantic, structural and
  harness failure results.
* `backend/lower/machine.c` (mixed dump presentation): terminal detection,
  `NO_COLOR`, `FORCE_COLOR`, and `CLICOLOR_FORCE` precedence.
* `backend/core/report.c`: machine-readable backend diagnostics rather than
  relying on terminal output as a database.
* `backend/passes/pipeline.c` and `backend/passes/advanced.c`: explicit
  verification/rollback controls, bounded work, and structural fingerprints
  for progress. The test corpus is content-addressed; no Nytrix optimizer
  code or ABI has been transplanted.

The backend upload contains implementation source, not a standalone
buildable library: public headers such as `nyr/ir.h`, `nytrix/nytrix.h`,
`base/*`, language-side dependencies, and the enclosing build system
are missing. No binary-level or ABI compatibility with Nytrix is claimed.
A direct backend bridge would require the public IR headers, build inputs,
and an agreed representation/FFI contract. Copying an incompatible emitter
would bypass the existing Monad admission boundaries.

## 1. Compile with the actual stage-one CLI

The historical C-retirement ledger records a stage-one bootstrap procedure:

```sh
./make bootstrap --until stage1
```

Use the stage-one CLI executable from your actual bootstrap output, not the
stage-zero compiler itself. From the directory containing `Compiler/`:

```sh
export MONAD_BOOTSTRAP=/absolute/path/to/actual/stage-one-monadc
cat > hello.mon <<'EOF'
module Example where
main : Signed64
main = add(19, 23)
EOF
python3 Compiler/Driver/compile.py hello.mon -o hello
./hello
echo "$?"                  # expected 42
python3 Compiler/Driver/compile.py hello.mon -S -o hello.s
```

`compile.py` invokes the existing executable's documented
`SOURCE.mon -o EXECUTABLE` command, with no implicit shell. It snapshots the
closed textual input in a temporary directory, validates the ELF class,
endianness, architecture and executable permissions, and publishes only a
successful artifact by same-filesystem atomic replacement. A failed
compilation cannot overwrite the previous executable; source/output alias
checks cover same paths, symlinks and existing hard links. The caller must
explicitly choose the destination. Direct invocation of the old CLI remains
unchanged. The wrapper's `-S` option publishes the existing assembly sidecar;
the underlying stage-one CLI still assembles and links first.

The console has a progress line, timed completion, byte size, colored
status, `--ui plain`, and redirected-output behavior. All presentation goes
to stderr. No curses dependency, graphical terminal requirement, or false
compiler progress percentage is introduced: the compile bar represents
whole orchestration stages, not internal compiler passes.

## 2. Run the entire native acceptance lane

```sh
python3 Compiler/Test/Integration/native.py \
    --compiler "$MONAD_BOOTSTRAP" --require-native --grow \
    --count 32 --timeout 15 --json /tmp/monad-native.json
```

Or combine it with the existing validation runner:

```sh
python3 Compiler/Test/Integration/check.py \
    --bootstrap-compiler "$MONAD_BOOTSTRAP" --require-bootstrap --grow \
    --generated 128 --json /tmp/monad-validation.json
```

These are Linux x86-64 commands with a GNU-compatible `cc` driver. The
existing `--check-command`, `--eval-command` and `--require-native` options
of **check.py** retain their separate native typechecking/Boolean-law meaning.
`--require-bootstrap` specifically requires the real ELF acceptance lane.
Without a configured bootstrap binary that lane is BLOCKED, never PASS.
The new standalone native runner defaults to 104 fixed cases (90 positive
and 14 negative) plus 32 seeded generated programs. Positive examples cover
every supported binary operation, copy, negation, signed limits, wraparound,
nested calls, forward declarations, comments, and arities zero through six.
Generated expressions are bounded and use no division, external calls or
unbounded recursion.

Each positive case must satisfy all of the following:

1. Real stage-one compilation exits zero in a fresh directory.
2. The output is an executable ELF64 little-endian x86-64 image.
3. Running that binary returns the expected low-byte exit status and writes
   nothing to stdout or stderr.
4. The compiler's fresh `OUTPUT.s` is linked with an independent entry
   point which calls `monad_main`, writes exactly eight little-endian
   bytes using the Linux syscall interface, and exits zero.
5. The complete word agrees with the independent modular arithmetic
   oracle, including high bits invisible in the process exit status.

The probe reuses the already-produced assembly rather than regenerating the
program. It has a different linker entry point and appends its own text
section, without rewriting the emitted function. This checks full-word
semantics of that emitted assembly, and the original ELF itself separately;
it is not proof that arbitrary assembly sidecars and binaries are identical.
The negative contract requires documented exit code 2 with neither output
ELF nor assembly: a crash, timeout, or assembler failure after an assembly
file was written does not count as a successful frontend rejection.

The report captures compiler binary SHA-256, seed, expected observations,
actual word, ELF and assembly sizes, subprocess argv, exit status, raw
stdout bytes, diagnostics, per-command timings and successful compile-time
median/min/max including assembly/link overhead. Compile time includes
process startup. It is not a measurement of the optimizer alone.

## 3. Closing the regression feedback loop

`--grow` preserves the next seed under the configured corpus directory
(default `.compiler-state/corpus/`). A completed native run advances the seed
after any failures have already been saved. A blocked or interrupted run
does not advance it. The manually selected initial seed is 360036.
Without `--grow`, selecting `--seed` replays exactly the generated seed
family. With `--grow`, the existing state takes priority over that initial
seed; use a different `--corpus` for independent campaigns.

Each failed case is saved under a SHA-256 key derived from its exact source
and expected observation, with the original failure record. Repeated
failures do not replace the first observation. All stored cases replay on
future runs, even if a different seed or count was chosen. Malformed corpus
files fail closed. Only corpus and seed state change automatically, not
compiler source or expected results. One runner should own a given
campaign directory; concurrent runs may repeat a seed. Commit selected
regressions to your own project only after reviewing their source and
expectation. The runner is not a sandbox: use a trusted compiler binary
and a trusted corpus. Process-group deadlines limit normal hung child
processes but are not an OS isolation guarantee.

This is a self-growing **test system**, not a self-modifying compiler.
It does not fabricate a new optimizer from failures, automatically
minimize test expressions, or replace the genuine stage-one/stage-two gate.

## 4. Inherited source-distribution blockers and measured validation

The actual uploaded snapshot differs from the Cycle 35 narrative. The
unmodified baseline was validated separately and reported:

* 21 focused module roots passed, 3 blocked;
* 12 reference suites passed, 2 failed because files are absent;
* 24 native checks and 258 Bool evaluations blocked (no native host).

The three missing focused roots are `Compiler.Driver.StrengthRuntime`,
`Compiler.Test.OptimizeCycle32` and `Compiler.Test.OptimizeCycle33`.
The corresponding reference Python suites for Cycles 32 and 33 are also
absent. There are 25 distinct unresolved internal import targets across
the tree. None are hidden or replaced by speculative stubs.

Cycle 36 fixes a static inventory bug: the actual CLI uses a bare
`module Compiler.Driver.Cli` declaration, which the previous regex
misclassified. The root is now included in the focused inventory. It has
13 internally resolved module files and 12 unresolved external imports.
This is only path-level closure, not native typechecking.

The final full configured validation has 22 passing roots, 3 blocked roots;
13 passing reference suites, 2 failed absent suites; 25 native check
obligations and 258 laws blocked. The full command returns nonzero because
the inherited artifacts are absent. The new Cycle 36 host contract suite
passes independently:

```sh
python3 -B Compiler/Test/Reference/optimize_cycle36.py
```

It exercises 12 explicit process/ELF contracts using a **synthetic test
adapter**, not a Monad compiler. GNU cc actually assembles/links and Linux
actually runs the resulting fixture executables. In particular a wrong
64-bit value with the same low byte is detected, malformed/absent output is
rejected, negative rejection cannot be faked by an assembler failure, and
timeout handling is exercised. Additional assertions cover deterministic
seed generation, corpus deduplication and seed advancement, source alias
protection, atomic artifact publication and preservation of old output after
failure, and plain/live console behavior.

Native Monad executable acceptance was explicitly run with the strict gate
and was BLOCKED (no stage-one executable in either uploaded archive).
No native compiler timing, verified optimizer execution, or self-rebuild
is claimed. Historical stage-one observations in the retirement ledger
were not independently rerun. A real user-host run is the next required
engineering checkpoint.

## Delta contract

The archive is rooted at `Compiler/`, contains only added and modified
files relative to the supplied `Compiler.tar(3).gz`, and contains no
backend sources, generated binaries, persistent fuzz state or Python
bytecode. No previous compiler source, proof, or test is deleted.

Next cycle: use the **real** native report and retained regressions to
correct observed compiler failures, then expose optimization-phase
observations and compare baseline versus optimized native artifacts.
Do not start a new IR family or expand the proof catalogue merely to
avoid an unpassed executable gate.
