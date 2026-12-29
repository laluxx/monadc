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


## Typed CFG activation storage (Cycle 64)

The explicit TypedCFG route now shares the canonical backward Graph and
Certificate infrastructure for private, non-addressable activation cells.
The source adapter records upward-exposed reads, writes and checked CFG
edges; a certified least fixed point is replayed at each program point.
Only dead private-cell writes and unobservable entry zeros are omitted,
never caller-visible memory or value-producing expressions. Frame layout
shares typed prefix banks between mutually exclusive blocks while the
ABI/cell prefix and edge staging remain physically separate; scope and
staging ownership are independently audited. This is not global value
register allocation, an alias analysis, or consolidation of the legacy
word/effect/kernel routes.


## Typed SSA value liveness and home coloring (Cycle 65)

A checked operand inventory projects every ScalarExpression and private
cell step to nominal identities. Function parameters are global names,
phi parameters and local definitions are block-specific. Incoming phi
operands are predecessor-edge uses, not successor-body reads. The
canonical backward graph and program-point certificate provide the
liveness interface; deterministic inclusive intervals drive exact-type
home reuse across heterogeneous, mutually exclusive blocks. A forward
source-owner replay independently rejects stale reads or destructive
allocation at a definition, and the edge scheduler consumes explicit
physical phi maps. The production TypedCFG driver shares one checked
frame across lowering, audit and emission, even when private-cell stores
are removed. Parameter/cell and staging storage remain separate. This
does not yet unify legacy source paths or move live ranges between
physical registers across blocks.


## Canonical typed executable publication (Cycle 66)

Checked straight-line ScalarFP source lifts directly to a single typed
block. The closed word executable driver first verifies nominal EffectSSA
(or verifies the typed RuntimeHIR signature and independently replays
its erasure), then derives live-through register arguments from certified
edge-sensitive liveness. Original phi arguments retain predecessor
identity and original phi order; additional live-ins use canonical
nominal ordering. Function parameters retain their original ordering.
The bridge materializes signed words as exact 64-bit bit patterns,
preserves lexical calls and traps, and never fabricates an unbound value.

Pass.TypedCFG.Object rechecks the lifted typed function, builds one
checked frame, lowers, audits and emits with that frame, validates the
relocation inventory and performs canonical ELF readback. All three
executable paths share it. The pre-existing legacy proof-bearing
EffectSSA and RuntimeHIR object APIs remain separately accessible;
kernel source/proof identity is not inferred from executable equality.
Programs outside the typed CFG admission limits fail closed instead of
silently switching backends. Trap reason metadata is retained only in
the original artifact; executable CFGTrap has the same UD2 semantics.


## Word physical register allocation (Cycle 67)

Pass.TypedCFG.WordRegisters consumes the audited physical machine
fragments, only when all frame representations are i64 and every
machine instruction is in its closed word-family whitelist. A radix
counter ranks physical homes by exact static machine touches. Selected
homes are represented by RBX/R12-R15 throughout the activation, across
all CFG labels and direct SysV calls. Existing certified home coloring
establishes which logical owners can share a physical home; the existing
parallel-copy scheduler transfers those owners without needing a new
phi layout. The original frame remains reserved; append aligned,
disjoint nonvolatile save slots, snapshot before the original prologue
writes, and restore every allocated register at every normal return.

The remaining homes retain memory locations. R10/R11 form a local
write-back spill cache with bounded next-touch ranking and bypass. Dirty
owners spill before eviction and at all fragment/call/fixed-machine
boundaries. It never loads an uninitialized home speculatively. The
cache starts empty at every fragment; only the callee-preserved global
map survives control flow. Pass.TypedCFG.WordRegisterAudit separately
checks actual global move/save/restore envelopes and symbol identity,
then symbolically replays local loads/stores/register moves with
distinct stale memory and authoritative owner tokens. A failed global
check falls back for the entire function; a failed cache check falls
back for that fragment. This is integrated after source/machine audit
and before the existing canonical branch/relocation encoder. Mixed,
variadic, pointer and otherwise unsupported streams remain on the
existing stack/vector route.

