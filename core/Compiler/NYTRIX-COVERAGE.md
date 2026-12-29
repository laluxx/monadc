# Nytrix x86 port: source-to-target coverage ledger (cycle 71)

Scope: the supplied Nytrix `backend/mach/arch/x86/` and
`backend/lower/machine.h`, not the original compiler's frontend or runtime.
The latter defines the source machine vocabulary; the former has 54,527
physical C/header lines (including comments, blank lines, duplicated
platform and fallback paths). This is an inventory, **not** a percentage
of equivalent functionality. Monad is being ported algorithmically rather
than embedding or mechanically translating C. The checked word/CFG route and the explicit mixed word/scalar/packed CFG
route are real source routes. Cycle 47 unifies expression selection for
the explicit typed route, but the legacy word/kernel route is not retired.

## Machine representation

| Nytrix type/class | Monad route at cycle 55 | Remaining acceptance gate |
|---|---|---|
| I64 / GPR | Word machine IR, direct ELF, typed mixed calls | Legacy CFG consolidation and full general ABI |
| F32, F64 / FPR | Cycle 45 SSE2, bit-pattern source, XMM homes | Mixed CFG admitted in cycle 47; Cycle 50 local register residency; Cycle 52 fused scalar FMA3; Cycle 71 bounded scalar x87 sin/cos |
| V128_I64, V128_F64, V128_F32 / VECTOR | Cycle 46 SSE2, lanes, masks, direct ELF and SysV XMM ABI | Mixed CFG admitted in cycle 47; Cycle 50 mixed local allocation; Cycle 51 qword folds; Cycle 52 packed FMA3; Cycle 53 unaligned raw external vector memory; native verification pending |
| V256_I64, V256_F64 | Cycle 48 local 32-byte typed cells/homes/phis, split-XMM fallback, guarded AVX/AVX2 YMM selection and cross-half operations; Cycle 49 named SysV YMM/stack arguments and YMM0 results | Cycle 50 local pair allocation; Cycle 51 byte sum/popcount/private gather; Cycle 52 F64x4 FMA3; Cycle 53 unaligned V256 pointer memory, split/AVX2 gather; native verification pending |
| PTR | Cycle 53 distinct ScalarPtr, explicit bit casts, scaled offset, raw load/store and signed-byte-offset gather; SysV pointer GPR/stack/return; Cycle 54 named function addresses and callback targets; Cycle 55 global data-symbol addresses; Cycle 59 address-only bounded aligned storage and BSS symbol addresses; Cycle 60 local-exec TLS address values; Cycle 61 freestanding initial-thread TLS | Pointer provenance/bounds, multi-thread TLS runtime lifecycle and full ABI |
| FLAGS | Existing compare/branch/SETcc machinery | I64 branch conditions and scalar/packed compares; cross-block flags liveness pending |
| Frame, virtual/physical register, block, symbol, immediate, reloc operands | Word and mixed typed CFG / checked frame and x86 address fields / closed ELF; Cycle 54 PC32 function symbols and PLT32 direct calls; Cycle 55 distinct data contracts, STT_OBJECT, absolute64 data relocations; Cycle 59 NOBITS storage and multiple absolute64 fields; Cycle 60 STT_TLS and TPOFF32 with explicit zero addend; Cycle 61 standalone mixed relocation replay and PT_TLS | One unified machine IR, PIC/GOT |

## All machine opcode groups in machine.h

"Slice" means at least one source-facing implementation exists; does not
mean all Nytrix types or modes are accepted. "Pending" means not established
by this port. Native Monad compile/evaluate gates are pending throughout.

