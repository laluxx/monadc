# Cycle 40 — Nytrix home allocation and register residency

## Concrete migration

This cycle changes the first-class EffectSSA-to-x86-64 object pipeline,
including call-free graphs admitted by it. It is not a new parallel
backend or an FFI to the Nytrix emitter. The older compatibility
Compiler.SSA.Calls and Compiler.X64 paths are unchanged. The separate
pure Virtual/Machine allocation pipeline already has a coloring pass;
this cycle does not replace that pass.

Nytrix anchors: mach_vreg_home_colorable, mach_home_interval_t,
mach_vreg_home_off, mach_decolor_literals and mach_recolor_local_spills
in backend/mach/arch/x86/object/regalloc.h and object64.c. The Monad
implementation adapts these algorithms to verified SSA identity and
explicit lexical boundaries rather than copying the C representations.

**1,018 added Monad lines, 145 removed (net +873)**, of which 342
added lines are the new Monad regression module. Cumulative gross
Monad additions since Cycle 37: 4,122.

### Placement policy

* HomeIntervals derives escaping values from all phi-edge inputs and
  ordinary uses without a definition in the using block. Phi results,
  cross-block values and all nonliteral definitions in call-bearing
  blocks retain unique persistent words. Block IDs have no ordering
  significance. A closed local lifetime includes the defining and last
  consuming instruction, with the terminal at index n. Touching
  intervals interfere. No value with an outgoing phi read is resident.
* LiteralLifetime applies only to actual Copy of a signed32 constant.
  The definition has no publishing instructions, and consumers use an
  exact immediate or materialize the word in their destination/scratch.
  The existing literal multiplication selector recognizes this
  rematerialized operand too. Wide constants are not decolored.
* Four volatile registers R8/R9/RCX/RDX support block-local residency.
  No callee-saved register is used. RAX/R10/R11 remain scratch; RSP/RBP
  remain frame registers. No foreign call may occur in a block with
  resident values. Registers are released only after the closed span.
* Pin a contiguous unique prefix of words before first-fit local spill
  slots. Their active interval set releases words/registers that have
  expired and resets across block boundaries. Distinct local lifetimes
  may share a word within and across blocks; pinned words cannot alias.
* Use a conservative 512-instruction cutoff for local suffix analysis.
  Oversized bodies retain stack homes for all nonliteral definitions.
  The existing finite-set scans and pairwise admission checks are
  potentially quadratic; no whole-compiler compile-time speedup has
  been established.

### Native frame and admission

EffectFrame now contains logical locations (stack, literal or register).
Physical extent is the highest stack-slot ID plus one, not the number
of SSA associations. Parameter homes, simultaneous phi staging words,
call argument snapshots and the outgoing stack region are relocated
after that extent with the same ABI alignment and disjointness rules.

Home admission validates exact declaration order, legal register bank,
source-verified literal identity, and every pair of overlapping
physical locations. A separate raw source scan checks that each local
fact identifies the defining instruction in a call-free block, that
all later reads are covered, and that no phi or nonlocal read exists.
This check does not trust the first-fit active set. Source-derived
frame geometry is checked against the actual placement. The legacy
graph-free validate-effect-frame remains conservative and rejects
shared or non-stack plans; validate-effect-frame-for takes the accepted
graph. The home-word accessor is now Maybe SlotId, since a register or
literal cannot denote a physical stack slot.

All primary proposal, source-to-native audit, and ELF layout entry paths
run graph-facing placement admission. The audit also verifies exact
prologue replay and phi route inventory. The original all-stack layout
remains available as unique-frame-for-effects for comparative tests;
both layouts use the same checked native lowering/ELF pipeline. The
existing public constructors are not made intrinsically unforgeable;
the source-relative admission and audit remain required.

### Validation

Run from the root containing Compiler/:

```sh
python3 -B Compiler/Test/Reference/optimize_cycle40.py
python3 -B Compiler/Test/Integration/check.py
```

The independent reference suite seed 400040 compares baseline and
compact generated GNU assembler functions with an SSA interpreter.
Its linked external callee weights all eight arguments, checks current
System V stack alignment, records every return in lexical effect order,
and deliberately clobbers every caller-saved GPR except its return.
The suite covers a phi-swap loop, an oversize-body fallback, pressure
with two local spill groups, randomized sparse-ID diamonds, multiple
operations and signed64 edge inputs.

| Observed evidence | Count |
| --- | ---: |
| Graph pairs (old/new placement) | 195 |
| Rejected hostile location certificates | 22,183 |
| Executed real AMD64 functions / input combinations | 6,240 |
| Foreign call trace entries compared | 2,144 |
| Rematerialized logical values | 867 |
| Register-resident logical values | 1,556 |

| Corpus totals | All-stack | Compact | Reduction |
| --- | ---: | ---: | ---: |
| Physical value words | 5,818 | 3,074 | 47.16% |
| Stack frame bytes | 66,608 | 44,576 | 33.08% |
| Static frame-memory instruction operands | 18,372 | 12,800 | 30.33% |
| Assembled function text bytes | 126,441 | 100,198 | 20.76% |

These figures measure the independent GNU assembly reference, which
mirrors the placement contract but does not replay exact Monad
instruction selection or branch encoding. Static memory operands are
not dynamic memory traffic. No whole-program performance claim is made.

Integration: 33 source-path roots passed, 3 inherited roots blocked;
17 reference suites passed, two missing inherited references (32/33)
failed. All 36 native checks and 489 native laws remain blocked due
to the unavailable Monad host. Whole-tree historical inventory still
has 25 missing internal modules. The new Monad canaries exercise
the actual source-facing placement and writer (not merely Python),
but cannot be typechecked or evaluated here.

### Self-growing corpus

```sh
python3 -B Compiler/Test/Reference/optimize_cycle40.py --grow \
  --corpus .compiler-state/homes40
```

The campaign persists failing graph fixtures and a pending native
fixture before hardware execution. A crash checkpoint is reintroduced
on the next run. Input vectors derive from the stable graph digest, so
replaying the graph regenerates the same vectors. Seeds advance only
after success. The initial deterministic-only growth run passed three
graphs, 1,702 rejected forgeries, 96 native reference executions and
96 call trace entries; next seed advanced to 400041.

## Next gate

Cycle 41: permit safe residency in call-bearing blocks, using exact
call-live obligations and preserved/caller-save registers, explicit
callee-save frames and aligned call sequences. Do not remove the
conservative call boundary until that certificate exists.
