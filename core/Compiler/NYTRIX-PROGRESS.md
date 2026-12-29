# Nytrix x86-64 backend port — completion estimate

This is a **rough, inspectable engineering estimate**, not a percentage of
C lines translated, nor a claim that the full Nytrix compiler or every
platform has been reproduced. Scope is the canonical Monad x86-64 typed
backend and its boundary integration, with all completion gates in
NYTRIX-COVERAGE.md. The scale is 0–100 points; 100 requires native
end-to-end validation as well as implemented source functionality.

Use these fixed categories in subsequent cycle reports. Award partial
credit for explicit, tested slices; retire a gap only after the actual
implementation and its relevant gate pass. Prototype/reference evidence is
partial credit, not native certification. Do not equate gross Monad LOC
with coverage. Revisit scores transparently if an earlier claim is found
to be too high or incomplete.

| Category | Max | Cycle 50 (retrospective) | Cycle 51 | Cycle 52 | Cycle 53 | Cycle 54 | Cycle 55 | Cycle 56 | Cycle 57 | Cycle 58 | Cycle 59 | Cycle 60 | Cycle 61 | Cycle 62 | Cycle 63 | Cycle 64 | Cycle 65 | Cycle 66 | Cycle 67 | Cycle 68 | Cycle 69 | Cycle 70 | Cycle 71 | What is still incomplete |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Typed machine representation and x86-64 encoding | 20 | 15 | 15 | 15 | 16 | 16 | 17 | 18 | 19 | 19.5 | 19.5 | 19.75 | 19.875 | 19.875 | 19.875 | 19.875 | 19.875 | 19.875 | 19.875 | 19.875 | 19.875 | 19.875 | 19.875 | remaining kernel/proof artifact route, typed address folding and target modes |
| Arithmetic, FP, SIMD and instruction selection | 25 | 19 | 20 | 22 | 22 | 22 | 22 | 22 | 22 | 22 | 22 | 22 | 22 | 22.375 | 22.625 | 22.625 | 22.625 | 22.625 | 22.625 | 22.625 | 22.625 | 24.625 | 24.9375 | full-range math intrinsics, remaining conversion specializations, non-FMA exact fallback |
| CFG, optimization, liveness and allocation | 20 | 12 | 12 | 13 | 13 | 13 | 13 | 13 | 13 | 13 | 13 | 13 | 13 | 13 | 13.25 | 15.25 | 17.25 | 18.75 | 19.75 | 19.875 | 19.9375 | 19.9375 | 19.9375 | kernel/proof-artifact migration, general SSA register interference coloring, bounded pair bank / V256 general allocation, cross-edge phi coalescing and broader mixed instruction coverage |
| Memory, calls and platform ABI | 15 | 7 | 8 | 8 | 11 | 13 | 14 | 14 | 14 | 14.5 | 14.5 | 14.75 | 14.875 | 14.875 | 14.875 | 14.875 | 14.875 | 14.875 | 14.875 | 14.875 | 14.875 | 14.875 | 14.875 | provenance-aware memory, nested/packed/extended aggregate and variadic types, cursor lifetime safety and broader platform ABI, multi-thread TLS lifecycle and dynamic models, general storage provenance |
| Object formats, relocation and linking | 10 | 6 | 6 | 6 | 6 | 7 | 8 | 8 | 8 | 8 | 9 | 9.5 | 9.75 | 9.875 | 9.875 | 9.875 | 9.875 | 9.875 | 9.875 | 9.875 | 9.875 | 9.875 | 9.875 | local-dynamic TLS and TLSDESC, dynamic-loader and PLT/GOT relaxation, additional data relocation kinds and other target object formats |
| Native verification, differential and self-hosting | 10 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | installed native monadc/bootstrap, native laws, real native generated images and Nytrix differential |
| **Total** | **100** | **60** | **62** | **65** | **69** | **72** | **75** | **76** | **77** | **78** | **79** | **80** | **80.5** | **81** | **81.5** | **83.5** | **85.5** | **87** | **88** | **88.125** | **88.1875** | **90.1875** | **90.50** | 9.5 points to the chosen completion gate |

Cycle 51 adds one point to selection (qword sums/counts, portable and
feature-gated forms) and one to memory (bounded private gather with
checked offsets and real fault tests). It does not award native validation
credit for Python/C reference execution.

