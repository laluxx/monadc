# Cycle 49 — V256 named SysV ABI and checked call staging

## Baseline and approach

Strict delta over the supplied `Compiler.tar(4).gz` (current Cycle 48
snapshot), with `Compiler/` as the archive's single top-level directory.
The supplied previous Cycle 48 delta was cross-checked: 26 of its 30
files are byte-identical to the snapshot; three JSON files are absent
and `VectorFeatures.mon` contains an additional import in the snapshot.
The newer snapshot takes precedence. No previous-cycle files are carried
in this delta simply to repair those omissions.

Monad accounting: **658 added lines, 55 removed, net +603**,
cumulative gross additions since Cycle 37 = 14,695. Includes 38 new
native Boolean laws, not Python, JSON or prose.

Consulted the supplied Nytrix C backend, specifically
`backend/mach/arch/x86/object64.c` (unaligned whole-YMM movement,
upper-state cleanup and width-aware frame homes),
`backend/mach/arch/x86/object/regalloc.h` (32/16/8-byte homes, FPR/vector
classes and call boundaries), `backend/passes/value/regalloc.c`
(call-live color constraints), and `backend/core/abi.h` (typed call
contracts). Monad's existing ScalarABI/ScalarFP/TypedCFG/VEX code
remains the implementation authority; no Nytrix C files are copied.
The architectural ABI is specified by the
[x86-64 System V psABI](https://gitlab.com/x86-psABIs/x86-64-ABI/-/tree/master),
especially the stack frame and parameter-passing sections.

## Implemented

- Named V256 i64x4/f64x4 arguments are classified as one SSE plus
  three SSEUP eightbytes in one YMM register, sharing the eight
  architectural XMM/YMM argument indices with scalar FP and V128.
  The six integer argument registers are independent.
- Overflow scalar, V128 and V256 stack slots use widths of 8, 16 and
  32 bytes respectively (F32 occupies an eightbyte slot but accesses
  only 4 bytes). Individual slots are rounded to the appropriate
  alignment, and V256 stack overflow raises the final outgoing area
  alignment to 32 bytes. Narrow-only signatures keep the prior layout.
- Dynamic alignment preserves the *actual* pre-reservation RSP:
  save RSP in caller-saved R11, reserve payload + 16, align RSP
  down to 32, store R11 at [RSP + payload], stage exact argument
  slots and call. Restore RSP from that protected caller-owned slot
  after return. It is not part of the argument extent. No reliance
  on the callee preserving R11 or on a particular RBP modulo 32.
- Incoming registers spill into disjoint typed homes before
  `vzeroupper` is permitted. Stack transfers use unaligned-safe
  VMOVDQU via YMM15. Outgoing staging never uses an internal
  split-pair macro that could clear an already loaded upper half.
- A wide return leaves the complete architectural YMM0 live.
  At an ordinary expression boundary, extract the high half before
  clearing; at a complete SSA binding, publish the whole return
  directly to the typed destination home, then clear. The latter
  removes unnecessary extraction/reassembly.
- Both straight-line scalar SSA and typed CFG share the boundary.
  Existing bounded cells, phi scheduling, stack-resident values and
  relocations are reused unchanged. The typed audit independently
  reconstructs the exact sequence of architectural staging moves,
  checks widths and scope, and requires alignment-specific reserve/
  release and explicit whole-result capture before subsequent code.
  This validates envelopes and destinations, not a proof of full
  numerical equivalence or identity of every argument source.
- ABI feature admission requires observed AVX and OS-enabled YMM state
  (including XCR0). No SSE2 split-mode function may advertise a wide
  ABI. Local V256 expressions with narrow signatures retain all Cycle
  48 SSE2 fallback behavior; no runtime dispatch is introduced.

## Reproduce

From the repository's `core/Compiler` directory:

```sh
python -B Driver/scalar.py Examples/WideABI49.json -o /tmp/wide49 --feature avx2 --ui plain --map
/tmp/wide49; echo "$?"
python -B Test/Reference/optimize_cycle49.py --seed 490049 --rounds 64 --cases 32
python -B Test/Reference/optimize_cycle49.py --seed 490113 --rounds 64 --cases 40
python -B Test/Reference/optimize_cycle49.py --rounds 64 --grow --replay --corpus Test/Reference/Corpus/Cycle49
python -B Test/Integration/check.py --root .. --module Compiler.Test.X64.WideABI \
  --module Compiler.Test.X64.WideVector --module Compiler.Test.X64.TypedCFG \
  --module Compiler.Test.X64.ScalarFP --no-reference --ui plain
```

The previous seed corpus is not overwritten. New corpus next-seed =
490177. Failure replay occurs before growth; suite exits nonzero on
regression. Wide execution is refused if the local CPU/OS lacks AVX.

## Executed independent tests

Two campaigns on a Linux AMD64 host with AVX2 and XCR0=0xe7:

| Campaign seed | Classifier slot observations | Mixed ABI/stack checks (4 runs) |
|---|---:|---:|
| 490049 | 261,329 | 116,992 |
| 490113 | 258,900 | 123,136 |
| Total | 520,229 | 240,128 |

Both AVX and AVX2 executed in each ScalarFP and TypedCFG route. GCC
provides independent named-argument callers and providers. The latter
are test-only substitutes for the matching closed-module stub objects;
this is not general external-call admission. Tests permute same-type
arguments, observe full result bytes including upper halves and
floating bit patterns, stress XMM/YMM and GPR overflows, and retain
values across nested calls, CFG block parameters and cells. An
independent assembly provider verifies 32-byte alignment with both
possible 16-aligned entry residues, and C checks no-argument wide
returns. All 24 negative admissions passed. Each campaign compared
40 stack reserve/restore instructions (213 bytes) against GNU as.

Standalone ELF exits 42 in both AVX and AVX2:
5,159 and 5,127 bytes respectively after direct call-result capture
(15 bytes smaller than the split/rejoin implementation in the same
Cycle 49 example).

The reference runner on the supplied snapshot reported missing original
Cycle 32, 33 and 37 suites, with dependent failures in 38 and 45–48.
A separate replay copy restored the unmodified Cycle 37 reference
harness and Cycle 46/47 examples from the saved historic deltas, and
the Cycle 48 example from the supplied previous delta. All six rerun
suites (37, 38, 45, 46, 47, 48) passed. In total **25 earlier reference
suites passed, 2 absent (32/33)**. Cycle 48 replay independently passed
19,130 GNU VEX byte comparisons; 320 feature observations; 380,640
numerical, 7,680 CFG and 768 C ABI observations over SSE2/AVX/AVX2.
Historical test-only restored fixtures are not part of this archive.

The focused internal module closure passed (68 modules for WideABI,
67 each for WideVector and TypedCFG, 60 for ScalarFP). The snapshot
has 25 missing internal module dependencies elsewhere and 17 external
unresolved modules in the focused closure. The `monadc` executable
and matching full core source/host adapters are **not supplied**;
actual native Monad typechecking and the 38 new Boolean law evaluations
remain BLOCKED. The reference compiler and hardware/C results do not
prove that the Monad source compiles.

## Next

Finish the remaining Cycle 49 work package in Cycle 50: actual
mixed FPR/vector live intervals, interference/alias-aware register
placement, spills, call-live classification and clobber proof.
Current values remain conservatively resident in typed stack homes
across calls; this is a correct boundary implementation in the
executable reference, not a new persistent register allocator.
Then continue the Nytrix specialized vector ops (VBYTE_SUM,
VPOPCOUNT32, GATHER_I64) and general memory/call/relocation work packages.
