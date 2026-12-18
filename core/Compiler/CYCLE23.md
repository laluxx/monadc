# Cycle 23 — Conditional propagation and checked control-flow projection

## Abstract

Cycle 23 builds on the Cycle 22 demand pass. It adds a finite-height word
lattice, edge-sensitive abstract interpretation of typed SSA block arguments,
a subscriber-driven solver, synchronous fixed-point replay, an independent
candidate relation, and the composed optimizing driver. A constant branch
can now remove a genuinely unreachable block, even if that block contains a
foreign call or a trap. Varying branches retain both original arms.

The original RuntimeHIR is admitted before any rewrite, and the proposed
RuntimeHIR is re-erased and independently validated before DCE. The driver
retains original, intermediate and final source anchors. Existing callers
of `optimize-runtime` still get the Cycle 22 DCE-only operation; the public
`compile-optimized-runtime` now executes SCCP followed by DCE. The internal
`OptimizedObjectAccepted` constructor gains an additional CheckedConstant
argument; its public projections remain compatible with the supplied callers.

## Mathematical specification

Let a fact lie in the flat lattice A = {absent} + Word64 + {varying}, ordered
by absent <= exact(w) <= varying. Distinct exact words join to varying.
RuntimeHIR's signed literal spelling represents each word uniquely; typed
admission enforces Boolean and pointer constraints. Foreign results are
always varying. Pure transfer is strict in absent operands, and evaluation
of exact operands uses the existing typed dual mathematical/circuit checker.
Evaluation failure becomes varying; unsupported operations cannot be folded.

The state is the product of facts, executable blocks and executable edges.
The entry is initially executable. For an executable predecessor, a jump
contributes its original target arguments positionally; a branch with an
exact Boolean contributes one original arm; a varying branch contributes
both. An absent condition contributes neither until more facts arrive.
Every contribution joins the old state. No edge ever retracts. Original
admission rejects ambiguous duplicate predecessor keys and invalid types.

The least solution is computed by a subscriber-driven block worklist. Each
block reads an immutable snapshot, including all outgoing arguments, and
is re-enqueued when a read fact changes or it becomes executable. The list
implementation scans subscriptions, so this is sparse scheduling rather
than an asymptotically sparse indexed data structure. The independent
validator performs synchronous full scans using the same transfer contract.
It imports neither the sparse scheduler nor the candidate producer. This
separation tests scheduling/completeness, not the correctness of the shared
transfer itself. The Python reference oracle additionally pulls phi inputs
from the preceding round's enabled edges instead of pushing them.

For N definitions, B blocks and E edges, the product order has height at most
2N+B+E <= 2N+3B. Every strict increase can enqueue at most B blocks; the
worklist therefore has a bound of 1+B(2N+3B) pops. Dense replay needs at most
1+2N+3B sweeps, including a stable observation. Unresolved reachable
binders/branch conditions fail closed. This is a mathematical argument,
not a kernel-checked finite-height or soundness theorem.

The semantic argument is an invariant of concrete executions: every
actually visited block is executable in the fixed point and every reached
local value belongs to the concretization of its fact. Simultaneous incoming
bindings respect positional argument correspondence. Exact facts authorize
literal substitutions only in the original typed context. Exact Boolean
branches preserve the selected original target; varying branches retain
both. Foreign calls are opaque and never speculated or reordered. The
candidate relation checks original signatures, executable-block subsequence,
complete binder and instruction inventories, typed copies, all operands,
original selected branch arms and trap codes. A subsequent DCE pass then
removes unused constant definitions and block arguments. A constructive
kernel proof of that invariant and its composition with the native backend
is still outstanding, as is the source-level primitive representation proof.

## Module ownership

- `Analysis/Constant/Domain.mon`: flat lattice, sparse fact map, typed evaluation.
- `Analysis/Constant/Flow.mon`: executable edges and finite transfer equations.
- `Analysis/Constant/Sparse.mon`: read subscriptions, bounded worklist.
- `Pass/Optimize/ConstantRewrite.mon`: typed CFG projection and substitution.
- `Pass/Optimize/ConstantAudit.mon`: dense replay and candidate relation.
- `Driver/OptimizedRuntime.mon`: composed source-anchored pipeline and readback.
- `Test/OptimizeCycle23.mon`: native-source regression canaries.
- `Test/Reference/optimize_cycle23.py`: executable reference models.

## Research context

- Wegman and Zadeck, Constant Propagation with Conditional Branches,
  ACM TOPLAS 13(2), 1991: https://research.ibm.com/publications/constant-propagation-with-conditional-branches
- LLVM SCCP solver: https://llvm.org/doxygen/SCCPSolver_8cpp_source.html

The flat lattice and executable-edge design follow SCCP. This cycle does not
implement LLVM's range lattice, interprocedural SCCP, undef/poison semantics,
predicate specialization, or instruction-level sparse indexing. Monad's
RuntimeHIR has none of LLVM's undef/poison constructs.

## Validation and application

Apply from the directory containing Compiler/, after Cycle 22:

```sh
tar -xzf /path/to/Compiler-cycle23-delta.tar.gz
python3 Compiler/Test/Reference/optimize_cycle22.py
python3 Compiler/Test/Reference/optimize_cycle23.py
```

Executed: 125 lattice triples; 576 bounded diamond observations; 600 loop
observations; 600 seeded randomized diamond observations; one unreachable
trap case. Every observational case compares original and transformed
results, ordered call traces, and concrete control paths, and checks
optimization idempotence and agreement with the independently structured
Python oracle. Cycle 22's reference suite also passed unchanged.

The 11 native-source assertions (including a concrete interpreter test and
an ELF emission canary) are provided but NOT executed. The archive does not
contain the full Prelude/Core or a usable monadc. Native syntax/type checking,
proof checking and object execution have not been established. Static import
inventory remains at 27 unresolved internal modules; none was introduced by
this delta. The source-level audit is not a verified proof.

No deletion is required. This is a strict delta relative to the original
archive plus Cycle 22. The reference suite imports Cycle 22's model.

## Next research slice

Introduce dominance-scoped global value numbering and effect-aware
redundancy elimination, using the existing word contract, then re-run
SCCP/DCE. Keep availability distinct from equality, never CSE opaque calls,
and build a separately checked substitution/representative relation.
Investigate canonical dense indexing and native bootstrapping in parallel
with optimizer development, rather than growing another unrelated IR.