Cycle 52 adds two points to arithmetic/selection for certified general
constant word division and explicit gated FMA3 across scalar and supported
packed representations, and one to local optimization for safe literal/copy
propagation on both typed routes. Runtime math intrinsics, BMI/SSE4 and
native validation remain open. No new credit for Python/C reference execution
in the native verification category.

Cycle 53 adds one point to typed encoding (exact subword memory and
checked VSIB fields) and three to memory/ABI (explicit pointer
representation, external memory access and pointer gather across
both typed routes; pointer GPR/stack/return ABI and structural effect
audit). The raw memory contract is caller-valid, not provenance-checked;
object/global memory, external and indirect calls and full ABI remain
open. No native verification credit is added.

Cycle 54 adds two points to memory/calls/platform ABI for fixed-arity
indirect calls, external declarations, callback code addresses and
independent staged argument-origin replay. It adds one point to object
formats/relocation for canonical PC32 code-address relocation and the
mixed PC32/PLT32 closed-link protocol. Writable global sections, global
data relocations, shared-library PIC/GOT, retpoline policy, variadic and
aggregate calls are not delivered. The caller must guarantee the runtime
pointer actually implements the named prototype. No native verification
credit is added.

Cycle 55 adds one point to typed representation/encoding for separately
admitted data contracts and source-facing named address/load/store machine
operations; one point to memory/ABI for typed initialized storage and
external data contracts; and one point to object formats for canonical
STT_OBJECT ET_REL data and checked absolute64 relocations, a mixed closed
linker, and independently checked RX/R/RW segments. The existing raw
pointer validity obligation remains; variable-sized typed globals, BSS/TLS,
dynamic linking, GOT/PLT and variadic/aggregate ABI are pending. No new
native validation credit is awarded for the reference campaigns.

Cycle 56 adds one point to typed representation/encoding for explicit
scalar variadic contracts, promoted call-site witnesses, final AL staging,
register-save and cursor transition macros, dynamic relocation offsets,
and independent typed effect and scope replay. Both typed routes admit
scalar variadic definitions and calls. The memory/ABI category remains
at 14/15: aggregate classification, general variadic types, TLS,
provenance and non-SysV conventions remain open. No native verification
credit is added for the executable reference suite.

Cycle 57 adds one point to typed representation/encoding for bounded
natural-record layouts, INTEGER/SSE/MEMORY classification, atomic
register rollback, mixed-register returns and hidden sret, exact tail
copy widths, checked private frame regions, and raw aggregate adapters
with scalar/CFG/global integration. First-class aggregate SSA, nested
and packed records, aggregate varargs, other platform conventions,
provenance and TLS remain open, so memory/ABI is not raised to its
maximum. Existing ELF relocation kinds suffice; no format or native
verification credit is added. Total 77/100.

Cycle 58 adds half a point to typed representation/encoding for explicit
aggregate variadic call shapes, default promotion only on scalar tails,
actual SSE occupancy in AL, checked whole-record cursor selection, a
native cursor transition model and exact descriptor-copy effect replay.
It adds half a point to memory/ABI for variadic natural-record exports,
named placement including hidden sret, independent caller-owned cursor
copies and direct/indirect aggregate-vararg adapters. Nested, packed,
vector, subword and extended-precision types and cursor lifetime safety
remain open. Native type checking and native execution remain blocked,
so no additional native verification credit is awarded. Total 78/100.

Cycle 59 adds one point to object formats, relocation and linking for
canonical SHT_NOBITS objects, page-aligned address-only storage, checked
multiple pointer fields, BSS suffix placement and separate PT_LOAD
p_filesz/p_memsz with independent placement and byte-envelope replay.
The existing memory/ABI score remains unchanged: raw storage covers a
previous gap, but source-level provenance, lifetime/alias analysis,
TLS, extended aggregate and platform ABIs remain unresolved. Native
checking/execution and real Nytrix differential execution remain blocked,
so no additional native verification credit is awarded. Total 79/100.

