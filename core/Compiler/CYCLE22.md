# Cycle 22 — A checked optimizing RuntimeHIR pipeline

## Abstract

This delta reinstates the missing `Compiler.Driver.OptimizedRuntime` module
and implements sparse, effect-aware, whole-function dead-definition elimination.
It removes dead instruction chains, unused block parameters, and unobserved
phi cycles without changing block order, branch targets, function signatures,
foreign-call order or retained types. It also closes the missing initial-entry
binder check in typed HIR admission. No existing files are deleted.

## Scope and theory

After original RuntimeHIR validation and independently verified erasure, define
one dependency row per SSA definition. A phi depends on its original incoming
values; a computation depends on its operands. Terminator uses and observable
instruction definitions are roots. The removable primitive whitelist covers
only the currently admitted total word computations; quotient, shifts,
allocation-like constructor operations and field projections are not assumed
safe to discard. Calls are always observable even when their result is unused.

The mathematical specification is the least set containing every root and
closed under the definition-to-operand relation. A worklist marks on enqueue,
processing each value at most once. The independent checker starts at bottom
and performs synchronous inflationary scans of the original SSA until stable.
With n distinct definitions, n+1 sweeps suffice including the stable observation.
The checker compares the claimed set with that least set, then validates the
candidate as an exact typed subsequence of the original. For each edge, the
original destination binders determine the mask; each retained argument must
be the original atom at the corresponding position. The backend then performs
fresh HIR, erasure, SSA, liveness, lowering and object validation.

The safety argument is a restricted stuttering simulation: keep the same
control-flow path and call trace; project each block's incoming environment
onto the live binders. Every retained operand is live by closure; pure removed
operations can stutter provided the total-word policy is valid. The original
edge mask preserves simultaneous assignment and each retained phi input.
This is a mathematical argument and executable validation design, **not a
Monad kernel-checked simulation proof**. Full word-representation refinement
and foreign contracts remain outstanding. This pass deliberately does not
eliminate branches or blocks, speculate operations, or perform memory DCE.

The underlying mark-and-sweep approach is informed by LLVM ADCE and GCC's
SSA DCE; unlike full ADCE, this first pass fixes the control-flow skeleton.
The independently replayed checker follows the project's existing dataflow
certificate architecture. The sparse algorithm bounds graph visits, but the
current list-backed sets and row lookup do not give linear time overall.
A future dense index / bitset refinement should preserve this API.

References:
- LLVM pass documentation: https://llvm.org/docs/Passes.html
- LLVM ADCE implementation: https://www.llvm.org/docs/doxygen/ADCE_8cpp_source.html
- GCC SSA DCE implementation: https://gnu.googlesource.com/gcc/+/refs/heads/master/gcc/tree-ssa-dce.cc

## Module ownership

| Module | Responsibility |
|---|---|
| `Analysis/Demand/Graph.mon` | Semantic removal contract and def-use abstraction |
| `Analysis/Demand/Worklist.mon` | Checked finite graph and sparse demand producer |
| `Pass/Optimize/DeadCode.mon` | Typed instruction, binder and incoming-argument projection |
| `Pass/Optimize/Audit.mon` | Independent least-fixed-point replay and typed candidate audit |
| `Driver/OptimizedRuntime.mon` | Original-source admission, checked optimization, fresh object compilation and readback |
| `Analysis/Validate/RuntimeHIR.mon` | Reject entry binders without initial values |
| `Test/OptimizeCycle22.mon` | 15 native-source regression assertions |
| `Test/Reference/optimize_cycle22.py` | Standalone bounded reference model |

The driver preserves the API used by `Driver.Pipeline`, `Driver.FirstOrder`
and `Driver.Closure`: `OptimizedRuntimeError`, `OptimizedRuntimeObject`,
`compile-optimized-runtime`, `optimized-source`, `optimized-function`, and
`optimized-object-bytes`. `optimize-runtime` also allows testing without
invoking the ELF backend. A public wrapper is not an authentication token;
`readback-optimized-runtime` recompiles from the actual original source and
returns the rebuilt artifact after comparison.

## Apply and validate

Extract the archive in the directory that already contains `Compiler/`
(e.g. `core/` if your repository uses that layout):

```sh
tar -xzf /path/to/Compiler-cycle22-delta.tar.gz
python3 Compiler/Test/Reference/optimize_cycle22.py
```

In your complete checkout, run its native compiler/test command, including
`Compiler.Test.OptimizeCycle22`. In particular `native-loop-probe?` must
actually run through the native toolchain before being marked as passed.
The supplied archive contains no monadc executable, Prelude/Core dependency
closure, or repository-level test entry point; no native build command is
invented here. Run the existing complete native suite as well, since the
entry-binder rejection intentionally strengthens RuntimeHIR admission.

Executed reference-model results:

- 4,096 exhaustive three-node directed graphs/root subsets, with a separate
  reachability-matrix oracle and least-closed-set checks.
- 1,500 seeded random graphs, with two explicit malformed-graph rejections.
- 535 bounded word-CFG observational comparisons (return/trap, call trace,
  control path and idempotence). The quotient case tests conservative policy
  in the model, not admission by the native backend, which rejects quotient.

These tests executed Python models only, not the new Monad implementation.
The source-level native canaries and object probe are supplied but unexecuted.
Static import inventory: 28 missing internal imports in the uploaded tree,
27 after this delta, with no new unresolved internal import names. This is
not a type check. The other missing modules remain outside this cycle.

## Next vertical slice

Introduce checked sparse conditional constant propagation on the same
RuntimeHIR/EffectSSA boundary, with executable-edge tracking and independent
proof obligations for constant evaluation. Keep branch simplification separate
until edge provenance and trap behaviour have explicit semantics. Re-run DCE
after proven simplifications. The next cycle should also address native
bootstrap integration and remaining missing driver/IR modules.
