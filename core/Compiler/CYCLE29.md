# Cycle 29 — Loop-invariant code motion in lexical SSA

## Abstract

Cycle 28 established canonical natural-loop boundaries. Cycle 29 uses
those boundaries to move total word computations from a loop header to its
preheader. Unlike conventional globally scoped SSA, RuntimeHIR requires
all cross-block locals to be conveyed through typed block arguments. The
transformation therefore moves a primitive and explicitly threads its result
through the loop, preserving the old result identity as a header parameter.
A separate checker validates inductive operand-transport certificates and
compares original and candidate syntax without invoking the motion producer.

## Research lineage

- LLVM, `LICM.cpp`: https://llvm.org/doxygen/LICM_8cpp_source.html
  Separates legality of moving an instruction from unconditional execution
  safety; uses a loop preheader as a destination. LLVM also reasons about
  memory, aliasing and must-execute properties, which are outside this slice.
- MLIR, `LoopInvariantCodeMotionUtils.cpp`:
  https://mlir.llvm.org/doxygen/LoopInvariantCodeMotionUtils_8cpp_source.html
  Motivates an interface-driven, explicit treatment of operation invariance.
- LLVM loop terminology: https://llvm.org/docs/LoopTerminology.html
  Supplies the preheader and canonical-boundary terminology used here.

The algorithms in this cycle are adapted to RuntimeHIR's lexical scope;
they are not ports of LLVM's memory LICM or MLIR's region motion.

## 1. The transport invariant

Let H be a natural-loop header, P its unique external predecessor, and L
its member set. The edge P -> H binds header parameter x to preheader
actual a. For one operand, construct a finite set S of local names such that:

1. S contains x, and every member is a parameter of a block in L.
2. x is the only header parameter in S.
3. On every internal edge u -> v, every slot in S at v receives a local
   belonging to S at u.

Then at every visit to a block in L, all its selected parameters equal
`eval_P(a)` for the current loop activation. Proof: at external entry this
holds by positional binding; internal transfers preserve it by condition
3. Canonical single-entry shape excludes another initialization path.
The result may vary between different activations of a nested loop.

The producer starts with x and closes backward over internal edge actuals.
It rejects instruction results, different header slots, and nonlocal
actuals on recurrence edges. This is deliberately incomplete: a recurrence
that recomputes an equal value is not necessarily discovered. An accepted
support need not be minimal. The checker scans original source terminals
for every selected slot and validates the induction, independently of the
producer's index and worklist.

With P_b distinct binders and E transfer occurrences, the worklist performs
at most 1 + P_b E pops: each newly processed name contributes at most E
obligations. The producer uses a finite bound calculated from the source.
List-based owner and index lookups add substantial overhead; no linear-time
complexity or performance claim is made.

## 2. Speculation and lexical reconstruction

Let r = op(args) be a header primitive. It is eligible only if each operand
has an invariant representative at P and op is in the existing total-word
removal contract. Copy is excluded as a profitability policy. Foreign calls,
quotient, object operations and memory accesses are not eligible.

The candidate appends r' = op(args_P) to P's instruction sequence, removes
r's original instruction, and adds a final parameter to every member block.
At H that parameter has the original identity r. At other members it has a
fresh identity. The external entry supplies r'; internal edges supply the
local transport parameter. Every original exit vector remains unchanged.
No original use needs rewriting, since the old identity remains available
in the same lexical block. Both sides undergo fresh typed erasure admission.

Under the existing total, deterministic word semantics the early evaluation
is silent. It does not change any call sequence, even if a preceding call at
the original site never returns. Each original block visit corresponds to
exactly one candidate block visit. The target extends the original valuation
with a conserved result, and the original instruction's result is recovered
by evaluating the same primitive at the same operands. Induction over block
visits and instruction order gives the intended simulation. This includes
return, trap and divergence observations, subject to the admitted semantics.
This is a proof sketch; no kernel-checked simulation theorem is delivered.

## 3. Composition and analysis lifetimes

`move-loop-words fuel budget source` admits a prepared canonical source,
constructs a certified forest, and repeatedly audits one proposed hoist.
Control shape is unchanged, so the dominance and forest witness can be
reanchored using `refresh-loops`. Incidence and definition layout do change;
new operand certificates are constructed at each revision.

`MotionStable` describes the absence of a proposal in the conservative
header-only search. `MotionLimit` describes a remaining proposal after the
budget is exhausted. Both retain only individually checked edits.
Readback consumes the actual edit history, checks every relation, and checks
the final source and stop policy. It does not trust a public history
constructor. The stop check uses the search algorithm; this is not an
independent completeness proof.

`Compiler.Driver.InvariantRuntime` is a separate opt-in route. It composes
reducing optimization, canonical loop preparation, invariant motion and
native object emission. Readback reconstructs preparation, validates the
claimed motion history, and checks the actual native object. Ordinary
optimized-runtime and prepared-runtime APIs remain unchanged.

## 4. Cost and limitations

Each hoist preserves the total instruction inventory and CFG shape, but adds
one formal per loop member and one actual per internal edge and the external
entry. For n visits to the header the moved primitive executes once instead
of n times, assuming the primitive would execute on each visit. This does
not establish machine-level speedup: transport, register pressure and spill
costs can dominate. The first implementation does not have a target cost
model, sparse transport placement, sinking, memory LICM, general body
hoisting, must-execute analysis, or speculative trap guards. It is opt-in
and resource bounded. The next steps should address sparse transport and
profitability alongside scalar evolution.

## 5. Validation and application

Extract the strict incremental archive after Cycle 28, from the directory
containing `Compiler/`. No deletions are required.

Run `python3 Compiler/Test/Reference/optimize_cycle29.py` for the independent
reference model. Run the earlier Cycle 22–28 reference suites for regression
coverage. The new reference suite passes 1,319 checks: 119 finite loop and
chain observations, 1,000 randomized variant/trap/call observations, eight
forged witness or candidate rejections, 64 exhaustive support subsets, 64
exact repeated-state silent-cycle checks and 64 nested activation outcomes.
The reference model implements a subset of the native primitive domain.

`Compiler.Test.OptimizeCycle29.motion-cycle29-laws` contains ten native
source assertions. These are not executed here: the supplied compiler
archive is missing the complete surrounding dependency closure and a usable
native Monad toolchain. The independent reference results are not native
compiler results or formal proofs.
