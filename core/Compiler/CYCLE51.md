# Cycle 51 — Nytrix specialised integer/SIMD operations

Base: exact verified Cycle 50 compiler tree. The delta contains only new
and modified paths, rooted at Compiler/. This cycle expands the existing
native Monad typed scalar/CFG backend rather than creating a parallel route.

## Original Nytrix research

Consulted the supplied C backend:

- `backend/lower/machine.h` lines 135–145: POPCOUNT64 of a low-32
  masked value; VBYTE_SUM is the sum of eight unsigned bytes per qword;
  VPOPCOUNT32 is population count of the **low 32 bits of each qword**;
  GATHER_I64 uses four signed 64-bit byte offsets, with unaligned loads.
- `backend/lower/machine.c` at 6411, 6461 and 7638: pattern recognition
  and lowering of byte-sum and population count idioms.
- `backend/mach/arch/x86/object64.c` at 21226–21420: VPSHUFB nibble
  lookup plus VPSADBW, qword byte sum, scalarized gather packing, AVX2
  VSIB alternative and POPCNT operand encoding.

Ported the operation contracts and algorithmic selection, not the C
source or Nytrix's environment-controlled tuning. Pattern fusion on
arbitrary legacy IR remains future work; these are explicit checked
typed source operations.

## Native Monad implementation

### Per-qword folds
- New target-independent `Compiler.IR.VectorFold` with QwordByteSum,
  QwordPopcountLow32 and QwordPopcount64. Independent bounded digit
  fold semantics and little-endian lane pack/unpack model.
- `VectorQwordFold` (I64x2) and `WideQwordFold` (I64x4) in the source
  IR. Inference checks the exact integer lane representation; no FP
  reinterpretation or horizontal mixing.
- New checked PSADBW opcode. `Target/X64/VectorFold.mon` supplies SSE2
  expansions: repeated mask construction, pair/quartet/octet SWAR,
  unsigned byte reduction against zero. Low32 masks off high halves
  first, ensuring four independent results, not eight dword results.
- AVX2 V256 path generates a 16-entry nibble population count lookup,
  duplicates it in both 128-bit lanes, applies VPSHUFB to each nibble,
  adds byte counts and uses VPSADBW to reduce per qword. All legacy
  literal synthesis completes before loading the YMM input. Scratch
  XMM12–15 and RAX are disjoint from Cycle 50's resident bank.
- Whole-YMM publication follows the existing pair/home and upper-state
  cleanup contract. AVX without AVX2 uses the SSE2 pair fallback.
  Both source and machine frame ownership audits are extended.

### Feature-gated scalar POPCNT
- Explicit CPUID leaf1 ECX bit23 capability, independent of OSXSAVE,
  XCR0, AVX and AVX2. Unobserved or missing capability selects SWAR.
- Added low32 word population count. Full64 remains supported as an
  extension of Nytrix's masked low32 idiom.
- Typed POPCNT register and memory forms use F3 before checked REX and
  ModRM/SIB/displacement fields. The canonical source selector now
  selects a single memory-source POPCNT from the already audited word
  home, avoiding a separate integer load. Fallback loads the full word
  then uses the existing SWAR sequence, with explicit zero extension
  for low32. Original whole-word home ownership remains required.

### Bounded private gather
- `IR/PrivateGather.mon` and `Target/X64/PrivateGather.mon` introduce a
  strict *subset* of GATHER_I64: table is an initialized 32-byte private
  I64x4 home, offset vector is four signed byte displacements. Valid
  offsets 0 through 24 can read all eight bytes, including unaligned
  loads. Invalid offsets have no semantic result and execute UD2.
- Scalarized encoding loads all four offsets to RCX/RDX/R8/R9, emits
  four unsigned CMP/JBE/UD2 guards **before** issuing indexed memory
  reads, then packs qwords into XMM0/XMM10 with MOVQ and PUNPCKLQDQ.
  Uses canonical RBP-based addresses and scale one. Negative signed
  offsets are rejected by unsigned comparison. Only fixed volatile
  GPR/XMM scratch registers are used.
