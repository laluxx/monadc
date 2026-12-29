# Cycle 53 — typed external pointer memory and VSIB gather

Base: verified Cycle 52 (536 files). This is an incremental delta rooted at
`Compiler/`, not a replacement tree. All native sources are written in Monad
against the existing typed SSA/CFG, register allocation and ELF layers.

## Native implementation

- **IR.PointerMemory / IR.ScalarFP:** distinct `ScalarPtr` type; pointer/word
  conversion is explicit. Only the null pointer is admitted as a direct
  pointer literal. Signed-disp32 scaled address arithmetic uses the x86-64
  modulo-2^64 address model with scales 1, 2, 4 and 8. Word arithmetic
  otherwise rejects pointers. Pointer copy, internal direct calls, phi
  edges, returns and typed private cells use the existing typed machinery.
- **Target.X64.PointerMemory:** exact representation-width external reads
  and writes for I64, PTR, F32, F64, all existing V128 lane shapes and both
  V256 lane shapes. Unaligned scalar MOV / SSE2 MOVDQU and whole YMM
  VMOVDQU paths; split XMM fallback for V256 under legacy SSE2. Narrow
  8/16/32-bit loads sign- or zero-extend to I64; narrow stores write only
  the low requested byte count. Check REX, low-byte register selection,
  SIB, disp8/disp32 and 15-byte instruction limits. Stores first snapshot
  the entire source value, then write the external destination, and
  return the original address as their result.