| Opcode(s) | Delivered slice / status | Missing coverage |
|---|---|---|
| NOP, COPY, CONVERT | Word copy/encoding, scalar casts, vector reinterpret and copy; Cycle 53 explicit pointer/word casts; Cycle 71 scalar unsigned FP/word conversion and V128/V256 signed/unsigned qword/double conversion, exact folding, portable and AVX2 selection | Further width/shape and cross-bank specializations; native verification |
| LOAD, STORE, LEA | Word memory/address encodings, private typed cells, SIB/RIP/disp checks; Cycle 53 raw scalar/packed/wide pointer load/store, signed/unsigned subword loads, scaled LEA and structural external-effect audit; Cycle 54 RIP-relative function address; Cycle 55 typed global loads, writable stores and data addresses across all represented widths; Cycle 59 bounded variable-size/aligned raw storage and checked pointer fields; Cycle 60 FS:0 local-exec TLS address/load/store and exact effect replay; Cycle 62 GOTPCREL global/function addresses and GOTTPOFF initial-exec TLS typed access, separate model effects; Cycle 63 general-dynamic TLS resolver macro, exact pair, call-clobber allocation barrier and GD-to-LE relaxation | Freestanding multi-thread TLS runtime, local-dynamic/TLSDESC, provenance and general memory optimization, address folding |
| ADD, SUB, MUL | Word ALU and literal multiply, SSE scalar and packed; full modular lane products | Wider allocation and specialized instruction selection |
| DIV, MOD | Signed/unsigned word division and remainder; Cycle 52 checked exact constant plans, trap-preserving hardware fallback and local literal/copy specialization; scalar and packed FP divide; Cycle 70 V128/V256 qword signed/unsigned division and remainder, per-lane scalar fallback, certified constant lane plans, AVX2 uniform power-of-two fast path | Other vector lane widths and native verification |
| AND, OR, XOR | Word and packed bitwise; Cycle 70 typed low-bit isolate/clear/mask and local BMI1 idiom selection | Wider allocation and general memory |
| SHL, SAR, SHR, ROR | Word variable/immediate shifts and rotate; V128 integer immediate shifts incl qword SAR fallback; Cycle 70 BMI2 word shifts and V128/V256 per-qword unsigned saturating counts with AVX2 variable shift and arithmetic reconstruction | Other vector lane widths and remaining global vector allocation |
| ROR32, BSWAP64, BSWAP32 | Cycle 47 explicit word forms, zero-extending 32-bit results, GNU assembler and real CPU comparisons | Legacy route consolidation and additional selection optimizations |
| FMA | Cycle 52 explicit scalar F32/F64, packed 128 F32/F64 and 256 F64 FMA3 add/sub/negative variants; CPUID FMA and usable AVX state required; unavailable targets explicitly rejected | Native verification, additional instruction forms and a portable exact fused fallback if required |
| SQRT | Scalar and V128 floating-point | Global fast-path selection and cross-block typed allocation |
| SIN, COS | Cycle 71 guarded x87 scalar F32/F64 approximate intrinsics; signed zero and explicit canonical NaN outside accepted domain | Full-range reduction, correctly rounded libm, native FP environment verification |
| SHUFFLE | V128/V256 half-local dword immediate, four-qword cross-half permutation, insert/extract/splat | Remaining specialized Nytrix shuffles and selection optimization |
| SELECT, CMP | Word flag/comparison machinery; scalar ordered/unordered comparisons; V128 signed/unsigned and floating masks, bit-select | General lane selection, full predicate taxonomy and typed flags liveness |
| CALL, RET | Word and typed scalar/V128/V256 closed direct SysV ELF; six GPR/eight shared XMM/YMM bank, 32-byte V256-overflow alignment, direct YMM return and Cycle 53 pointer GPR/stack/return ABI; Cycle 54 fixed-prototype external ET_REL calls, indirect call via R11, exact argument-home replay; Cycle 56 scalar variadic caller and callee, direct/indirect calls, float promotion and AL; Cycle 57 natural scalar-field records (flat ≤64 bytes), atomic INTEGER/SSE register assignment and rollback, MEMORY arguments, mixed returns and sret, checked import/export/address adapters; Cycle 58 aggregate variadic direct/indirect caller and export adapters with AL from actual register occupancy | Nested/packed/extended aggregates, remaining variadic types, full dynamic linking and Win64 |
| BR, BR_IF | Word CFG relaxation/loop alignment; Cycle 47 typed block parameters, fixed rel32 edges, dependency-based parallel copies with replay | Global typed liveness, cross-edge residency and mixed-branch relaxation/alignment |
| TRAP | Word hardware divide fault; explicit typed CFG UD2 | General exception/error policy |
| INLINE_ASM | Pending | Explicit side-effect/clobber admission; arbitrary unsafe raw bytes must not bypass checks |
| INTRINSIC | Pending general dispatch | Typed target intrinsics and exact feature requirements |
| REDUCE_ADD | V128 i64x2/f32x4/f64x2 and V256 i64x4/f64x4 (ordered scalar addition for FP) | Additional Nytrix opcode/rounding variants |
| VA_SAVE, VA_START, VA_ARG | Cycle 56 scalar SysV register-save area (176 bytes), activation-owned 24-byte descriptor, named-prefix GP/FP offsets and overflow cursor, typed i64/ptr/f64 reads, reset and C descriptor interoperability; Cycle 58 aggregate cursor reader with atomic GP/SSE capacity selection, exact chunk transfer, named spill skipping including sret; raw transition model and independent va_copy descriptor snapshots | Extended/nested/packed/vector types, cursor lifetime safety, native verification |
| VSHR | V128 and V256 qword immediate logical shift (SSE2/AVX2), count saturates | Exact source opcode mapping, wider lane shapes and global allocator |
| POPCOUNT64 | Cycle 47 full-width baseline SWAR; Cycle 51 CPUID-gated POPCNT register/memory forms and explicit low32 source | Legacy idiom fusion and remaining route integration |
| VBYTE_SUM, VPOPCOUNT32 | Cycle 51 exact qword semantics, SSE2 SWAR/PSADBW and AVX2 VPSHUFB/PSADBW; full64 extension | Legacy idiom fusion and native execution gate |
| GATHER_I64 | Cycle 51 guarded private gather; Cycle 53 external pointer gather of arbitrary signed byte offsets, SSE2 scalarized path and observed AVX2 VPGATHERQQ (checked VSIB) | Provenance, native verification, remaining legacy integration |