## Mixed physical allocation (Cycle 68)

Pass.TypedCFG.MixedRegisterEffects describes exact private operand widths,
explicit register use and opaque clobbers for the audited ScalarMachine
stream. MixedRegisters selects separate word/pointer and narrow SIMD
home residents and keeps the original frame addresses reserved. The
nonvolatile word bank extends the frame only for callee-save storage;
XMM8/9 are selected only if not explicitly used. Barrier transitions
materialize and restore the caller-saved XMM bank; ordinary opaque
operands synchronize only the selected homes that they access.
MixedRegisterAudit checks plan admission, exact transition consumption
and original instruction/relocation identity. The split word cache is
restricted to eligible contiguous word runs. Emit preserves the whole
unoptimized stream on any rejected mixed rewrite. Variadic definitions,
unsupported widths and unmodeled instructions fall back deliberately.
See CYCLE68.md for evidence and outstanding gates.

## Atomic wide global register pairs (Cycle 69)

MixedRegisters admits a nominal 32-byte V256 owner only if two free
physical XMM colors are available. XMM8/9 retain independent low halves;
no upper YMM state is used for residency. Whole-home loads, stores and
copy assignments (including checked phi/cell copies) become fixed
XMM0/XMM10 boundary moves. Opaque operations still use their original
ABI and machine macro, with two exact half-width memory sync moves
when needed. MixedRegisterAudit independently consumes both sync and
direct pair moves in order and rejects missing or torn transitions.
The original frame remains reserved; whole-function fallback remains
mandatory on rejection. No raw native validation or general
interference-based register allocation is claimed. See CYCLE69.md.


## Qword packed arithmetic and BMI selection (Cycle 70)

IR.QwordVector specifies two or four unsigned-bit-pattern qwords,
independent signed/unsigned quotient and remainder, full unsigned
saturating vector shift counts, and a checked model of lane packing.
The typed scalar expressions and CFG lowering retain the original SSA
order. Immutable local vector constants, copies and word splats can
select per-lane certified constant reciprocal algorithms. Every
non-AVX2 case and every potentially trapping divisor has a scalar
fallback. Target.X64.QwordVector reads exact private home lanes and
merges low pairs in XMM0/XMM10; there is no intermediate result store.
AVX2 uses VPSLLVQ/VPSRLVQ with a sign-mask arithmetic reconstruction.
Uniform certified powers of two use packed shift or mask, unsigned
magnitude and restored signed quotient/remainder. Integer BMI
selection uses a separate GPR VEX module and independent leaf 7 bits,
not AVX state. LowBitSpecialize recognizes immutable local idioms
without deleting evaluation or extending the live range of the input.
Machine/CFG/local-vector/mixed allocation inventories explicitly
describe the full home requirements and XMM0/10/14/15 scratch.
See CYCLE70.md for evidence and outstanding gates.

## Integer/FP conversion and guarded trigonometry (Cycle 71)

IR.FloatConvert describes the exact represented binary32/binary64
bit fields, rounding endpoints, signed/unsigned truncation, packed
lane order, and guarded trig special values. The native source uses
SSE2 conversion with high-half sticky handling for unsigned words
and entirely integer raw-bit decoding for FP-to-unsigned, with an
explicit UINT64_MAX invalid result. The portable packed route uses
one scalar lane at a time; AVX2 word-to-double decomposes high and
low mantissas and rounds only the final addition. Integer zero
results are canonical +0. The bounded FSIN/FCOS intrinsic uses a
balanced x87 push/pop and closed stack slot; range/nonfinite rejection
returns canonical quiet NaN, rather than silently accepting C2.
It is approximate, not a fully general or correctly rounded libm
function. FloatConvertFold uses directed endpoint equality to avoid
folding inexact conversion or signed-CVTT exception behavior.
Shared typed lowering and independent machine ownership require
exact source type/width and aligned private home; mixed effects
inventory the XMM scratch registers and source access width.
See CYCLE71.md for the deliberate invalid-input/rounding contract,
reference evidence and remaining native gates.
