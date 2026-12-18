# Cycle 34 — Strict relevance, private telescopes and the kernel optimization boundary

## Abstract

This cycle closes the five-cycle Agda-inspired roadmap with two connected
functional compilation improvements. An independently checked strengthening pass
for the existing nonescaping ANF closure language removes dead total code-body
computations and restricts private capture and argument telescopes. A separate
source-only kernel admission boundary is shared by the existing nonoptimizing
kernel driver and a new optimizing driver. Neither change introduces a new IR,
heap representation, or invented semantics for arbitrary dependent terms.

## Research lineage

The supplied Agda tree is the primary source. In `Agda/Compiler/Treeless/Unused.hs`,
`computeUnused` saturates argument usage through calls, and `stripUnusedArguments`
constructs a substitution that removes unused binders. `Agda/Compiler/Treeless/Erase.hs`
explicitly distinguishes eager and lazy evaluation: its comment about issue #3380
explains why an erased lambda cannot always be erased wholesale. In
`Agda/Compiler/Treeless/Subst.hs`, substitution under a binder is explicit; its
case transformation accounts for whether the introduced let must be strict.
`Agda/Syntax/Treeless.hs` supplies a small observation vocabulary instead of
requiring each client to reconstruct syntax views.

Monad's `ClosureCode` contains a straight-line ANF body with primitive operations
and foreign calls but no recursive invocation of other closure code. Consequently,
a backward scan replaces Agda's recursive usage saturation in this fragment.
The caller remains strict, and atom restriction is not the removal of argument
evaluation. A future recursive functional IR will need interprocedural fixed-point
analysis and a separate evaluation-safety model. This work is not a port of Agda's
irrelevance checker, nor an implementation of its complete Treeless language.

## 1. Body demand

Let a body be a sequence of immutable definitions `i1,...,in`, with return atom
`r`. A demand state is a pair of sets `(P,L)` of formal and local names, not one
set of numeric identifiers. Initialize the state with `r`. Traverse instructions
in reverse order. Retain an instruction if its local result is demanded or the
instruction is not in the established total-word removal fragment. Add the
retained instruction's operands to the demand sets. Otherwise discard it.

The lexical admission rules ensure that every local operand is defined earlier
and that local identities are unique. Thus a reverse traversal suffices to close
all dependencies: no backedge or recursive call-graph fixed point is required.
The stored set can include already visited local definitions without influencing
retention of any earlier instruction, because identities cannot be rebound.

Foreign calls are always retained. Unknown, trapping, or allocating primitives
are not treated as removable simply because the result is unused. The shared
`removable-word?` contract in `Analysis/Demand/Graph.mon` remains the owner of the
supported total-word fragment. Its semantic soundness is an existing obligation,
not a new kernel theorem established by this cycle. Quotient is not admitted by
the current RuntimeHIR word validator; the Python reference deliberately models
it as an additional potentially trapping primitive to challenge the safety rule.

## 2. Strengthening a positional telescope

Write a code declaration's formals as `C ++ A`, where captures `C` are supplied
at construction and arguments `A` at invocation. The nominal namespaces of
formals and local bindings are distinct. Restrict each telescope to the formals
in the body's demand set. The same Boolean mask acts on the corresponding
actual vector. A length mismatch is rejection, even when the unmatched slots
would otherwise be discarded.

For an original environment `rho`, the restricted environment `rho'` satisfies
`rho'(p) = rho(p)` at every retained formal. Since the actuals are atoms denoting
already evaluated immutable values, restriction introduces no new evaluation.
It neither reorders nor removes any caller instruction, including a foreign call
that produced an actual whose formal is no longer demanded. It also preserves
all invocation events and closure label resolution. Exported and foreign ABI
signatures are unchanged; only private code telescopes shrink.

The original conversion helper `bind-code-parameters` formerly returned an empty
suffix on arity mismatch. Its result is now `Maybe (List FormalActual)`; the
conversion refuses mismatched capture or argument lengths before expanding a
body. Existing internal callers have been updated. External clients of this
helper must handle `Nothing`. Its successful substitution remains simultaneous:
a caller parameter with the same numeral as a formal is not substituted twice.

## 3. Independent restriction audit

The audit imports neither `Usage.Demand` nor `Usage.Projection`. It compares the
actual original and candidate code, rather than trusting a demand set or mask.
It accepts conservative nonminimal restrictions, including the identity.

* Both programs undergo complete lexical and representation admission before
  any transformation can be accepted.
* Each candidate code body is an ordered subsequence of the original. All omitted
  instructions satisfy the shared total-word omission predicate.
* Each candidate formal telescope is an ordered, type-preserving subsequence.
* Each retained actual must match the corresponding original slot, recovered by
  a simultaneous traversal of original formal and actual lists.
* All caller instructions remain identical, construction and invocation events
  remain in lockstep, and the original code label determines invocation masks.
* Return atoms, code and closure identities, exported and foreign interfaces
  remain identical.