## Backend subsystem anchors

| Supplied source file | Lines | Port work |
|---|---:|---|
| backend/lower/machine.c | — | Cycle 47 dependency-driven parallel-copy resolver, identity elimination, typed cycle temporaries and symbolic origin replay |
| object64.c | 28,029 | Cycles 37-63 compact forms, rel8/32, direct calls, divide, scalar/packed moves and arithmetic; local AVX/AVX2 and SIMD256 admitted; named wide ABI in Cycle 49; Cycle 51 qword folds, POPCNT, guarded private gather; Cycle 52 FMA3 and certified reciprocal division; Cycle 53 typed pointer memory and signed-byte-offset gather; Cycle 54 staged indirect R11 calls and code-address PC32; Cycle 55 typed fixed-size initialized global data, separate function/data contracts; Cycle 56 scalar variadic AL, VA_SAVE/VA_START/VA_ARG; Cycle 57 natural-record by-value adapter classification, rollback, private frame copy, sret and mixed returns; Cycle 58 aggregate variadic promotion, AL, cursor reads and descriptor copies; intrinsics and broader selection remain |
| machine64.c | 12,658 | Integer local optimizations, calls/liveness, dead stores, frame work ported in slices; typed block parameters and edge transfers in Cycle 47; legacy consolidation and complete allocator still needed |
| object.c | 6,632 | Integer/scalar/x86 form selection in slices; i386 compatibility remains |
| format.c | 4,672 | Canonical ELF64 object + closed executable; Cycle 54 mixed PC32/PLT32 relocations and portable host-linkable external calls; Cycle 55 .data/.rodata, STT_OBJECT/R_X86_64_64, RX/R/RW PT_LOAD; Cycle 59 address-only variable-size/aligned blobs, multiple absolute64 fields and canonical NOBITS with compact RW zero-fill; Cycle 60 .tdata/.tbss + STT_TLS/SHF_TLS/TPOFF32 and verified Variant II offset planning; Cycle 61 standalone PT_TLS, compact runtime block and separate read-only template; Cycle 62 GOTPCREL/GOTTPOFF, deterministic closed read-only GOT, GNU PIE/DSO and preemption reference; Cycle 63 TLSGD/PLT32 pair admission, same-length closed relaxation and post-thread dlopen GNU tests; native dynamic ELF generation and broader TLS models, ELF32, x86-64 COFF, Mach-O not established |
| fallback.c | 832 | No blanket fallback parity; SSE2 V128/V256 vector expansions now present, coverage inventory to drive fallback work |
| object/regalloc.h | 950 | Integer homes/preserved regs/liveness in cycles 40-42; Cycle 50 shared block-local FPR/V128/V256 colouring, typed stack spills and clobber barriers; Cycle 64 prefix-compatible frame overlay with separate staging and independent ownership audit; Cycle 65 nominal edge-sensitive SSA-value liveness and exact-type interval spill coloring across heterogeneous CFG blocks, explicit physical map and independent owner replay; Cycles 67–69 bounded word/mixed and atomic V256 global-home residency with exact sync and replay; general per-SSA segment splitting/eviction and explicit phi coalescing pending |
| object/features.h | 148 | Explicit scalar/packed SSE2 and CPUID XSAVE/OSXSAVE/AVX/AVX2 + XCR0 and independent POPCNT, FMA and Cycle 70 independent BMI1/BMI2 admission; other SSE4 and runtime dispatch pending |
| object/home_dse.h | 142 | Word CFG physical-home DSE from cycle 42; typed cells supported in Cycle 47; typed V256 private cells supported; Cycle 64 whole-function certified typed private-cell DSE and entry-zero elimination, exact across all admitted representations; aliasable pointer/global/TLS memory DSE and general vector alias effects pending |
| object/loop_align.h | 73 | Capped loop-target alignment cycle 39; mixed typed CFG uses fixed rel32; relaxation/alignment integration pending |
| payload.h, retpoline.h, fallback.h | 391 | Cycle 54 direct register-indirect CALL admitted; general payload metadata, retpoline/thunk policy and fallback parity pending |

## Completion gate (not a LOC target)

Estimated work-package coverage at Cycle 71: **90.50/100**, subjective scoped
x86-64 backend estimate. See NYTRIX-PROGRESS.md for the fixed rubric.