- Both table and offset homes are independently checked in the source
  and physical machine audits and pinned by the allocation pass.
  No arbitrary external pointer dereference or hidden call, no
  reordering of the trap, no raw source-controlled instruction bytes.
  Bounds are architectural safety guarantees; speculative side-channel
  mitigation is not claimed. AVX2 hardware VSIB gather and unrestricted
  pointer provenance remain separate future work.

## Executable reference validation

New self-contained `Test/Reference/optimize_cycle51.py` validates five
capability configurations (SSE2, POPCNT-only, AVX, AVX2, AVX2 with
POPCNT explicitly masked off). Both scalar and typed CFG routes run
with register allocation *enabled and disabled*. Independent GCC C
callers exercise vector arguments and returns, scalar and overflow-stack
parameters, CFG cell and phi handoffs, and scratch-register separation.
C oracle uses unsigned byte and bit loops, memcpy for unaligned gather,
rather than the compiler's algorithms.

| Seed | Trials per case | CPU oracle observations | Invalid gather SIGILL | Malformed admissions |
|---|---:|---:|---:|---:|
| 510051 | 1,024 | 772,096 | 400 | 30 |
| 510052 | 2,048 | 1,544,192 | 400 | 30 |
| **Total** | **3,072** | **2,316,288** | **800** | **60** |

Inputs include all 256 byte patterns, arbitrary 64-bit words, high-only
bit patterns, lane boundaries, duplicate/unaligned gather offsets and
each invalid lane position with signed-negative and extreme offsets.
Feature-off tests inspect actual emitted POPCNT and SWAR instruction
sequences. GNU as independently matches 11,536 instruction/form
sequences (62,332 bytes), including all register triples for VPSADBW
and VPSHUFB, 32/64-bit POPCNT register and memory forms over the complete
register bank and disp8/disp32 boundaries, and whole private-gather
macros. Both campaigns repeated the encoding gate. No AVX execution
takes place without the existing CPUID/XCR0 probe.

Historical replay: all 27 available reference suites 22–50 passed in a
separate replay tree with the previously restored fixtures. Suites 32 and
33 are absent from this distribution. No historic fixtures are included
in this delta.

Native source canaries: 41 Boolean laws, including lane semantics,
encoding bytes, feature gates, type/shape rejection, allocation pinning,
gather bounds and checked source-to-ELF readback on both drivers.
Focused source import inventory: 44 resolved roots, 3 historically
blocked roots. **Native Monad typechecking and law execution remain
blocked** because no installed monadc/bootstrap and complete external
core are supplied here. The actual CPU result is reference code, not
native monadc-generated ELF.

Run:
```sh
python3 Compiler/Test/Reference/optimize_cycle51.py --seed 510051 --rounds 1024
python3 Compiler/Test/Reference/optimize_cycle51.py --seed 510052 --rounds 2048
python3 Compiler/Test/Reference/optimize_cycle51.py --corpus .compiler-state/corpus51 --grow --replay
python3 Compiler/Test/Integration/check.py --root . --no-reference
```

## Source and completion accounting

- New native Monad code and canaries: **791 added lines, 0 removed**;
  480 implementation lines and 311 native canary lines.
- Cumulative gross Monad additions from Cycle 37: **16,090**.
- **Estimated completion: 62/100**, up two points from the retrospective
  Cycle 50 estimate. Fixed rubric in NYTRIX-PROGRESS.md. This is a
  subjective x86-64 backend parity estimate, not LOC parity or a native
  certification claim.

Next work package: general signed/unsigned magic-constant division,
exact FMA feature/admission and fallback contracts, and progress on
typed external memory/VM gather. Keep the same estimate rubric and
strict incremental archive for later cycles.