Fresh admission of the candidate implies retained definitions cannot reference
removed formals or local definitions. Induct over retained body instructions:
equal retained input values yield equal result values and equal ordered external
events, while omitted total computations introduce no observation. Induct over
the caller sequence: the capture relation is established at construction and
reestablished at each invocation. This preserves returned values, ordered calls
and trapping or nonreturning behavior under the shared semantic contract.
The proof is a mathematical argument, not a checked Monad proof term.

The audit is intentionally more permissive than the producer. It proves a
restriction relation rather than reproducing a particular optimization strategy.
In particular, a new demand solver can replace the backward scan without changing
the public acceptance criterion.

## 4. Driver composition

`Compiler.Driver.UsageRuntime.compile-usage-runtime` performs original admission,
projection, independent audit, and the existing `compile-closure-object`. The
latter runs the first-order/BVI/Data representation route and the existing checked
runtime expansion/optimizer. The object records original and projected closures.
`readback-usage-runtime` rechecks the original identity, projection relation and
existing downstream readback against the exact projected source. This is an
opt-in path; the historical closure driver API and artifact are unchanged.
The `ClosureSize` diagnostic counts private definition slots and body instructions,
not dynamic argument traffic, native bytes, or measured speedups.

## 5. Kernel admission and checked optimization

The existing `Frontend/Kernel/Driver.mon` already performs representation checking
followed by replay of the original raw kernel program, including literal and type
goals. Extract that common gate into `admit-kernel-source`. Its returned
`AdmittedKernelSource` is indexed by the original signature/context and retains
both the replay evidence and the conditional representation witness. Its public
constructor is not an admission capability.

The historical `compile-kernel-source` now calls the common gate and compiles the
represented runtime function exactly as before. `Driver.KernelOptimized` adds
`compile-kernel-optimized` and `readback-kernel-optimized`. Both start from the raw
signature, context, requests, world and original source. The latter accepts a
backend claim, not a claimed kernel ledger: it creates fresh kernel evidence and
checks the backend against the admitted pre-optimization runtime source. Failure
at any gate produces no object through these entry points.

The new route does NOT derive a runtime program from an arbitrary `Term n`.
`SourceFunction n` already supplies runtime operations, explicit relevance and
Core anchors; the `RepresentationWorld` supplies conditional primitive semantics.
All original source goals remain mandatory, even for computations removed by the
optimizer. Core evaluation refinement, general dependent function application,
recursive lowering, heap closures and proof irrelevance inference are outstanding.
The closure usage and kernel routes are separate clients of RuntimeHIR; they are
not an end-to-end dependent-closure translation.

## 6. Complexity and implementation quality

The backward slice is a single traversal of the body plus operand-set insertions.
With the current canonical list-backed sets the worst case is quadratic in the
number of definitions/operands. Exact slot projection is linear in the telescope
length. Code and closure label resolution use linear inventories. The independent
audit uses linear subsequence comparisons (excluding identifier/word comparison
cost), plus original and candidate scope checks and label lookups. Persistent
finite maps from Cycle 33 are a possible improvement for the latter, but should
not be forced into the API without native measurements.

The new code documents declarations and fields locally, follows two blank lines
between functions, uses narrow named records and exact positional operations,
and reuses the existing operation, runtime type, and scope owners. No new
competing representation or evaluation-strategy enum was introduced.

## 7. Validation

Run from the parent of `Compiler/`:

```sh
python3 Compiler/Test/Reference/optimize_cycle34.py
for cycle in {22..33}; do
    python3 "Compiler/Test/Reference/optimize_cycle${cycle}.py" || exit 1
done
```

The new reference suite passed 3,769 cases: 511 exact positional projections,
1,250 strict trace/trap observations, 2,000 randomized multi-code observations,
and eight adversarial candidate/original-admission cases. It compares the
backward producer with an independent index-selection checker and an interpreter
for a single-representation strict word subset. It checks idempotence and ordered
external observations. The preceding twelve reference suites passed unchanged.
These tests execute no Monad source. The native Boolean canaries in
`Compiler.Test.OptimizeCycle34` cover closure admission, scope, projection,
call preservation, arity errors, object readback and rejection of unbound Core
globals. They are not executed in this environment. The full native toolchain and
external Core/Prelude dependencies are not present, and the archive's existing
unresolved internal imports remain a separate integration blocker.

No native performance, verified end-to-end semantics or successful self-hosting
claim follows from these results.

## 8. Migration

Apply the delta after Cycle 33, with `tar -xzf Compiler-cycle34-delta.tar.gz`.
No deletions. Existing driver entry points and artifact constructors remain
unchanged. The only intentional helper-level API change is the stricter
`bind-code-parameters` result, plus the additional `ClosureArityMismatch` case.
The new optional entry points are `compile-usage-runtime` and
`compile-kernel-optimized` in their respective driver modules.

## 9. Next priorities

The five-cycle roadmap is complete at the source-implementation level, not the
native validation level. The next tranche should prioritize an actual kernel
and bootstrap build, close missing dependency edges, and make a native positive
kernel-to-optimized-object fixture executable. Then develop checked functional
substitution and call-graph usage analysis for the existing recursive IR, and
replace public Boolean assumptions with constructive representation evidence
where the kernel supports it. Improving the front-to-back execution connection
is more valuable now than another large sequence of isolated optimizer passes.
