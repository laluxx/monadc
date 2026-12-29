# Cycle 45 — scalar SSE2, mixed SysV ABI and directly linked floating-point code

## Concrete port from Nytrix

Reference anchors: `backend/mach/arch/x86/object64.c`:
`mach_load_xmm`, `mach_store_xmm`, `mach_sse_op_mem`,
scalar register-copy/arithmetic forms, `mach_cond_setcc`, mixed parameter
materialization and scalar-to-integer/integer-to-scalar conversions;
`object.c`: scalar moves and conversions; `object/features.h`:
feature-gated target configuration.

This cycle supplies source-facing scalar compilation, not merely an opcode
inventory. The new route uses explicit represented scalar SSA without
changing the existing verified word backend or claiming a kernel theorem.

- `IR/ScalarFPTypes.mon` and `IR/ScalarFP.mon`: binary32/binary64
  precision and predicate vocabulary, explicit signed word representation,
  separate parameter/local source ordinals, exact bit literals, arithmetic,
  square root, comparisons, signed conversions, precision narrowing/widening,
  reinterpretation, typed direct calls and return values. No implicit cast.
- `Target/X64/SSE2.mon`: all 16 XMM registers, typed memory/register
  instruction forms; MOVSS/MOVSD, ADD/SUB/MUL/DIV SS/SD, SQRTSS/SQRTSD,
  UCOMISS/UCOMISD, MOVD/MOVQ, CVTSI2SS/SD, CVTTSS/SD2SI and
  CVTSS2SD/CVTSD2SS. Correct order of mandatory prefix and REX, high-register
  R/B/X bits, existing checked ModRM/SIB/disp8/disp32/RIP helpers.
  SSE2 is a baseline AMD64 profile; explicit feature-off rejection.
- `FPClassify.mon`: independent sign/magnitude bit model of IEEE
  classifications and comparisons, including +/- zero, subnormals,
  infinity and NaNs. UCOMI's unordered ZF/PF/CF result is handled explicitly:
  EQ, LT and LE mask unordered; NE includes unordered; ordered/unordered
  inspect PF. All materialized Boolean results are zero-extended.
- `ScalarABI.mon`: independent System V six-GPR/eight-XMM register banks,
  simple scalar stack eightbytes in declaration order, 16-byte padded
  outgoing size, distinct XMM0/RAX return classes; all XMMs caller-saved.
- `Pass/ScalarFP/Check.mon`: checks lexical dominance, representation
  match, literal bounds, exact whole-module call contracts, unique names,
  feature availability and bounded functions/params/locals. No fabricated
  type witness is trusted at the public driver boundary.
- `Pass/ScalarFP/Lower.mon`: stack-home lowering with incoming snapshots
  and immutable local homes; no persistent XMM value assumed across a
  call. RAX/XMM15 stage overflow arguments without clobbering ABI banks.
  Frame and call adjustments maintain 16-byte alignment. Emits actual
  machine code and canonical PLT32 holes, not an assembly script.
- `Pass/ScalarFP/Audit.mon`: separately checks physical envelope against
  original source: one correct frame, home/incoming/outgoing ownership,
  no callee-saved GPR clobber, balanced outgoing reservations, source call
  order, exact provider stack size. This is a physical-admission check,
  not a completeness or arithmetic-equivalence theorem.
- `Driver/ScalarFP.mon`: checks, lowers, audits and writes canonical
  ET_REL; existing ELF readback and Cycle 44 static linker are reused.
  Closed source entry must be () -> i64. Final verification reconstructs
  objects from source and checks the executable byte layout.

## Practical host compiler

The separately executable Python reference `Driver/scalar.py` accepts
explicit scalar SSA JSON, not the general Monad source grammar. The included
fixture `Examples/Scalar45.json` calls a floating-point function whose
arguments cross GPR/XMM classes and exits with result 42.

From the directory containing Compiler/:

```sh
python3 -B Compiler/Driver/scalar.py Compiler/Examples/Scalar45.json \
  -o scalar-program --ui auto --map
./scalar-program
echo $?  # 42
readelf -h -l scalar-program
```