- **Pointer gather:** four arbitrary signed i64 byte offsets (including
  negative, unaligned and repeated offsets) relative to a caller-provided
  pointer. Scalarized lane loads plus MOVQ/PUNPCKLQDQ work under baseline
  SSE2. In automatic mode an observed AVX2 target uses VPGATHERQQ,
  VEX.W=1 and a destructive all-ones mask. The VSIB builder permits YMM4
  (unlike scalar SIB's no-index sentinel), handles extended base/index/
  destination bits, special base displacement rules, all four scales,
  and rejects register overlap between index, mask and destination.
  The source-facing gather uses scale 1, i.e. *byte* offsets. An explicit
  scalarized policy preserves the baseline strategy on every target.
  Automatic mode falls back to scalarized loads without AVX2. Both
  paths preserve XMM low/high publication and upper-state invariants.
- **ABI, lowering and allocation:** pass and return PTR in the integer
  register/stack bank, including seventh and later integer arguments;
  typed word/ptr casts preserve bits, and both straight-line SSA and
  actual CFG compilation share external-memory selection. External
  macro inputs remain canonical typed homes: the vector allocator marks
  store/gather operands opaque, with the result captured by the existing
  allocator and spill policy. No changes to the earlier word/kernel
  driver are claimed.
- **Independent audit:** exact pointer representation, input home type and
  width, negative RBP-home shape, per-CFG-block scope, and idle call
  state. `Pass.ScalarFP.MemoryAudit` extracts the source-authorized
  external effect schedule and compares it against the proposed machine
  stream, checking operation kind, type, offsets, extensions, policy and
  homes and preserving order relative to direct calls. A duplicated,
  omitted or substituted raw operation cannot pass this gate. CFG
  prologues cannot contain external-memory operations. Ordinary
  frame-memory instructions still reject arbitrary address shapes.
  This is structural authorization, not a proof of complete numerical
  equivalence or of the provenance of runtime pointer bits.

### Raw memory contract (important)

The programmer/caller supplies live readable/writable memory of the
requested extent and ensures it does not alias compiler-owned activation
records. A PTR is not a capability, and explicit word-to-pointer conversion
does not validate the address. These operations are little endian,
non-atomic and intentionally unsafe; faults remain architectural
faults. Gather defines results for valid addresses only. The order of
faulting lanes and partially completed vector writes is not specified.
There is no runtime bounds check, general pointer provenance, allocation
or garbage collection here. The Cycle 51 bounded private gather remains
separate and keeps its checked offset/UD2 semantics.

Reference JSON examples:

```json
{"op":"poffset","base":["p",0],"index":["p",1],"scale":8,"disp":-16}
{"op":"pload","type":"i64","base":["v",0]}
{"op":"pstore","type":"i64","base":["v",0],"value":["v",1]}
{"op":"ploadsmall","width":2,"signed":true,"base":["p",0]}
{"op":"pstoresmall","width":4,"base":["p",0],"value":["p",1]}
{"op":"pgather","policy":"auto","base":["p",0],"offsets":["v",0]}
```

These illustrate separate expressions, not one JSON document. Source
types are checked before selection; V256 offset values are `v4i64`.
The reference scalar driver uses `--feature sse2-packed` for the
portable vector route or `--feature auto-vector` for observed AVX/AVX2
selection. Wide ABI parameters/results still require usable AVX.

### Supplied Nytrix backend consulted

`backend/mach/arch/x86/object64.c`: scalar indexed packing around 12327,
LOAD/STORE/LEA switch regions 20235/20458/20596, and GATHER_I64 AVX2
selection and destructive VSIB mask around 21291. `machine64.c`: typed
gather lowering around 4605 and pointer/memory paths. The implementation
uses Monad's own typed home admission, shared address fields, VEX helpers,
and independent effect audit; no C implementation is embedded. Nytrix's
scalarized gather strategy is exposed explicitly; automatic mode selects
the hardware gather under AVX2 instead of relying on an environment
variable.

## Verification

Run `python Compiler/Test/Reference/optimize_cycle53.py`. Independent GNU
assembler and C/CPU validation, not native monadc evaluation:

| Campaign | Result |
|---|---:|
| Pointer arithmetic/narrow semantic observations | 112,000 |
| Malformed source rejections | 23 |
| GNU exact byte comparisons, narrow + SIB + VSIB + LEA | 33,504 |
| Actual CPU campaigns (SSA/CFG, allocated/unallocated, SSE2/AVX/AVX2) | 12 |
| C oracle groups (unaligned copies, overlap, ABI, gather, effects across calls, phi) | 662,016 |
| Guard-page boundary success checks | 420 |
| Invalid-crossing architectural SIGSEGV checks | 420 / 420 |
| Direct closed ELF arithmetic-only executions | 12 / 12 |
| Prior available regression suites, cycles 22–52 | 29 / 29 |

Each C oracle group can perform several checks; these are not claimed to
be a count of individual memory instructions. Fault tests run in separate
processes with guard pages and no core dumps. Both explicit scalar and
automatic gather are exercised; the automatic path is inspected for the
VPGATHERQQ bytes only with AVX2. The call tests check aliased memory
store/call/reload ordering, pointer stack overflow, and pointer returns.
The true CFG tests include a pointer cell and pointer-valued phi.

Strict source inventory: 48 focused dependency closures pass, 3
pre-existing roots remain unavailable (StrengthRuntime, OptimizeCycle32,
OptimizeCycle33). 70 new native Boolean laws were written; across the
inventory 51 native module checks and 993 native laws remain BLOCKED
because the environment lacks the native monadc adapter and complete
core. Prior historical suites ran on the separate replay tree with the
Cycle 37 fixture restored. Cycle 32 and 33 scripts remain unavailable.

**No native Monad compilation or execution is claimed.** The reference
programs execute real emitted AMD64 instructions and validate behavior
against independent oracles, but cannot substitute for typechecking the
raw Monad port using the user's own monadc and core.

## Status

NYTRIX-PROGRESS.md moves from 65/100 to 69/100 (+1 typed encoding, +3
memory/ABI) under the fixed scoped rubric. No new credit for native
verification. Next: symbol/global storage, data relocations, external and
indirect calls, variadic/aggregate ABI, and remaining math/feature
intrinsics. Typed address-folding optimization and provenance-aware
memory optimization are deliberately left open.
