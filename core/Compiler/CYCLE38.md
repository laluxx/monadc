# Cycle 38 — Nytrix literal multiplication and Boolean materialization

## Scope and implementation

Continue the concrete migration from CYCLE37.md, using actual selected
Monad operations and the same verified backend, not a C emitter hidden
behind an FFI. This turn adds 832 Monad lines (35 removed; net +797),
of which 354 are new native-host canaries in the test module. The code
base, reference suite and cycle ledger travel together in the delta.

### 1. Scalar multiplication, not a new source shift contract

Nytrix source anchors: `backend/mach/arch/x86/object64.c`
`mach_mul_preg_imm_from_preg`, the multiply/shift folding paths,
`mach_imul_preg_preg_imm` and the memory operand helpers.

New `Target.X64.LiteralMultiply` is the plan owner for one-instruction
constant products. `MultiplyLiteral64 dest operand literal` in the
canonical ISA computes the same ordered Mul expression as the original
allocated operation. The source is independent of the destination.
The product plan is shared by the direct byte encoder, Intel text
renderer and experimental AT&T textual bootstrap.

| Value / operand | Selected form |
|---|---|
| register × 0 | MOV immediate zero (32-bit destination zero-extends) |
| register × 1 | MOV register; bootstrap may omit an in-place identity |
| in-place register × -1 | NEG |
| in-place × 2^k, 1 ≤ k ≤ 62 | SHL with exact count |
| in-place × INT64_MIN | SHL 63, equivalent modulo 2^64 |
| register × 3, 5, 9; profitable base | LEA with base + scaled index |
| register × signed32 fallback | three-operand IMUL, no preliminary copy |
| owned memory × signed32 | three-operand memory IMUL, no separate load |
| wide non-power literal | old full-width materialization + register IMUL |

RSP is never used as a SIB index; R12 uses REX.X. RBP and R13 would
require disp8=0, so prefer the shorter IMUL there. Counts are obtained
by a bounded exact power search, not masked or truncated. The positive
literal 2^63 remains illegal even though the signed MIN value has that
bit pattern. The plan does not choose a wide immediate for an x86 IMUL
form. A memory source is read even for factor zero: frame ownership and
the input-read contract are preserved.

The selector recognizes literal RHS before the general two-address
accumulator path to avoid forced aliasing, unnecessary copying and
secondary scratch use. The effect compiler folds owned memory operands
directly. The textual bootstrap uses memory IMUL for local/parameter
homes and the shared register-product plan for an already materialized
RAX, falling back only when needed. The source primitive table is
unchanged: general ShiftL/ShiftR, rotates and division remain rejected.
A future cycle must define their signedness, count and trap semantics
before admitting them. No unrestricted pointer access is introduced.

### 2. Boolean materialization

Nytrix source anchor: `mach_movzx_preg_preg`.

The canonical selector and effect lowerer now emit
`CMP; SETcc; MOVZX dst32,dst8` rather than
`CMP; MOV dst,0; SETcc`. The latter remains legal for previously
verified programs.

`ZeroExtendLowByte64` writes the full register via the architectural
32-bit zero-extension rule. It reads a low-byte register (including
SPL/BPL/SIL/DIL and R8B–R15B), preserves flags and has a precise separate
destination. The symbolic interpreter removes a genuine SETcc partial
write to recover its canonical Boolean; arbitrary byte sources retain
an exact BitAnd 255 expression. The concrete interpreter uses the low
byte remainder; independent expected-write uses the canonical bitwise
AND. The footprint and exact capture laws have been extended.

### 3. Flag contract and independent validation

Arithmetic conclusions are word values, not EFLAGS promises. The
MultiplyLiteral64 abstraction kills flag knowledge for every plan
(including MOV and LEA which physically preserve it); this is a
conservative refinement of the old Multiply64 semantics. A following
SETcc needs a fresh CMP and a branch needs a fresh TEST. No consumer
may read a stale condition merely because a particular multiplication
encoding happens not to modify flags. MOVZX, in contrast, explicitly
preserves the valid incoming flags. The same discipline is implemented
in symbolic, concrete, expected-write, footprint, and finite-map witness
readback. The source Mul expression preserves original operand order;
arbitrary algebraic equality is not assumed by the selector.

### 4. Validation evidence

Run from the root containing Compiler/:

```sh
python3 -B Compiler/Test/Reference/optimize_cycle38.py
python3 Compiler/Test/Integration/check.py --root . --json validation38.json
python3 Compiler/Test/Integration/native.py --compiler /path/to/monadc \
  --require-native --grow --count 128 --corpus .compiler-state/corpus38
```

The independent Python plan model produces actual instruction bytes,
compares them to GNU as/objcopy/nm, and executes the raw-byte functions
on AMD64 using a shared-library harness. The oracle uses unsigned
modular arithmetic and signed comparison in Python. Callee-saved GPRs
are preserved in the fixture wrappers; RSP/RBP are tested by assembler
comparison rather than freely clobbered during execution.

- 16,400 GNU assembler comparisons, including 256 equivalent MOV
  forms with the opposite valid ModR/M direction.
- 8,697 unsupported literal/operand combinations rejected by the
  reference plan.
- 223,936 full-width product/source-preservation observations across
  6,998 executed functions.
- 15,876 raw full-register Boolean/flag observations.
- Illustrative 3,807 products: 35,100 → 22,266 instruction bytes
  (36.6% reduction versus the Cycle 37 model for this fixture mix).
- Sixteen Boolean materializations: 148 → 120 instruction bytes,
  excluding CMP in both models (18.9% reduction).
- 84 additional end-to-end Monad source fixtures exercise nonconstant
  parameter products with signed boundaries and wide powers. Default
  total: 195 fixed + 32 generated = 227.

The reference numbers are not native Monad compilation or measured
compiler-wide speed improvements. The actual `Compiler.Test.X64.LiteralMultiply`
laws exercise the real Monad selector, encoder, semantic interpreters,
effect pipeline and bootstrap when evaluated by a native host. The
supplied distribution still lacks a native compiler host and historical
Cycles 32/33 files; source-path checks cannot verify type checking.

The full validation harness retains all historical suites: 29 source
roots pass, three are inherited blocked roots; 15 reference suites pass
and two historical suites are absent. All 32 native host checks and 410 native law evaluations remain blocked.
The integration harness intentionally reports failure until its mandatory
missing historical and native requirements are fulfilled.

### 5. Cycle boundaries

No source routines outside the canonical backend, effect route, and
experimental bootstrap are rewritten. General branch relaxation is
next: Cycle 37's RelativeEncoding is already available, but canonical
layout remains rel32. No changes to the historical duplicate backend,
external API, runtime/GC, source shift legality or register allocation.

The persistent migration timeline is in NYTRIX-PORT.md. Apply the archive
from the directory containing Compiler/ after Cycle 37. Only added or
changed files are included; no deletions or generated binaries.
