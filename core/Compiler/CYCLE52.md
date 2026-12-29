# Cycle 52 — exact constant division and FMA3

Base: Cycle 51 verified tree (526 files), reconstructed from the supplied
compiler and successive deltas. The incremental payload contains only
changed/new files under `Compiler/`; no prior fixtures or generated objects.

## Native Monad implementation

- **IR.ConstantDiv:** unsigned reciprocal planning with identity, power of
  two, multiply-high, and corrected multiply-high forms. Independently
  validate a proposed plan using arbitrary-natural arithmetic:
  (P \le Md < P+d) and ((2^{64}-1)(Md-P)<P).
  The corrected form represents an extended multiplier as (2^{64}+m),
  computes `hi + ((n-hi)>>1)`, and applies the post-shift. This average
  cannot overflow. The certificate is rechecked at the encoding boundary;
  any rejected proposal uses hardware division.
- **Target.X64.MagicDivide:** RAX input/result, RDX high product, R8 sign
  mask, R9 multiplier/divisor and R10 original magnitude. No callee-saved
  registers or runtime helpers. Signed division uses unsigned magnitude
  plus sign restoration; remainder is `n-q*d` with dividend sign.
  Divisor zero and signed divisor -1 use hardware DIV/IDIV, preserving
  #DE for both minimum/-1 quotient and remainder. Literal bit payloads
  must fit a word.
- **Pass.ScalarFP.ConstantDiv:** checked literal and immutable copy-chain
  facts specialize division/remainder in scalar SSA and independently in
  each typed CFG block. Parameters, phi parameters, cell reads and call
  results are unknown. No speculation, removed source evaluations, or
  propagation across mutable memory. This is not global constant
  propagation or a replacement for the legacy word/kernel optimizer.
- **IR.ScalarFPTypes / Target.X64.FusedFP:** explicit FMA3 213 add, subtract,
  negative-product add and negative-product subtract forms; scalar F32/F64,
  128-bit F32x4/F64x2, 256-bit F64x4. Checked register and ModRM/SIB memory
  forms. Scalar/packed expressions use XMM0, XMM15, XMM14; wide expressions
  load complete 32-byte homes, then publish directly to a home or to the
  allocator's XMM pair. Existing upper-state boundary invariant is kept by
  VZEROUPPER. No contraction of ordinary multiply/add.
- **Feature admission:** FMA CPUID leaf 1 ECX bit 12 AND confirmed AVX
  (XSAVE/OSXSAVE, AVX bit, XCR0 XMM/YMM state). AVX2 is not required.
  Unsupported targets reject explicit FMA at admission/encoding; no
  non-fused approximation. FMA forms are also checked in typed CFG blocks.
- Both typed paths extend their checked frame/body auditing and shared
  vector allocation. Wide FMA operands are opaque address uses, not
  individually register-resident halves.

### Supplied Nytrix anchors consulted

`backend/mach/arch/x86/object64.c`: reciprocal plan and constant
division region around lines 23323–23495; fused instruction selectors
around lines 11449 and 14560. `machine64.c`: integer multiplier
and signed division planning around lines 3253–3305.
The algorithm was reexpressed in Monad's typed vocabulary and existing
checked VEX, address, ELF and allocator layers; no C implementation is
embedded. Signed optimization uses the explicit magnitude approach, not
a mechanical port of Nytrix's signed multiply-high sequence.

## Executable reference validation

`python Compiler/Test/Reference/optimize_cycle52.py`:

| Campaign | Result |
|---|---:|
| Valid nonzero divisor plans (identity/shift/direct/corrected) | 7,185 |
| Reciprocal quotient checks against exact integer arithmetic | 409,545 |
| Source division/rem semantics against independent signed/unsigned oracle | 1,638,180 |
| GNU assembler FMA3 byte comparisons (all register triples, selected SIB/disp edges) | 83,520 |
| Actual division code observations on AMD64, both typed reference drivers | 123,806 |
| Actual closed ELF #DE / SIGFPE checks | 12 / 12 |
| FMA C/libm CPU campaigns (allocated/unallocated, AVX-only/full host, scalar/CFG) | 8 |
| FMA lane comparisons including all 4 rounding modes and CFG cell/phi tests | 2,508,800 |
| Of which true CFG cell/phi observations | 51,200 |
| Prior available campaigns, cycles 22–51 | 28 / 28 |

FMA tests exercise NaN classification rather than exact NaN payload
identity, signed zeros, infinities, finite and subnormal values, and
a distinguishing fused-rounding case. MXCSR sticky-flag equality is not
claimed. Unsupported feature observations and invalid operand
representations are rejected. The prior 28 suites ran on a separate
historical replay tree with the missing Cycle 37 fixture restored;
Cycle 32 and 33 reference scripts were unavailable and not fabricated.

### Native verification status

46 new nullary Monad Boolean obligations in Test.X64.MagicDivide and
Test.X64.FusedFP, including source-to-ELF replay for scalar, packed and
actual multi-block CFG variants. Strict source inventory: 46 focused
closures pass, 3 pre-existing roots are unavailable (StrengthRuntime,
OptimizeCycle32, OptimizeCycle33). 49 native module checks and 923 native
laws across the inventory are BLOCKED; the environment has no native
monadc adapter or complete core. **The Python/CPU tests are reference
evidence, not native typechecking or execution evidence.** The source
requires native verification on the user's actual core.

The fixed rubric in NYTRIX-PROGRESS.md moves from 62/100 to 65/100
(+2 arithmetic/selection, +1 CFG/local optimization). This is a scoped,
subjective estimate, not a LOC ratio. Remaining: transcendental math
intrinsics (SIN/COS), BMI/SSE4, general pointer memory and gather, external
and indirect/variadic/aggregate ABI, remaining formats and verification.
