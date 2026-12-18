# Cycle 26 — Revision-scoped analysis and checked optimization composition

## Abstract

The first four optimization cycles established individual validated transformations.
This cycle treats their composition as a compiler subsystem in its own right.
A complete round is SCCP, value numbering, demand projection and control-flow
normalization. The object driver now iterates rounds under a separate resource
budget, retaining exact source continuity and an explicit stopping reason.
An occurrence-sensitive incidence table is shared by availability analysis and
block fusion; an independent row/cardinality checker supports externally
constructed snapshots. No analysis is implicitly preserved across a revision.

## 1. Research lineage

- LLVM, [New Pass Manager](https://releases.llvm.org/18.1.1/docs/NewPassManager.html):
  analysis lifetimes, invalidation, and conservative preservation.
- MLIR, [GreedyRewriteConfig](https://mlir.llvm.org/doxygen/classmlir_1_1GreedyRewriteConfig.html):
  bounded iterative rewriting and distinguishing convergence from budget exhaustion.
- GCC, [SSA internals](https://gcc.gnu.org/onlinedocs/gcc-7.5.0/gccint/SSA.html):
  explicit maintenance and validation of SSA properties after transformations.

Monad's design is deliberately more conservative than a production mutable
analysis cache. Immutable syntax and explicit structural equality replace
identity-by-address. Per-pass certificates remain independently checked.

## 2. Composition and resource semantics

Write R = G ∘ D ∘ V ∘ C for the partial function defined by a checked round.
The schedule records each component's source and target. Adjacent boundaries
must be structurally identical under the existing RuntimeHIR source comparator.
If each component preserves observations for the admitted input fragment, then
by transitivity the composition preserves observations of the initial source.
This is a conditional semantic argument; the new structural audit does not prove
the underlying pass simulation theorems.

For a current revision F and next revision G, the scheduler tests in order:

1. F = G: `StableRound` (a fixed point of R, not necessarily of every component).
2. G equals a previous nonadjacent revision: `RepeatedRevision`.
3. No further rounds remain: `RoundLimit`.
4. Otherwise, iterate with G as the next original source.

The default object route uses eight complete rounds. Zero is rejected because
it cannot establish even initial admission. The semantic validation fuel is a
separate parameter; an actual validation failure aborts compilation. Budget
exhaustion and recurrence may publish the last individually checked revision,
with the stop reason explicitly retained. No optimality or unbounded convergence
claim follows from this policy. The size policy requires nonincrease in blocks,
instructions, binders and transfer occurrences per round. Equal-sized revisions
can still oscillate, so size alone is not a termination proof. The budget is the
actual termination bound. Future growth-oriented optimization requires its own
policy, rather than silently bypassing this contract.

## 3. Analysis projections

For an analysis A, let p_A(F) describe the observable syntax on which A depends.
An exact equality p_A(F) = p_A(G) permits reuse of a correctly computed result
when A is extensional in that projection. We expose separate projections for
ordered topology (including entry), incidence (including actual edge payloads),
definition layout, and full syntax. These flags do not certify semantic program
equivalence. A branch predicate can change without changing incidence; SCCP
must still be recomputed. A payload change preserves topology but invalidates
incidence. Signature or representation-sensitive analyses must use a suitable
stronger projection. There is no cross-round semantic-analysis cache yet.

The incidence index records each transfer occurrence with source, arm and
complete target vector. It never conflates two arms with the same destination.
GVN builds the index once per solve and shares it among sweeps. CFG fusion builds
it once per proposal search; the index is rebuilt after each accepted edit.
The existing independent validators continue to inspect source syntax, without
consuming this producer-side table. Parallel arms remain inadmissible to the
current predecessor-indexed erasure; preserving occurrence identity here is
preparation for future edge-indexed SSA, not a change in that admission rule.

The external snapshot checker reconstructs each destination's inverse image
from source terminals, checks ordered rows, and compares total cardinality.
Each checked row is a disjoint part of the source occurrence multiset, so exact
row equality plus coverage by cardinality excludes both missing and extra
occurrences. A snapshot may be reused only after this check and exact incidence
preservation. Otherwise it is rebuilt from the new source.

## 4. Complexity and trust boundary

The reference incidence representation is a sorted list of destination rows.
For V blocks and E occurrences, its worst-case construction and independent
verification take O(V E) time on admitted graphs; storage is O(V + E), excluding
shared operand payloads. Row lookup is linear in the number of target rows.
This reduces repeated traversal of all source transfers in producer analyses,
but is not a claim of asymptotically faster whole-program optimization.
The snapshot validation itself can cost as much as building a new index.
Balanced persistent maps, dense index compaction and measured native performance
remain future work. Exact recurrence checks and retaining intermediate sources
consume memory proportional to the bounded schedule history. Each round repeats
native-source admission and the original pass checks rather than caching proofs.

`CheckedSchedule` is a public data constructor, not a proof of correct
transformation. The structural trace checker detects broken links and a forged
stopping condition; the native object's readback recompiles from the original,
compares every ordered stage boundary and the stop reason, and returns rebuilt
rather than claimed evidence. This prevents a claim from becoming authority
merely through its constructor. It does not yet constitute a kernel-checked
end-to-end compiler theorem.

## 5. Phase-ordering regression

In the primary fixture, the entry computes x+7 and passes it to an observable
foreign call. A successor independently computes 7+x and returns it. No result
is transported into that successor, so cross-block GVN has no legal local leader.
The first round fuses the blocks but retains both computations. The second round
can reuse the first result and DCE removes the second. The third unchanged round
establishes stability. This fixture measures a real interaction, not merely
repetition of an already-idempotent pass. The Python model checks every stage's
observation, including the call sequence, for representative machine words.

## 6. Public API and migration

- `optimize-runtime` and `optimize-runtime-pipeline` retain their old DCE-only
  and single-round behavior respectively.
- `optimize-runtime-schedule fuel budget source` exposes a bounded schedule.
- `compile-optimized-runtime` compiles the final scheduled revision by default.
- `optimized-constant-function`, `optimized-value-function`,
  `optimized-demand-function`, and `optimized-live-count` retain their first-round
  diagnostic meaning; `optimized-final-live-count` is new.
- `optimized-function` is the final scheduled function; `optimized-schedule`
  exposes the complete trace. `schedule-observations` derives phase sizes and
  preservation flags on demand.
- The public `OptimizedObjectAccepted` constructor now takes a schedule and a
  native object. No other constructor matches in the supplied tree need updating;
  external positional clients must migrate.
- `Availability` uses an occurrence index internally; its `solve-availability`
  entry point retains its signature.

## 7. Validation and reproducibility

Run from the parent of `Compiler/`:

```sh
for cycle in 22 23 24 25 26; do
    python3 "Compiler/Test/Reference/optimize_cycle${cycle}.py" || exit 1
done
```

All five reference suites passed in the supplied environment. The new suite
covers 75 feedback observations, 1,200 incidence/revision fixtures, 135 exhaustive
synthetic scheduling policies and 600 randomized composition observations.
Synthetic scheduler tests intentionally do not assert semantic preservation of
arbitrary fake edits. The native canary module is `Compiler.Test.OptimizeCycle26`
(15 assertions), including actual object compilation and readback. It is not
executed here: the native `monadc` executable and complete Prelude/Core dependency
closure are not available. Python tests neither parse nor type-check Monad code.

## 8. Next steps

Use the occurrence index to build independently audited dominator and natural
loop analyses. Before introducing LICM, define the speculation-safety contract
and the block-argument interface for preheaders. Replace list-backed indexes with
an efficient implementation only after native profiling and refinement checks.
