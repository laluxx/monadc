# Cycle 28 — Typed edge factoring and canonical loop boundaries

## Abstract

This cycle separates reducing transformations from preparatory graph
expansion. A common typed edge-factoring operation establishes the
preheaders, single-latch boundaries and dedicated exits required by future
loop transformations. Its producer and checker are separate; readiness
also has a separate source-syntax recognizer. A new optional driver
composes reduction, preparation and native lowering without invalidating
new loop boundaries by immediately rerunning CFG reduction.

## 1. Research lineage

* LLVM, [Loop Terminology and Canonical Forms](https://llvm.org/docs/LoopTerminology.html):
  the three Loop Simplify conditions and the distinction from LCSSA.
* LLVM, [LoopSimplify implementation](https://llvm.org/doxygen/LoopSimplify_8cpp_source.html):
  factoring incoming families to establish preheaders and dedicated exits.
* MLIR, [Language Reference](https://mlir.llvm.org/docs/LangRef/):
  block arguments and parallel transfer semantics.
* CompCert, [Tunneling correctness proof](https://github.com/AbsInt/CompCert/blob/master/backend/Tunnelingproof.v):
  the earlier Cycle 25 simulation perspective, here applied in the reverse
  direction to the introduction of silent transitions.

The algorithms are deliberately conservative adaptations to RuntimeHIR.
No LLVM implementation is copied, and no full LLVM LoopSimplify or LCSSA
feature parity is claimed.

## 2. Edge factoring

Let `t` have telescope `(x_i : T_i)`. A nonempty selected family of
predecessors into `t` is redirected to a new block `a(y_i : T_i)`.
Each original incoming argument vector is unchanged. The new block
contains no instructions and jumps to `t(y_1,...,y_n)`.

For an original transfer from environment sigma, `rho(x_i) = eval(sigma,v_i)`.
The candidate establishes `tau(y_i) = eval(sigma,v_i)`, then
`rho'(x_i) = tau(y_i)`. Thus the original and candidate destination
valuations agree slotwise. The candidate needs at most two transfers
for every original transfer, and the extra transfer cannot indefinitely
stutter because its target is an original block. Returns, traps and
ordered foreign-call observations are preserved under the admitted
word semantics, provided resource/step counting is not itself observable.
This is an informal simulation argument, not a kernel-checked proof.

`FactorAudit` checks source and candidate admission, exact original
block prefix, argument payloads, selectors, unique fresh identities,
the heterogeneous type telescope, and the adapter's empty body and
identity jump. It does not invoke `Factor`. The standalone structural
relation assumes the original admitted graph; `verify-factor` is the
public semantic gate. The current IR rejects two branch arms entering
the same destination, so predecessor labels suffice for the selected
family. Future parallel-edge SSA must use occurrence identities.

## 3. Loop preparation

For each audited natural loop `(h,B)`, establish:

* one incoming occurrence to `h` from outside `B`, originating in a
  block with one outgoing occurrence;
* one incoming occurrence to `h` from inside `B`;
* each destination outside `B` reached from `B` has no incoming edge
  from outside `B`.

The planner chooses an innermost outstanding region by cardinality,
then entry, recurrence, or exit, in that order. It factors the exact
incoming family for the chosen boundary. The new adapter can change
membership in containing loops; the forest is recomputed and audited
after every edit. `Analysis.Loop.Canonical` counts occurrences directly
from syntax, independently of the indexed planner, before accepting
readiness. A forest captured for the old control shape is not reused.
The preparation refuses irreducible graphs and entry-header loops;
it does not claim that these graphs have no loops.

The preparatory driver is opt-in. `prepare-loops fuel budget source`
works on admitted typed source and returns a history plus one of Ready,
Limit, EntryUnsupported or Irreducible. `prepare-runtime fuel rounds
budget source` first runs the reducing schedule, and only publishes a
Ready preparation. `compile-prepared-runtime` uses the existing native
backend on that final representation. `readback-prepared-runtime`
reconstructs both stages and checks the claimed native artifact with
existing object readback. The ordinary optimized driver is unchanged.

## 4. Resource contract and complexity

Every accepted factor edit adds exactly one block and a number of
binders equal to the destination arity. It redirects a nonempty family
of transfers and adds one forwarding occurrence. Therefore with budget
`k`, block and edge counts grow by at most `k`. The number of binders
can grow by the sum of adapter arities. No global descent of the number
of nested-loop defects is claimed: the budget bounds the algorithm,
and readiness is independently observed rather than inferred from
budget exhaustion. The list-backed construction scans the inventory;
selector membership and independent verification can be quadratic.
Repeated dominance/loop auditing dominates cost for large functions.
This is a reference implementation, not a compile-time performance claim.

## 5. Validation and known boundaries

Run the reference suite with

    python3 Compiler/Test/Reference/optimize_cycle28.py

Results: 576 terminating observations (including argument permutation
and ordered calls), 1,000 random reachable graphs, 9 forged edits
rejected, 64 exact silent-cycle checks, and 16 nested-loop observations.
Random graph outcomes: 275 ready, 333 irreducible, 392 entry-header,
0 budget limited at 24 edits. The fixture separately exercises budgets
0, 1 and 2, and exact stability at 3. The nested fixture verifies that
an inner exit adapter belongs to the outer natural loop and compares
exact deterministic outcomes for all 16 parameter assignments. The
Cycle 22–27 reference suites were rerun successfully.

Native canaries: `Compiler.Test.OptimizeCycle28` (13 assertions).
The available source archive does not contain a complete native Monad
bootstrap toolchain and dependency closure. No Monad source was
natively type-checked or executed. Python tests exercise the independent
reference models, not the actual implementation. The existing 27
unresolved internal imports are not repaired by this cycle.

No LCSSA repair, loop rotation, irreducible structurization, entry-header
rewriting, speculation analysis or loop code motion is implemented here.
Do not run the reducing optimizer again between preparation and a
consumer requiring canonical boundaries. Native execution and profiling
remain outstanding validation tasks.

## 6. Apply

Extract `Compiler-cycle28-delta.tar.gz` over the Cycle 27 baseline.
Only added files are included; no deletions or replacements are required.
