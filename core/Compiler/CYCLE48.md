# Cycle 48 — 256-bit vectors, checked AVX/AVX2 and SSE2 fallback

## Port and accounting

Compared directly against Cycle 47: **1,394 added Monad lines,
56 removed, net +1,338**. Cumulative gross additions since Cycle 37:
14,037. Includes 76 new native Boolean laws; excludes Python and prose.

Nytrix anchors: `backend/mach/arch/x86/object64.c` (YMM helpers,
`mach_vex`, `mach_vzeroupper`, modular qword multiplication,
arithmetic qword shift, unaligned moves, cross-half extraction),
`object/features.h`, `backend/lower/machine.h` (V256 type vocabulary).

- The existing typed SSA/CFG source has `v4i64` and `v4f64`, exact
  256-bit literals, copy and reinterpretation, typed private memory,
  block parameters and cyclic phi transfers. Any wide local chooses
  a 32-byte disjoint frame stride; smaller accesses retain exact widths.
- Add/sub/mul (modular integer), FP add/sub/mul/div/sqrt, bitwise,
  integer/FP comparisons, bit selection, immediate shifts, lane-local
  dword shuffle, cross-half qword permutation, splat/insert/extract,
  ordered reduction, two V128 → V256 join and V256 → V128 split.
- Baseline fallback executes entirely with SSE2, sharing the existing
  V128 selector. YMM selection is optional. AVX supports native FP
  and bitwise forms, AVX2 adds integer arithmetic, four-lane limb
  multiplication, signed/unsigned comparisons, saturating shifts
  (including an emulated PSRAQ), and VPERMQ.
- VEX encoder independently constructs inverted R/X/B/vvvv fields,
  reserved vvvv, C5/C4, map, W, L, pp, ModRM and SIB; validates
  disp32, immediate and extension bounds. AVX moves use VMOVDQU.
- CPUID leaf availability, XSAVE, OSXSAVE, AVX, XCR0 bits 1/2 and
  AVX2 leaf 7 bit 5 gate native selection. The Python CLI probes actual
  host CPUID and XGETBV (XGETBV only after XSAVE/OSXSAVE). Native Monad
  consumes an explicit target observation; it does not yet execute
  CPUID itself or implement runtime dispatch in an emitted image.
- Machine macros expose low XMM0/high XMM10 at the boundary, with
  upper YMM state cleared before any legacy code. An explicit
  assignment (a complete source binding, private cell copy or phi
  copy) may directly store a native YMM result, omitting needless
  extract/insert. It has no observable scratch-register result;
  ordinary standalone macros preserve their split-pair contract.
  Width, ownership, operand scope and publication destination are
  separately admitted before encoding.
- **Wide SysV argument/return signatures are explicitly rejected**.
  V128 join/split bridges the established ABI and wide locals.
  The classifier never pretends that a V256 value occupies one XMM
  argument. No external pointer memory/alias effects are added.

## Source and CLI

Wide source uses the existing JSON ops with type `v4i64` or `v4f64`.
`vextract64` / `vinsert64` accept lane 0..3. `vshift` accepts
i64 lanes and unsigned immediate 0..255, saturating (not word masking).
`vshuffle32` applies a four-dword control independently to each
128-bit half. `vpermute64` selects four qword lanes with four
two-bit fields, including across halves. `vjoin` takes low/high V128
operands of matching lane representation; `vsplit` specifies half 0/1
and returns corresponding V128. Wide FP reduction adds left-to-right.

From Compiler/:

```sh
python -B Driver/scalar.py Examples/WideVector48.json -o /tmp/wide48 --feature sse2-packed --ui plain --map
/tmp/wide48; echo "$?"
python -B Driver/scalar.py Examples/WideVector48.json -o /tmp/wide48-avx --feature avx --ui plain
python -B Driver/scalar.py Examples/WideVector48.json -o /tmp/wide48-avx2 --feature avx2 --ui live
python -B Test/Reference/optimize_cycle48.py --rounds 256 --grow --replay --corpus Test/Reference/Corpus/Cycle48
python -B Test/Integration/check.py --root .. --umbrella --ui plain
```

`sse2-packed` is portable AMD64 SSE2, `avx` requests confirmed AVX
without AVX2, `avx2` requires confirmed AVX2, `auto-vector` selects
the highest locally observed mode. `sse2` and `off` reject packed
source before output. An advanced image is target-specific; do not
execute it on a different CPU/OS without matching feature support.

## Executed independent tests

Two growth campaigns, seeds 480048 and 480304, 256 random rounds each.
Host observed AVX2 and XCR0=0xe7; **all three modes actually executed**.
Each mode uses the identical generated input seed within a campaign.

- 19,130 VEX instructions (106,683 bytes) checked against GNU assembler
  per campaign. Register extension, map/W, SIB, extreme displacement,
  immediate, extract/insert and cross-half permutations included.
- 320 synthetic CPUID/XCR0 combinations per run (including OS-disabled
  YMM), 26 malformed source/encoding rejections per run.
- 730 typed numerical functions per mode; 228,384 CPU lane and rounding
  checks per mode per run, including NaN/Inf/signed-zero and all four
  MXCSR rounding modes for FP arithmetic. All 256 qword permutation
  immediates observed on at least one output lane, plus representative
  controls across every lane and both wide representations.
- 5,120 wide CFG cell and phi checks per mode per run. C ABI bridge:
  512 successful independent C caller checks per mode per run,
  including ninth V128 and seventh integer register-overflow arguments.
- Aggregate: 1,370,304 numerical + 30,720 CFG = **1,401,024
  numerical/CFG checks**, plus 3,072 independent C ABI calls.
- ELF example: split SSE2 = 4,614 bytes, AVX = 4,593 bytes,
  AVX2 = 4,555 bytes. Each real executable exits 42.
  AVX2 before direct publication = 4,615 bytes (same example).
  Cycle 45, 46 and 47 example ELF files remain byte-for-byte identical.
- The shipped seed corpus includes both successful observations and
  next seed 480560; `--grow --replay` advances the corpus on success
  and re-runs recorded failures before the next campaign.

Focused path closure passed for WideVector, TypedCFG, PackedSSE2
and ScalarFP (zero missing internal modules). **No native Monad
type-check/evaluation host was available.** The 76 native laws are
registered and blocked, not asserted to pass. The independent Python
selector, generated machine code and C/assembler oracles are actual
hardware evidence but not native compilation of the Monad source.

## Next

Finish V256 SysV call/return, stack overflow alignment, native mixed
register allocation and call liveness. Then specialized Nytrix byte
sum/popcount/gather and general memory, relocations and other formats.
This cycle does not retire the separate legacy word CFG or claim a
complete port of the supplied Nytrix backend.
