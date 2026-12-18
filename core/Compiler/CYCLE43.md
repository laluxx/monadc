# Cycle 43 — signed/unsigned division, remainder, shifts and rotations

## Port and admission boundary

Nytrix anchors: `backend/mach/arch/x86/object64.c` scalar shift/rotate
lowering (around the comment "Scalar 64-bit shift/rotate") and signed/
unsigned division and power-of-two lowering around the scalar divide
paths. This is a staged algorithm-level port, with explicit Monad SSA
and x86 instruction forms, not C integration.

Nine explicit operations extend the canonical IR.Operation algebra:

| Operation | Exact contract |
|---|---|
| WordSignedQuot | Signed 64-bit quotient, rounded toward zero |
| WordSignedRem | Signed remainder, sign of dividend |
| WordUnsignedQuot | Unsigned 64-bit quotient |
| WordUnsignedRem | Unsigned remainder |
| WordShiftLeft | Modular left shift |
| WordShiftRightLogical | Zero-fill right shift |
| WordShiftRightArithmetic | Sign-fill right shift |
| WordRotateLeft | Rotate 64-bit word left |
| WordRotateRight | Rotate 64-bit word right |

Every shift/rotate consumes the low six bits of the count, including
negative signed literal counts. Both division result selections trap
on a zero divisor; signed MIN/-1 traps for both quotient and remainder.
The raw divide model also checks overflow for arbitrary 128-bit RDX:RAX.

The older ambiguous Quot, ShiftL and ShiftR remain rejected. The new
operations are admitted through the production **effect SSA → native →
relaxed ELF object** route, not automatically in the historical pure
selector, typed RuntimeHIR signature gate or constructive word proof
layer. No unbounded-Int refinement claim is made.

## New production instructions and plans

* EncodingFields and ISA: REX.W D1/C1 immediate and D3 CL forms for
  SHL/SHR/SAR/ROL/ROR, CQO, F7 /6 DIV and F7 /7 IDIV. Count zero is
  omitted as an exact no-op; invalid unnormalized raw immediate counts
  are rejected. Instruction identity, implicit reads and writes, textual
  assembly, flags/footprint accounting and body admission are updated.
* Pass/Effects/WordArithmetic: direct immediate counts, variable CL counts
  and precisely modeled fixed-register divide. Preserve live RCX by
  copying to R11 before installing CL; read both divide inputs before
  writing RDX, save RDX in R11, capture remainder in RAX, then restore
  RDX before publishing the SSA destination. R10 and R11 are dedicated
  lowering scratch, so no additional frame words or altered allocator
  banks are necessary. Divisor/count operands can reside in RCX or RDX.
* Constant strength reduction: unsigned power-of-two quotient uses SHR;
  remainder uses an exact AND imm32 or paired shifts for wider masks.
  Positive signed powers use a sign bias before SAR for toward-zero
  rounding, and preserve the bias for signed remainder. Divisors -1
  and zero are deliberately not reduced; the existing machine fault
  cannot disappear when the result's stack store is eliminated.
* Concrete word semantics: independent numerical model evaluates raw
  high:low division, signed magnitude bounds, shifts and rotations.
  Concrete instruction stepping reads all operands before writing either
  divide result; exceptional paths produce an explicit fault, not a
  valid output state. CQO and zero-count shifts preserve tracked flags;
  other new arithmetic conservatively invalidates flag knowledge.
* Cycle 42's dead-home and frame-free emission checks understand the
  new register-only instructions. Fixed-register writes are visible to
  the incoming-parameter forwarding test. Canonical source witness,
  post-optimization ELF layout and exact readback remain distinct.

No reciprocal-multiply general magic-number divider, BMI2 shift/rotate
variants, 32-bit rotate specialization, or profile-driven removal of
save/restore moves is claimed. They remain optional future speed work.

## Validation

The new Monad test module contains 23 nullary laws for exact encodings,
count normalization, faults, signed/unsigned and wide raw arithmetic,
fixed-register dependencies and restoration, power reductions, real
pressure graphs and native object compilation. The previous symbolic
and constructive proof gates explicitly reject the new instruction
forms rather than inventing a theorem.

Independent executable reference (not an executed Monad compiler):

* All five shift groups over all 16 GPR encodings, each normalized
  immediate count and CL; both divide extensions over all registers;
  CQO. Byte equality is checked against GNU assembler extraction.
* Raw new opcode bytes are used in reference functions, surrounded by
  GNU-assembled setup and result publication. Hardware baseline and
  optimized paths are compared to an independent Python integer oracle.
* Four alias/pressure arrangements plus ordinary parameters test source
  residency in RCX/RDX. The function verifies live RCX/RDX before return;
  the inherited caller wrapper checks all nonvolatile registers and RBP.
* Exceptional cases execute in forked children with core dumps disabled.
  Both divide-by-zero and overflow must produce actual SIGFPE, not return
  normally or crash with an unrelated signal.
* Arbitrary high-half raw divides verify valid and overflowing 128-bit
  inputs. Intentionally omit each fixed-register restore and require
  the checker to detect both corrupted sequences.

| Evidence | Count |
|---|---:|
| Encoding forms compared with GNU as | 5,233 |
| Exact encoding bytes | 20,418 |
| Paired functions (baseline and optimized) | 882 |
| Ordinary input pairs | 28,065 |
| Successful AMD64 executions in pairs | 55,204 |
| Expected SIGFPE in pairs | 926 |
| Raw wide-dividend successful executions | 16 |
| Raw wide-dividend expected SIGFPE | 28 |
| Broken restores detected | 2 |
| Constant power-of-two optimized functions | 254 |

| Reference text size | Baseline | Optimized | Reduction |
|---|---:|---:|---:|
| Positive signed/unsigned power-of-two division/remainder functions | 15,749 | 13,182 | 16.30% |
| All paired functions | 26,527 | 22,310 | 15.90% |

Reference function sizes include common preservation-check epilogues and
setup. They compare two GNU/reference byte sequences, not actual Monad
object output, and do not measure throughput or end-to-end compile time.

Integration: 36 source-path roots passed and 3 inherited roots blocked;
20 reference suites passed, two missing inherited references (32/33)
failed. All 39 native checks and 551 native laws remain blocked without
a Monad host adapter. The whole-tree historical inventory still has 25
missing internal modules. The new focused path has no missing internal
modules; source-path inventory does not imply native typechecking.

## Growing regressions

```sh
python3 -B Compiler/Test/Reference/optimize_cycle43.py --grow \
  --corpus .compiler-state/arithmetic43
```

Per-input records include operation, constant, alias arrangement and
both bit-pattern operands. Failures are saved under stable content
digests, including a pending checkpoint for an interrupted native
test, then replayed before further randomized cases. A growth run
(500 additional random cases on top of fixed fixtures) passed 32,378
paired ordinary executions, 752 paired SIGFPEs, 16 wide executions and
28 wide SIGFPEs and advanced seed 430043 to 430044.

## LOC and next gate

Compared with Cycle 42: 883 added and 8 removed Monad lines (net +875),
including 23 regression laws. Cumulative gross additions since Cycle
37: 6,581 Monad lines. Python and prose excluded.

Cycle 44 targets production multi-function ELF native linking and
driver wiring, same-module symbol binding, section/relocation
readback, and directly emitted runnable executables. General constant
division magic, optional BMI2 and further register scheduling can
follow as separately validated optimization packages.