No GNU assembler or linker is invoked during this compile. Source type
validation, canonical ET_REL readback, static relocation and loader checks
precede atomic publication. Terminal progress uses existing Console;
`--ui plain` disables animation/ANSI, `--ui live` displays progress and
`--feature off` rejects instead of silently generating unsupported code.
Map output stays on stdout; diagnostics stay on stderr.

Scalar JSON function keys are name, params, result, body, return.
Operand ["p",n] selects an original parameter; ["v",n] selects a preceding
local. Types are i64, f32, f64. Literal bits are unsigned exact binary
representations. Supported ops: bits, copy, add/sub/mul/div, sqrt, cmp
(pred eq/ne/lt/le/gt/ge/ordered/unordered), sitofp, fptosi, widen, narrow,
bitin, bitout and call. bitin f32 consumes low 32 word bits; bitout f32
zero-extends. No decimal-literal parser is implied.

## Hardware/reference campaign

```sh
python3 -B Compiler/Test/Reference/optimize_cycle45.py --generated 256 \
  --grow --corpus .compiler-state/cycle45
python3 -B Compiler/Test/Integration/check.py --root .
```

- 16,886 instruction encodings, 106,774 bytes independently matched to
  GNU as/objcopy in each run, covering all XMM/GPR combinations, scalar
  memory operand displacement boundaries, high SIB registers, RIP-relative
  operands, register copies, arithmetic and conversions.
- Two full growth runs (450045 and 450301): 46,324 real CPU numerical
  comparisons (including repeated fixed edge tests) against a separate
  compiled C oracle. IEEE arithmetic, sqrt, ordered/unordered comparisons,
  signed conversions, precision conversion, exact bit roundtrip,
  denormals, infinities, NaNs, signed zeros and selected tests under all
  four MXCSR rounding modes. Arithmetic accepts either NaN payload if
  both results are NaNs; bitcasts must match exactly.
- 512 distinct generated/reordered closed mixed ABI graphs, 14,221
  parameter positions total. Each invokes the emitted executable, then
  tests full return bits and independently invokes a generated callee
  through libffi. 32 graph cases also replace the generated provider
  with independently compiled GNU C code to verify outgoing ABI.
- 28 rejection/CLI checks in each campaign: malformed types, forward
  local reference, missing provider, wrong argument count/type, feature
  off, overflow, entry contract, invalid addressing and atomic CLI.
- Growth writes each pending ABI seed before execution, records failures
  for replay, advances only after the completed campaign. Next seed 450557.
- 44 nullary Monad Bool laws registered for host evaluation.

The C/assembler toolchain is used ONLY by the independent verification
campaign, not the scalar reference compiler or the Monad proposed byte
emitter. The source closure passes with no missing internal dependency
for the new module. The native Monad compiler and Bool evaluator are
not available here. Their checks are BLOCKED; real reference hardware
execution is not native Monad verification. Inherited missing suites
32 and 33 and 25 whole-tree internal module gaps remain.

## Explicit scope limits

This is straight-line explicitly typed scalar SSA. It does not widen
general RuntimeHIR/kernel erasure, provide floating phi/branch/loop
lowering, implement AVX/FMA/vector operations, allocation of persistent
XMMs or variadic/external dynamic ABI. Word arithmetic remains on the
existing word backend. Stack homes favor correctness over optimization.

The actual numeric contract follows legacy SSE2 and the caller's MXCSR.
The independent IEEE comparison model describes normal IEEE mode without
DAZ; alternate flush/denormal settings can change numeric results. The
conversion from float to signed word uses CVTT hardware semantics:
under masked invalid exceptions, invalid/out-of-range input yields
0x8000000000000000; an unmasked exception can trap. It is NOT a checked
mathematical cast. NaN payload propagation is not promised for arithmetic.
The route leaves MXCSR control bits unchanged; status flags may accrue.

## LOC and next gate

Compared with Cycle 44: 1,692 Monad lines added, none removed. Cumulative
gross additions since 37: 9,455. Includes 44 new regression laws; Python,
JSON and prose excluded.

Cycle 46: feature-gated packed SSE2/XMM vectors, vector bit operations and
lane-wise semantics, with no silent AVX promotion. General CFG integration
and XMM register allocation/liveness, then AVX/BMI2, general constant
division and scheduling can follow as separate gates.
