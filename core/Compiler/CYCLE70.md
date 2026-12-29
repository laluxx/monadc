# Cycle 70 — exact packed integer arithmetic and BMI selection

## Raw Monad implementation

The work is based on Nytrix's mach_vector_ymm_div_const_i64,
mach_vector_ymm_shr/shl, mach_bmi2_shift_preg, and
mach_lowbit_group/clear, in backend/mach/arch/x86/object64.c, and
independent feature admission in object/features.h. It is an
algorithmic port into the existing checked Monad backend, not a C
embedding, a separate backend, or an exact clone of all source modes.

- **IR.QwordVector.mon** specifies canonical packed bit patterns, exact
  lane count/width checks, lane extraction/assembly, word signed and
  unsigned division/remainder (including zero and signed-min/-1
  traps), and unsigned saturated per-qword variable counts.
- **Target.X64.QwordVector.mon** implements a portable SSE2/GPR route
  and AVX2 route. On all targets arbitrary variable divisors read
  exactly two/four scalar lanes; all result halves stay in XMM
  registers until the entire operation succeeds. DIV/IDIV fault
  behavior is intentional. Constant divisors reuse the Cycle 52
  independently certified reciprocal plan for each lane. Uniform
  safe powers of two use the AVX2 packed shift or broadcast mask and
  signed-magnitude/sign restoration; other constants, zero, signed
  -1, and nonuniform lanes keep the scalar route. SSE2/AVX fallback
  saturates full unsigned shift counts with an explicit compare/CMOV,
  not CL masking. AVX2 uses W=1 VPSLLVQ/VPSRLVQ and a sign mask for
  arithmetic shifts. No external helper or temporary stack store.
- **Target.X64.BMI.mon**: BMI1 BLSI/BLSR/BLSMSK GPR register/memory
  group forms; BMI2 SHLX/SARX/SHRX with count in VEX.vvvv, extended
  registers and checked ModRM/SIB fields. AVX OS state is irrelevant
  to BMI; CPUID leaf 7 is independently required. Unsupported forms
  are rejected or use the existing portable word sequences.
- **Pass.ScalarFP.LowBitSpecialize.mon**: matches immutable SSA source
  patterns x & -x, x & (0-x), x & (x-1), x ^ (x-1),
  and x - isolate(x) including commuted bit operations. The
  original definitions remain evaluated, and the replacement only
  reads the original outer operand. This is conservative selection,
  not a claim of whole-tree dead definition removal or arbitrary
  multi-block idiom fusion.
- Both represented scalar and canonical TypedCFG lowerers thread
  literal and origin facts. Audit requires exact typed private homes
  and declared qword width. Local allocation pins address-requiring
  inputs; mixed effects synchronize selected homes in 16/32-byte
  units and inventory XMM0/10/14/15 scratch. Raw tests include
  feature gates, encoding, literal and idiom specialization, model,
  home/type/effect checks and a native ELF replay obligation.

The new source consists of **1,077 Monad lines added, 14 removed**
across 20 .mon files, including native Boolean obligations.
Reference code and Markdown are not counted in those numbers.

## Reference verification

Compiler/Test/Reference/optimize_cycle70.py uses real AMD64 CPU
execution via independently replayed canonical objects/static link
and RX-mapped code. The tests cover split SSE2, AVX and AVX2;
stack/global/global+cache allocation; BMI independently off/on;
dynamic and literal/copy qword DIV/MOD; explicit constant forms;
uniform negative, high-bit and positive divisors; full 64-bit counts;
direct low-bit operations and idioms; hot global V256 pair sync;
previous straight-line emitter and ordinary executable ELF exit.
It checks:

- 385,917 CPU lane/word/result comparisons;
- 432 isolated expected SIGFPEs with shared output unchanged, including
  divide by zero and signed-min/-1 in the final lane;
- 160 GNU assembler byte comparisons over BMI extended-register and
  indexed memory forms and packed variable shift encodings;
- 11 malformed type/literal/home rejections.

The source-based reference is separate from the Monad implementation:
the native monadc runner, additional Builtin/Data roots and original
historical reference suites 32, 33 and 37 are absent. Native
type-check/evaluation, self-hosting and direct Nytrix-vs-Monad native
differential execution remain **blocked**. No native verification
credit is claimed. The Cycle 47 reference oracle was extended for the
new explicit word operations rather than skipping them.

## Progress

Fixed engineering estimate 88.1875 → 90.1875 / 100 (+2.0 points):
1.0 for vector DIV/MOD and exact constant-lane support, 0.5 for
saturating variable shifts and packed uniform power-of-two selection,
0.5 for BMI feature/field/selection and safe low-bit idiom recognition.
The remaining non-native rubric space is 0.8125 points, whereas 9
points depend on native evidence. The score is a rough work-package
estimate, not a measured percent of native parity. Math intrinsics,
full conversion coverage, native runtime and proof/artifact-route
consolidation remain open.

Apply from the parent directory of the existing Compiler/ tree
after Cycle 69, not on the original Cycle 68 archive:

    tar -xzf Compiler-cycle70-delta.tar.gz
    python3 Compiler/Test/Reference/optimize_cycle70.py
    python3 Compiler/Test/Integration/check.py --root . --ui plain