Cycle 60 awards 0.25 points to machine representation and encoding for
the FS:0 local-exec address sequence with exact TPOFF32 span ownership;
0.25 points to memory/ABI for writable thread-local contracts,
initialized/zero templates and typed direct accesses in both routes;
and 0.5 points to ELF64 object formats for STT_TLS, SHF_TLS, .tdata/.tbss,
TLS-specific symbol-role validation, plus independently audited Variant II
template planning and offset patch/readback. GNU linking and pthread
tests exercise the portable reference only. The standalone image linker
still rejects TLS: a per-thread startup block, PT_TLS and FS installation
are not integrated. Initial-exec/GOT and general-dynamic TLS remain open.
Native verification stays at 1/10. Total **80/100** (subjective, not a
percentage of proven compiler correctness).

Cycle 61 adds 0.125 points to encoding (auditable fixed Linux startup,
FS installation and exact immediate/entry/failure-path verification),
0.125 points to memory/ABI (standalone initial-thread allocation, aligned
256-bit-compatible runtime block, compact zero-fill, and minimal TCB),
and 0.25 points to object formats (PT_TLS, separate immutable template
PT_LOAD, checked file/virtual geometry and mixed relocation replay).
This is a deliberately conservative half-point advance: initial-exec
and general-dynamic TLS, full thread creation/lifetime and libc/DTV ABI,
GOT/dynamic linking, broader formats and native evaluation remain open.
The previously inherited five duplicated native call-site guards are
corrected. Native verification credit is unchanged at 1/10; the Linux
reference results do not typecheck or execute the raw Monad source.
Total **80.5/100**.

Cycle 62 adds 0.375 points to instruction selection for explicit GOT
function/data address operations, typed GOT/initial-exec memory
reads and stores, and checked selection across scalar/CFG and all
admitted value representations. It adds 0.125 points to object
formats for canonical GOTPCREL/GOTTPOFF and deterministic read-only
closed GOT slots, including distinct signed TP offsets. GNU assembler
byte parity, PIE/DSO and symbol preemption are reference evidence, not
native validation or a Monad dynamic-loader implementation. Encoding,
memory/ABI and native verification scores are deliberately unchanged:
the remaining address modes, runtime TLS lifecycle, provenance,
general-dynamic/local-dynamic TLS, dynamic ELF generation and native
self-hosting remain open. Total **81/100**.

Cycle 63 adds 0.25 points to instruction selection for atomic TLSGD
address, read and write operations, paired ELF64 relocation ownership,
and same-length GD-to-LE relaxation. It adds 0.25 points to optimization
and allocation for implicit resolver call barriers, physical-home
constraints, and independently checked inverse relocation rewrite.
Hosted GNU PIE/DSO, actual post-thread-creation dlopen of two separate
modules, symbol preemption and a deliberately clobbering resolver
exercise the reference pipeline. Object-format, encoding, memory/ABI
and native verification estimates remain unchanged because full native
dynamic linking, local-dynamic/TLSDESC, provenance, runtime TLS creation
and native evaluation remain open. Total **81.5/100**.

Cycle 64 adds **2 points** to CFG/optimization/liveness/allocation: typed
prefix-compatible stack-home reuse across exclusive blocks and separate
stage banks with independent frame ownership audit (0.75); certified
inter-block private-cell least-fixed-point liveness and per-store pruning
(0.875); entry-live zero initialization and default typed CFG route
integration (0.375). This is a conservative engineering allocation:
global SSA value liveness, heterogeneous interval coloring, spills,
coalescing, cross-block register residency, and legacy route consolidation
remain incomplete. The 128-block reference case reduced actual frame
allocation from 3,088 to 48 bytes and text from 10,802 to 5,770 bytes;
360 random graphs and 107,139 path-oracle checks verify cell liveness.
Native verification stays at 1/10. Total **83.5/100**.

Cycle 65 adds **2 points** to CFG/optimization/liveness/allocation:
nominal SSA identities, exhaustive operand projection, certified
edge-sensitive fixed point and program-point/call liveness (0.75);
exact-type interval coloring and explicit physical maps spanning
heterogeneous blocks, independent logical-owner replay (1.0); production
driver integration, including pre-DSE frame consistency and overlapping
phi transfer validation (0.25). The arithmetic reference stress fixture
shrinks from 16,016 to 32 bytes of stack, and a heterogeneous CFG uses 12
rather than 156 homes. Global *register* residency, pressure eviction,
call-save allocation, explicit phi coalescing, and route consolidation
remain incomplete. Native verification stays at 1/10. Total **85.5/100**.

