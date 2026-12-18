# Monad Compiler — canonical architecture

This is a **replacement layout** for the compiler modules in the 2026-11-03 core
plus Compiler Cycles 1–6. The refactor retains previous phase boundaries and
preserves their algorithmic implementations except for explicit consolidation
of shared definitions and normalization of finite-set algebra.

## Source and phase owners

| Directory        | Owner                                                                                                                                                      | Constraint                                      |
|------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------|
| `IR/`            | Core CFG syntax, mutable locals, SSA and effects, virtual and machine IR, names and operations                                                             | Does **not** establish kernel typing            |
| `Support/`       | Deterministic natural-identifier sets and endian byte vectors                                                                                              | No machine-target policy                        |
| `Analysis/`      | One checked finite dataflow graph, backward worklist, independent least-fixed-point replay and program-point traces; source/virtual/effect/native adapters | Cannot publish machine-code artifacts           |
| `Pass/SSA/`      | SSA construction and destruction, including phi edge scheduling                                                                                            | Lowering and verification stay separate         |
| `Pass/Allocate/` | Coloring, rewrite, independent checks                                                                                                                      | Storage identities distinct from values         |
| `Pass/Effects/`  | First-class-call SSA validation, liveness-dependent frame planning, lowering and object admission                                                          | Does not pretend to pass through graph coloring |
| `Semantics/`     | Independent symbolic machine and call interpreters                                                                                                         | Separate from the corresponding producers       |
| `Target/X64/`    | System V ABI, register and instruction views, target capability rules, instruction selection, calls, assembly and encoding                                 | Supported subset is explicit                    |
| `Format/ELF64/`  | Relocatable ELF64 construction and readback validation                                                                                                     | Keeps bytes separate from machine IR            |
| `Driver/`        | Checked pure-CFG and effect-SSA compilation entry points                                                                                                   | Rejects failures; outputs remain route-tagged   |
| `Test/`          | Source-level executable canaries and adversarial examples                                                                                                  | Not native execution results                    |
| `Migration/`     | Checksum-verified deletion of obsolete module paths                                                                                                        | No non-compiler deletion                        |

## Canonical declarations and single ownership

- All eight historical compiler identifier aliases: `IR.Names`.
- `Operation`, `operation-arity`, `operation-equal`: `IR.Operation`.
- Sorted/deduplicated natural-identifier set algebra and `first-repeated`: `Support.NatSet`.
- Source/SSA CFG constructors and successor relations: `IR.CFG`.
- Raw graph validation and `CheckedGraph`: `Analysis.Validate.Source`.
- Abstract register/stack machine representation: `IR.Machine`.
- x86-64 word operation admission: `Target.X64.Capabilities`, shared by the
  first-class-effects verifier and instruction selector.
- Public checked object entry point for both currently supported backend
  languages: `Driver.Pipeline.compile-program`.

**Current limitations:** `BlockId`, `ValueId`, `ParamId`, `SlotId`, and related
names still alias `Nat` to preserve compatibility; they do not become distinct
compiler-enforced newtypes in this release. Native word semantics versus
unbounded source `Int`, typed HIR erasure, source-language FFI classification,
actual writing of emitted byte vectors, and the merger of the two backend routes
remain independent outstanding obligations. Several source checks are executable
Monad definitions, but a native Monad compiler was not available for this
release's validation.

## Explicit phase topology

```text
SourceCFG [mutable locals] --check source / analyze --> SSA construction
  -- independent SSA verification --> verified SSA -- phi destruction -->
VirtualCFG -- liveness / allocation --> MachineCFG -- checked X64 select -->
NativeProgram -- encode / layout --> ELF64 ET_REL bytes

EffectCFG [word-level calls] -- effect SSA verification --> effect liveness
  --> call-aware frame and CFG lowering --> provenance audit --> ELF64 bytes

                  \_______ Compiler.Driver.Pipeline _______/
                          tagged checked outputs
```

These two pipelines are intentionally **not** identified through fabricated
conversions. In particular, effects should become first-class in typed HIR and
then in one richer SSA before a future shared allocator can be trusted.

## Applying the layout to an existing checkout

From the repository root after extracting the new archive:

```sh
bash core/Compiler/Migration/apply-cycle7.sh core
```

The script preflights *all* obsolete compiler modules against SHA-256 hashes of
the uploaded original versions. If any locally modified file is present it
aborts **before deleting anything**. No non-compiler file is rewritten or
removed. `Migration/module-map.tsv` provides a complete old-to-new path map.
For a fresh checkout, import the original core, the previous compiler delta,
then extract this archive and run the migration. Do not keep both layouts on
source search paths.

## Compiler Cycle 8: centralized dataflow ownership

`Analysis/Dataflow/Graph.mon` owns the finite set-based node and edge contracts.
`Backward.mon` owns the only worklist iteration algorithm. `Certificate.mon`
independently replays synchronous Kleene iterations from bottom, rejecting
non-least cyclic fixed points that nevertheless satisfy their local equations.
`ProgramPoint.mon` computes exact instruction boundaries and checks their
use/def summaries against the admitted block facts.

Source-CFG liveness, virtual-register liveness, effect-SSA liveness (with φ
inputs on edges) and native-register liveness now lower to that one engine.
The effect-SSA call-site inventory is also derived from checked program-point
traces.  Existing per-phase backward equations remain as independent checks.

The four domain adaptations remain necessary: calls have distinct result and
effect semantics; machine reads/writes are projected from `GPR` via the sole
ABI register-code function.  This release does not unify dominance (a
forward must-analysis), source-level typed erasure, or the two codegen routes.

`Compiler.Test.Dataflow.cycle8-all-laws` exposes positive and hostile
source-level test predicates. Independent reference-model tests and source
import checks do not imply native type-checking or execution of Monad.