1. Every machine opcode/type pair either emits valid checked instructions
   or has a documented deterministic feature/type rejection or fallback.
2. One typed CFG/SSA lowering route unifies integer, FP, vector, address,
   calls, branches, phi elimination, liveness, allocation and spills.
3. System V + claimed platform ABIs interoperate bidirectionally with
   independent toolchains, including stack and register overflow.
4. Supported object formats and external relocations round-trip and link.
5. Native Monad compilation, law evaluation, generated ELF execution,
   differential tests against actual Nytrix output, and repeatable
   self-hosting/bootstrapping all pass. Python reference tests are valuable
   but cannot certify native compiler parity.

### Cycle 66 — shared executable backend
The Nytrix register allocator and home layout operate on a common machine
function rather than maintaining a separate scalar and nominal word
executable allocator. Monad now adapts admitted closed EffectSSA and
RuntimeHIR executables into TypedCFG and shares the same typed publication
boundary with straight-line scalar source. This gives the bridged
executables the Cycle 65 certified liveness, spill coloring and edge
scheduler. It does not yet implement general register residency,
interval splitting/eviction or the kernel proof-object migration.

### Cycle 67 — physical GPR residency and split spills

Nytrix `passes/value/regalloc.c` distinguishes call-crossing from
short-lived segments and checks fixed-register clobbers after allocation;
`mach/arch/x86/object/regalloc.h` distinguishes resident and spilled
intervals. The Monad implementation takes a bounded, independently
replayed approach on top of the Cycle 65 certified physical home map:
five callee-preserved global word home colors, exact System V
preservation envelopes, two short-lived volatile write-back cache
colors, next-use bypass/eviction and explicit boundary spills.
Static touch frequency ranks whole-function homes without rescanning
every instruction for every candidate. This is not a full reproduction
of Nytrix's per-vreg segment allocator. Mixed/pointer/variadic streams
fall back, general SIMD global coloring and interference-based register
phi coalescing are still open.

### Cycle 68 — mixed-class register residency

Canonical checked mixed CFGs can allocate exact i64/ptr homes in the
nonvolatile GPR bank and F32/F64/V128 homes in an explicit unused XMM
bank. Machine-effect inventory separates exact private reads/writes,
fixed registers and opaque clobbers. Pointer macros, indirect and
variadic calls, symbol/TLS accesses and narrow/wide operations are
modeled with deterministic fallback on unsupported shapes. Separate
transition audits check exact sync addresses, frame preservation,
original call/relocation identity and word-cache boundaries. Native
law evaluation, V256 global pairs, variadic definition-frame
allocation, general SSA interference/coalescing and general pointer
provenance remain open. See CYCLE68.md.

### Cycle 69 — atomic global V256 register pairs

One exact 32-byte V256 physical home may own both unused XMM8/9
colors as independent low 128-bit lanes. Ranking counts only direct
whole-pair moves; admission rejects half-pairs, overlapping colors,
partial operands and incorrect home types. The canonical typed CFG
emitter rewrites whole loads/stores and copy publication, including
checked cell/phi transfers, and replays both exact memory halves at
opaque barriers. Original opaque arithmetic and relocation envelopes
remain unchanged. The portable reference executes split SSE2, AVX
and AVX2 plus independent GNU C wide ABI callers. General segment
coloring, phi coalescing, partial V256 operands, larger resident banks,
provenance and native verification remain open. See CYCLE69.md.

### Cycle 70 — packed qword division/remainder, shifts, and BMI

Nytrix anchors are mach_vector_ymm_div_const_i64, the packed qword
shift helpers, mach_bmi2_shift_preg and mach_lowbit_group/clear
in object64.c and the feature inventory in object/features.h. The
Monad extension deliberately admits more than the original constant
packed divisor selector: exact dynamic per-lane checked-word semantics
rather than inventing a packed hardware DIV opcode. Uniform certified
power-of-two divisors use AVX2; arbitrary or potentially trapping
lanes take the checked scalar fallback. The output is published only
after all lanes succeed. BMI GPR VEX forms are independent of AVX OS
state. Immutable local origin recognition preserves all original
definitions and the selected operand is already used by the outer
expression, so it does not extend an existing live range. Remaining
native gates and Nytrix-specific specialized optimizations are open.

### Cycle 71 — represented integer/FP conversion and guarded trig

Nytrix's packed qword-to-double high/low mantissa decomposition
is adapted to both signed and full-range unsigned lanes under
the four rounding modes. Portable routes work without AVX2;
converse signed CVTT and unsigned bit decoding preserve explicit
invalid-input semantics. Exact constant folding keeps inexact
and signed CVTT operations. Scalar x87 trig remains approximate
and range-limited, with a deterministic NaN guard and balanced
stack. Further width/shape conversions, full math, exact fused
fallback, native monadc and full-source differential are open.
See CYCLE71.md.