Future reports should give the current total, points changed and why.
Uncertainty is substantial (roughly ±8 percentage points); use the
coverage ledger and outstanding gates, not the estimate alone, to decide
what to implement next.

Cycle 66 adds **1.5 points** to CFG/optimization/liveness/allocation
for source-route consolidation. Admitted scalar and closed EffectSSA /
RuntimeHIR executables now use the same typed layout, lowering, audit,
emission and ELF publication as TypedCFG. Nominal cross-block values
are explicit handoff arguments derived from certified effect liveness.
Raw proof-artifact object entry points and the kernel pipeline still
require migration; the independent source-to-adapter semantic proof and
native compiler run are open. No native verification credit is added.
Total **87/100** (subjective, not a measured percentage of Nytrix).

Cycle 67 adds **1 point** to CFG/optimization/liveness/allocation.
The default canonical typed executable emitter now allocates a fixed
callee-preserved GPR bank across all blocks of admitted word-only
functions. It independently checks the register-to-home map and actual
save/restore and move envelopes. Other word homes use a bounded volatile
write-back cache with farthest-next-use eviction, dirty writeback and
independent symbolic replay through all split boundaries. Unknown,
mixed, pointer and variadic streams keep the previous route. General
per-SSA-segment physical coloring, mixed/SIMD global residency, phi
coalescing and kernel proof-artifact migration remain open. No native
verification credit is added. Total **88/100** (subjective).

Cycle 68 adds **0.125 point** to the deliberately fixed CFG/optimization/
liveness/allocation rubric. The admitted mixed machine stream now supports
separate nonvolatile word/pointer and caller-saved scalar/V128 banks,
exact typed home synchronization, clobber-aware calls, mixed opaque
effects, and checked split word caching. General V256 global pairs,
per-SSA-segment interference and register phi coalescing are still open.
The 6,000 new reference CPU comparisons and 45/45 available regressions
do not evaluate native Monad. Total **88.125/100** (roughly 88.1%;
subjective). The native category remains 1/10.

Cycle 69 adds **0.0625 point** to the fixed CFG/optimization/liveness/
allocation rubric for atomic whole-function V256 I64/F64 pair ownership,
exact two-half synchronization, independent pair-transition replay and
canonical copy/phi integration. A single pair can occupy XMM8/9; this
is not general SSA interference coloring or register phi coalescing.
The restored historical test helpers/examples recover coverage, not
native evidence. 14,528 new hardware/independent C ABI comparisons
passed; 45/45 available campaigns pass, but historical suites 32, 33 and
37 remain absent and native evaluation is blocked. Total **88.1875/100**
(roughly 88.2%; subjective). Native verification remains 1/10.

Cycle 70 adds **2 points** to arithmetic/FP/SIMD/selection: 1.0 for
the checked signed/unsigned V128 and V256 qword DIV/MOD family with
exact per-lane fault and literal/copy/splat policy; 0.5 for independent
saturating qword shift counts and the certified uniform power-of-two
AVX2 quotient/remainder route; 0.5 for independent BMI1/BMI2 features,
checked GPR register/memory field forms, explicit legacy fallback and
block-local low-bit recognition. The remaining math intrinsics,
full conversion and exact fused fallback are not implemented. This is
a subjective work-package reestimate, not native certification.
385,917 new reference CPU comparisons, 432 expected faults, 160 GNU
encoding checks and 11 admission rejections were exercised. Native
verification stays at 1/10. Total **90.1875/100** (roughly 90.2%).
Only 0.8125 further points of non-native rubric credit remain. Nine
points require actual host/toolchain evidence and cannot be
earned merely by adding more source or Python tests.

Cycle 71 adds **0.3125 points** to arithmetic/FP/SIMD/selection:
0.25 for the represented scalar unsigned and signed/unsigned packed
conversion matrix, independent bit/rounding models, portable and
AVX2 selectors and exact-only folding; 0.0625 for bounded scalar
x87 trig with explicit range/special-value handling. Full-range
correctly rounded trig, specialized conversion forms and exact
non-FMA fallback remain open. The 1,040,640 conversion comparisons,
25,440 trig comparisons, independent C ABI and FP state campaigns
are reference evidence, not native evaluation. Total **90.50/100**.
Only 0.5 non-native rubric points remain; the remaining nine native
points require the actual source roots, host compiler and bootstrap/
differential validation.
