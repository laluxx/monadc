# Cycle 66 — canonical typed executable backend

## Goal

Remove duplicate executable backend routes, not merely add a new
instruction overload. The relevant Nytrix model is the common machine
function and allocator in `backend/mach/arch/x86/object/regalloc.h`,
including typed home sizes, separate local/spill pools, and call/fixed
register boundaries. Cycle 65's typed CFG liveness and coloring now
apply to the closed word executable route and ordinary scalar source
as well. The reference source is consulted, not mechanically copied.

## Raw Monad implementation

- **Pass.TypedCFG.EffectBridge** admits nominal EffectSSA via the original
  verifier and certified edge-sensitive effect liveness. It maps an
  arbitrary nominal entry to ordinal zero, preserves original function
  parameter order and original phi order, and appends sorted extra live-ins
  to each block's payload. All target arguments are selected from exact
  predecessor phi operands and the source block's available live-through
  bindings. Local nominal definitions become scoped local ordinals.
  Missing bindings, malformed literals, unsupported operations, and
  entry payloads are explicit errors. Signed constants are materialized
  as checked two's-complement i64 values; signed less-than, word division,
  shifts, rotates, copies, calls and terminators preserve the original
  admitted semantics. Branches with equal targets have only one liveness
  graph edge (the source terminator still has two alternatives).
- **Pass.TypedCFG.Object** is now the shared source-to-object boundary.
  The lifted source is independently admitted as TypedCFG. One original
  frame feeds lowering, source/machine audit and emission; relocation
  validation, canonical ELF construction and actual ELF readback gate
  publication. Errors retain their phase and owning symbol. The original
  typed CFG driver maps these errors back to its public error family.
- **Driver.ScalarFP** keeps its existing scalar/check-feature admission,
  then lifts the source to TypedCFG. The previous linear emitter is
  reachable via an explicit checked baseline API. Aggregate-normalized
  functions and scalar module declaration/global drivers now use the
  canonical typed body path. Existing low-level scalar selector and
  object-format helpers remain shared.
- **Driver.NativeExecutable** preserves closed-world provider and arity
  checks. The default EffectSSA executable preparation adapts each unit,
  builds a module-wide word signature table and compiles via the canonical
  typed object gate. RuntimeHIR first compares full source contracts
  (before representation erasure) and independently validates the erasure
  proposal, then takes the same closed word bridge.
- Original proof-bearing `compile-effect-object` and
  `compile-runtime-object` remain available. Explicit
  `prepare-native-objects-baseline` and `prepare-native-runtime-baseline`
  preserve old executable object preparation for comparison. Kernel
  proof-artifact source identity has not been migrated or established by
  executable equality. This cycle does not retire the old proof APIs.

## Reference implementation and measured evidence

`Driver/EffectBridge.py` provides a separate admitted nominal SSA JSON
adapter and executable entry point. The existing scalar CLI accepts a
document containing `effect_functions` (exclusive of scalar/CFG input).
Nominal operands are `["p",id]`, `["r",id]` and `["c",signed_i64]`.
The admission pass verifies graph reachability, dominance, definition
order, exact incoming predecessor sets, provider arity and primitive
legality before computing edge-sensitive live-ins. Its output goes through
the same TypedCFG reference compilation as linear scalar source. The old
ordinary scalar emitter remains available as `compile_objects_baseline`.

| Campaign | Result |
|---|---:|
| Actual mapped AMD64 against a nominal SSA interpreter | 2,880 results |
| Ordinary scalar old/new mapped AMD64 comparison | 960 results |
| Scalar canonical-path vs explicit TypedCFG object identity | 30 functions plus entry, identical |
| Nominal rejection mutants | 13 rejected |
| Isolated trap, divide-zero, signed-overflow and faulting call-order cases | 5 passed |
| CLI success and failed output-preservation checks | 2 passed |

Nominal fixtures exercise a reordered nonzero entry, live-through handoffs,
diamonds with predecessor-specific phis, equal branch targets, parallel
loop-backedge phi swaps, recursive calls, eight-argument stack ABI, a word
live across a call, all 19 supported primitives, signed-word endpoints,
zero/nonzero paths, masked shift counts and 70 randomized graphs. The
interpreter executes source nominal IDs and simultaneous phi updates;
it does not interpret the lowered typed CFG. The scalar parity campaign
uses the previous direct emitter and new shared backend. These are
reference-generated machine-code executions, not monadc-generated
executables.

Twenty new native Boolean laws exercise the actual raw bridge, scoped
payloads, malformed source, signed endpoints, duplicate-target edges,
ordered calls, traps, canonical scalar object identity and both driver
baselines. The law count is inventory only until run by the native host.

## Compatibility and incomplete work

- Binaries from the canonical route need not be byte-identical to legacy
  outputs; old-format executable verification should use the corresponding
  baseline object preparation and the existing static verifier.
- EffectSSA programs outside the typed CFG's block/step/payload limits
  are rejected instead of silently falling back to the old route.
  EffectSSA trap reason metadata is not carried into the typed executable
  terminator: its hardware trap is still UD2. The old proof artifact
  retains the reason.
- The adapter is a deterministic implementation with original and lifted
  admission checks; the raw bridge itself does not yet have a separate
  source-equivalence proof/replay. Reference and native canaries are not
  that proof.
- No new claim of global physical-register residency, live-range splitting,
  eviction, or native Nytrix binary equivalence. The kernel proof pipeline
  and remaining ABI, format and instruction families remain open.

## Accounting and status

696 gross raw Monad lines added, 45 removed (29,683 cumulative gross raw
Monad additions in cycles 37–66); three new raw modules including the
native-law module. 484 Monad modules indexed. 63/66 focused dependency
roots path-ready; 25 importers still reference 38 distinct missing
internal paths. 66 native checks and 1,395 Boolean laws remain blocked
because monadc and missing core sources are unavailable here. This source
inventory is not a typecheck.

Estimated scoped completion: **87/100**, up from **85.5/100**. The increase
is assigned to CFG/backend consolidation only; native verification
remains 1/10. Estimate is subjective and not percent of C lines converted.

Next priorities: global register residency with explicit call preservation
and checked eviction/splitting, remaining kernel/proof-artifact migration,
and restoring monadc/core sources for real native replay and differential.

Combined historical replay: all 43 available reference suites passed;
Cycle 32 and 33 reference programs are absent and reported as inventory
failures, not passes. The strengthened Cycle 66 campaign also passed
standalone on the final source. Apply the delta over Cycle 65 only.
