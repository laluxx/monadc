# Cycle 39 — Nytrix local branch relaxation and loop-target alignment

## The concrete migration

Nytrix anchors: mach_add_patch_kind, mach_add_patch_short,
mach_patch_rel8/rel32 and object/loop_align.h. Port the algorithms into
the canonical Monad native-object route, not a C backend behind an FFI.
This cycle adds 1,154 Monad lines, removes 319 (net +835); 324 added
lines are the new Monad regression module. Gross additions since
Cycle 37 are 3,104 Monad lines, including regression laws.

* Target.X64.Layout now owns width-bearing local patches, PC-relative
  displacement calculation, ordered disjoint intervals, shared
  preencoded bodies and the final placement of labels and fields.
  JMP uses EB/disp8 instead of E9/disp32 when legal; JNE uses 75/disp8
  instead of 0F85/disp32. Both arms and the synthetic entry jump are
  separately selectable. No change to source CFG or fallthrough policy.
* Backward/self-edge targets are identified by actual block order, not
  numeric IDs. Align to a 16-byte boundary only when the necessary gap
  is at most 7 bytes; the ELF text start already guarantees alignment.
  Padding is canonical x86 NOPs in explicit gaps, not part of branch
  displacement fields.
* Start with a valid all-near aligned placement. Try an all-short fast
  placement, then bounded individual narrowing when needed (up to 8
  sweeps over the first 1,024 fields). A trial must keep *every* branch
  representable and must not grow the current text. The planner need
  not produce a globally minimal arrangement. It never trusts a
  previous displacement after altering alignment or instruction width.
* Format.ELF64.Verify walks forward from the independently established
  entry and body boundaries. It checks terminal opcodes, width, signed
  landing, label order, extent, complete byte coverage, branch inventory
  and canonical NOP gaps. Body encoding is replayed through the existing
  instruction encoder, not an independent hardware decoder.
* Target.X64.Calls and Pass.Effects.Object share the same geometry
  planner. Relocatable external CALL remains PLT32 with a four-byte
  field and the existing addend. References are rebased onto the final
  actual block labels; readback checks their symbol, addend and exact
  interval after placement. Local branches cannot claim those intervals.
* LayoutStats reports text bytes, short and near branch counts, and
  padding. Historical duplicate Compiler.X64 and SSA/Calls/Object
  remain unchanged; near-only compatibility helpers are retained.

The alignment hazard fixture starts with a fitting short backward
branch of -125 bytes. Narrowing another fitting field changes a gap
and makes the first displacement -129. The candidate must be rejected.
This is why monotone assumptions about shrinking branch distances
are insufficient for an aligned layout.

## Tests and observed results

From the directory containing Compiler/:

```sh
python3 -B Compiler/Test/Reference/optimize_cycle39.py
python3 -B Compiler/Test/Integration/check.py
```

The independent Python layout model uses GNU as, objcopy, nm and
actual x86-64 execution. Seed 390039 produced:

* 36 GNU autonomous rel8/rel32 boundary selections.
* 1,114 GNU-assembled CFG byte comparisons: 3,816 short branches,
  3,893 near branches and 1,134 aligned gaps.
* 13,293 forged layout / byte cases rejected.
* 2,304 hardware observations across 18 raw executable CFG functions.
* Five real ELF PLT32 relocation offsets and 30 linked C call observations.
* Text size summed over the synthetic graph corpus: 399,373 bytes old
  unaligned near-only; 403,814 bytes aligned near-only; 391,564 bytes
  relaxed (1.96% smaller than old, 3.03% smaller than aligned near).
  This is a corpus code-size comparison, not a whole-compiler benchmark.

The new Monad laws cover signed boundary displacements, mixed branch
widths, alignment gaps, entry geometry, the narrowing hazard, layout
statistics, hostile certificates, and CALL relocation provenance.
Existing exact-byte tests have been updated for newly selected forms.

Integration: 32 source-path roots passed, 3 inherited roots blocked;
16 reference suites passed, two missing inherited references (32/33)
failed. All 35 native checks and 470 native laws were blocked because
the native Monad host was unavailable. The historical whole-tree
inventory still has 25 missing internal modules. Hardware execution
here is of independently generated reference fixtures; these results
do not establish native Monad typechecking or execution of the new
Monad implementation.

## Growing the regression corpus

```sh
python3 -B Compiler/Test/Reference/optimize_cycle39.py --grow \
  --corpus .compiler-state/branches39
```

Growing mode replays saved failing fixtures and advances the seed only
after the complete reference campaign succeeds. Add --random-graphs
to select the random portion of the campaign. The current delta
contains the harness but not host-generated state or binaries.

## Next gate

Cycle 40: stack-home sharing, constant rematerialization and register
residency, with explicit disjoint liveness intervals and no call-live
overlap. See NYTRIX-PORT.md for the maintained remaining roadmap.
