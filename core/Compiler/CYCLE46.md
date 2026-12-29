# Cycle 46 — native-source packed SSE2/XMM vector port

## Implemented code

Reference anchors: supplied `backend/mach/arch/x86/object64.c` functions
`mach_vec_mov_reg`, `mach_vec_op_reg`, `mach_vec_op_mem_reg`, XMM shuffle,
qword reductions, vector parameter materialization; `object/features.h`;
`backend/lower/machine.h` V128_I64, V128_F64, V128_F32. This is a practical
algorithm-level port using Monad's typed representations, not copied C
or a claim of full source parity.

- `IR/Vector128.mon`: six 128-bit lane representations, exact bit masks,
  wrapping integer lanes, explicit FP predicates and saturating immediate shifts.
  Nytrix's three represented V128 formats plus byte/word/dword views.
- `Target/X64/PackedSSE2.mon`: checked MOVDQU reg/load/store, packed
  integer and float arithmetic, comparisons, byte/qword shifts and PSHUFD.
  All sixteen XMM registers; checked REX/ModRM/SIB/disp/RIP; no invalid
  PSRAQ encoding, silent AVX, or arbitrary opcode injection.
- `PackedExpand.mon`: true SSE2 modular i8/i32/i64 multiplications,
  signed/unsigned qword comparisons (lexicographic high/low dwords),
  unsigned narrow comparison bias, arithmetic qword right shift via
  sign-mask construction, and per-bit selection. Integer packed divide
  is explicitly rejected. Floating predicates include unordered and
  signed zeros; no fused operations or reassociated reductions.
- `PackedSemantics.mon`: independent pure modular arithmetic, lane
  splitting/joining, bitwise masks, signed/unsigned ordering, IEEE
  bit-pattern comparisons and saturating shifts. No opcode dependencies
  or claimed formal equivalence to all emitted instruction sequences.
- Integrated into existing IR, type admission, lowering, linked objects,
  source replay and exact mixed SysV ABI. 128-bit vectors take one XMM
  argument register or two aligned stack eightbytes; independent integer
  and XMM assignment counters. XMM0 vector return. Scalar-only functions
  preserve byte-for-byte layout; any vector home gets a disjoint 16-byte
  stride. MOVDQU protects against unaligned packed memory accesses.
- Upgraded the independent frame audit to enforce each local's exact
  access width, legal incoming/outgoing typed argument slots (not their
  padding), exact call reservation, balanced stack and caller-saved GPRs.
  This is envelope validation, not instruction-by-instruction numerical
  equivalence or a proof that every required argument write occurs.
- Explicit `LegacySSE2Packed` feature gate. Existing `LegacySSE2`
  rejects vector values; feature off rejects scalar and packed operations.
  All values stay in immutable homes across calls; no vector allocation
  or native host assumption. IEEE exceptions follow the caller's MXCSR.
- `Test/X64/PackedSSE2.mon`: 41 native Boolean laws for encoding,
  modular lane model, comparison masks, shifts, source rejection,
  ABI padding, width ownership and ELF source replay.

## Compile and run

The portable reference driver accepts represented SSA JSON, not the
general Monad grammar. Real ELF output is created without assembler or
linker use at compile time. Native Monad type checking is a separate gate.

```sh
python3 -B Compiler/Driver/scalar.py Compiler/Examples/Vector46.json \
  -o vector-program --feature sse2-packed --ui plain --map
./vector-program
echo $?  # 43
```

Example: build (20,21), splat (1,1), call a vector-returning leaf adding
them and reduce (21,22) to 43. The executable is 4,286 bytes on the
reference driver; entry and leaf linked directly. A scalar-only feature
request rejects this source before output publication. Existing scalar
example still compiles to an identical 4,245-byte ELF and exits 42.

Types: `v16i8 v8i16 v4i32 v2i64 v4f32 v2f64`.
Exact 0..2^128-1 literals use little-endian lanes. Existing bits/copy/call
accept admitted vector types. Packed source operations:

| JSON op | Extra keys beside op/type |
|---|---|
| vadd, vsub, vmul, vdiv (FP only), vand, vor, vxor, vandnot | left, right |
| vicmp | left, right, pred (eq ne slt sle sgt sge ult ule ugt uge) |
| vfcmp | left, right, pred (eq ne lt le gt ge ordered unordered) |
| vroot | arg (FP only) |
| vshift | arg, kind (left logical arithmetic), count (0..255; 16/32/64 integer lanes only) |
| vshuffle32 | arg, control (0..255) |
| vselect | mask, yes, no (per bit) |
| vextract64 | arg, lane (0 or 1) -> i64 |
| vinsert64 | arg, word (i64), lane (0 or 1) |
| vsplat64 | arg (i64) |
| vreinterpret | from (vector type), arg |
| vreduceadd | arg (v2i64/v4f32/v2f64 -> i64/f32/f64) |

The Console keeps diagnostics on stderr and map on stdout. Plain/auto/live
modes are inherited from Cycle 45; no new dependencies. `--feature off`
and `--feature sse2` do not silently admit packed source.

## Self-growing validation

```sh
python3 -B Compiler/Test/Reference/optimize_cycle46.py --rounds 256 \
  --grow --replay --corpus .compiler-state/cycle46
python3 -B Compiler/Test/Integration/check.py --root . --umbrella
```

Two growth runs, seeds 460046 and 460302, each delivered:

- 21,360 packed encodings (117,760 bytes) matched GNU as/objcopy byte-for-byte:
  all register combinations, arithmetic, shifts, shuffle controls,
  immediate edge counts, high SIB, disp8/disp32 and MOVDQU register/stack forms.
- 90,192 packed numerical cases per run, 180,384 total including repeated
  deterministic edge tests. Actual CPU execution in RW -> RX memory;
  independent integer lane oracle and separately compiled C IEEE oracle.
  Both 64-bit halves checked, arbitrary mask patterns, signed boundaries,
  FP ±0, infinities, NaNs, subnormals, div/sqrt and left-to-right reductions.
  NaN arithmetic payload choice is not asserted; predicate and bitwise
  results are exact.
- 12 independent C ABI directions per run (C callers into generated leaf,
  and generated caller into compiled C vector-returning providers).
  Both GPR and XMM banks overflow; spilled vectors after an odd spill require
  an aligned padding slot. Register and spilled 128-bit forms checked.
- Six malformed source/feature rejection cases, and directly linked ELF
  execution (exit 43). Corpus records seed, rounds, results, replayable
  failures, then advances the next-seed only after a clean run.

Full integration observed 39 path/declaration roots passing, five blocked
by inherited missing internal imports (umbrella included), 23 reference
cycles passing, missing historical 32/33 reference scripts failing.
Focused scalar+packed roots both close (54 and 55 reachable files);
external Builtin/Data modules remain unresolved. Native Monad adapter is
not available, so the 41 new laws are not evaluated and **native Monad
compilation/execution is not certified**. The hardware evidence is
reference output, not byte equivalence between a working native Monad
binary and Nytrix.

## LOC accounting

Compared directly to verified Cycle 45: **1,359 new Monad lines,
87 removed (net +1,272); cumulative gross +10,814 since cycle 36.**
Counts include the new pure lane model and Monad laws, not Python, JSON
or Markdown. See NYTRIX-PORT.md and NYTRIX-COVERAGE.md for outstanding
Nytrix type/opcode/subsystem coverage. Full Nytrix x86 parity is NOT
complete; proceed with typed CFG and V256/AVX feature-gated paths.
