# Cycle 71 — represented integer/FP conversion and bounded trigonometry

## Raw Monad implementation

The Nytrix anchors are `mach_vector_ymm_i64_to_f64`,
`NYR_MACH_CONVERT`, and `NYR_MACH_SIN/COS` in
backend/mach/arch/x86/object64.c. This is a source-level algorithmic
port into the checked Monad backend, not embedding the C encoder.

- **IR.FloatConvert.mon** specifies the binary32/binary64 IEEE fields,
  signed/unsigned 64-bit conversion, exact natural-number truncation,
  all four rounding directions including ties-to-even, packed
  two/four-qword lane ordering, and the explicit trig domain and
  special values. Signed CVTT returns the signed indefinite on invalid
  input. Unsigned FP-to-word uses UINT64_MAX for NaN/infinity, x <= -1
  or x >= 2^64; (-1,0) truncates to zero. This explicit policy extends
  Nytrix's represented slice; it is not the C undefined-cast contract.
- **Target.X64.FloatConvert.mon** implements high-bit unsigned
  word-to-FP with a sticky-bit half and exact doubling, and unsigned
  FP-to-word via the raw integer exponent/significand decoder. The
  decoder neither consults MXCSR rounding/DAZ/FTZ nor raises FP
  exceptions for invalid or fractional inputs. SSE2/AVX portable
  packed conversions execute each lane with separate XMM14 scratch;
  XMM0/XMM10 retain completed halves. AVX2 signed and unsigned qword
  to double instead uses the high/low mantissa bias decomposition,
  and a zero mask ensures integer zero becomes +0 under every rounding
  direction. The final addition is the only rounded arithmetic.
  No external helper or constant-pool relocation is required.
- Scalar F32/F64 FSIN/FCOS use a bounded, balanced x87 temporary
  with a 16-byte transient stack slot. The integer guard sends all
  nonfinite or |x| >= 2^63 inputs to the canonical quiet NaN, rather
  than returning the unchanged argument on x87 C2. Sin preserves
  signed zeros; cos returns +1. The ambient x87 control word is
  retained and a free incoming x87 stack entry is required by the
  supported SysV contract. This is an approximate hardware intrinsic,
  **not** a correctly rounded or full-range libm implementation:
  x87's limited internal pi precision can make large-argument errors
  significant even within its accepted range. Exception-status flags
  may accumulate during ordinary finite x87 computation.
- **Pass.ScalarFP.FloatConvertFold.mon** and the immutable local
  fact walker fold integer conversion only if the two directed
  rounded endpoints coincide, so no inexact flag is removed.
  Unsigned bit-decoder constants and explicitly guarded trig special
  values also fold; signed CVTT and general finite trig do not.
  No fact is inferred from parameters, private memory, phis or calls.
- Typed scalar and canonical CFG lowering, private-frame ownership
  checks, local vector pinning and mixed register effects now describe
  the new operators. Scalar private inputs must be aligned negative
  RBP homes; wide inputs must have exact 16/32-byte ownership.
  Machine macros only use validated closed relative byte envelopes
  and volatile scratch. The new native Boolean laws exercise
  represented models, admission, fold decisions, exact operands,
  encodings and a dynamic-op canonical ELF replay obligation.

The new source contains **923 Monad lines added, 3 removed** across
13 .mon files, including 31 native Boolean law obligations. These
counts exclude Python and prose.

## Reference verification

`Compiler/Test/Reference/optimize_cycle71.py` exercises actual AMD64
machine code via the separate reference compiler with canonical ELF
objects, verified static linking and RX mappings. The independent
GNU C caller also executes the generated objects through the actual
SysV ABI. Tested on SSE2 split, AVX and AVX2, with stack, global,
global+cache and prior straight-line routes; all four rounding modes;
hot V256 resident pairs; edge and random values.

- 1,040,640 conversion comparisons, including halfway/overflow,
  signed/unsigned, near-zero, NaN and lane-order cases.
- 25,440 approximate trig comparisons against libm on moderate
  arguments, domain-limit and exact special-value tests.
- 57,344 independent GNU C scalar-cast / vector ABI lane comparisons
  and 1,692 FP guard/state assertions and bounded trig calls, including
  unchanged x87 control/TOP/tag and MXCSR, signaling-NaN unsigned
  decode, FTZ/DAZ and all rounding directions.
- 23 GNU assembler field/byte comparisons, 14 exact/nonexact fold
  decisions, 11 malformed type/home rejections, and 3 standalone
  executable ELF exits through a dynamic conversion function.

Clean delta extraction over Cycle 70 was independently tested:
47/47 available historical and new reference campaigns passed;
the three absent campaigns (32, 33, 37) registered FAIL rather than
being counted as passes. 69/72 focused path closures passed, three
were blocked by missing original modules. Whole-tree inventory:
502 module paths, 25 missing internal module names. All 72 native
check roots and 1,556 native Boolean obligations remain blocked, not
passed, because no native adapter/toolchain is available.

The native compiler, additional Builtin/Data roots, and historical
campaigns 32, 33 and 37 are still absent. The path inventory and
reference campaign cannot type-check or evaluate raw Monad. Native
law evaluation, native executable production, independent native
Nytrix differential and self-hosting remain blocked.

## Progress

Fixed scoped engineering estimate: **90.1875 → 90.50/100** (+0.3125
points). Arithmetic/FP/SIMD/selection increases by 0.25 for the
represented conversion matrix and effect-conscious exact folding,
and 0.0625 for bounded trig. This does not claim exact fused fallback,
full-range trig, every cross-bank specialization or native parity.
There are 0.5 non-native rubric points and 9 native verification
points still open. The estimate is not a measured percent of native
implementation or tests.

Apply on top of Cycle 70 from the directory containing Compiler/:

    tar -xzf Compiler-cycle71-delta.tar.gz
    python3 Compiler/Test/Reference/optimize_cycle71.py
    python3 Compiler/Test/Integration/check.py --root . --ui plain
