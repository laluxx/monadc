# Cycle 69 — atomic global V256 register-pair ownership

## Scope and implementation

Nytrix's `mach/arch/x86/object/regalloc.h` distinguishes 32-byte V256
homes and class-specific register/spill decisions. Its boundary facts
exclude fixed-register interference. This cycle extends the existing
Monad mixed physical-home allocator without importing the C source or
adding another emission pipeline.

- **MixedRegisters** adds an atomic `MixedPair` owner for either exact
  V256 representation (I64x4 or F64x4). A pair consumes both XMM8/9
  colors; admission checks exact canonical 32-byte home identity,
  typed layout stride, extent, distinct colors, duplicate keys and
  explicit fixed-register use. The deterministic touch ranking counts
  two avoided 128-bit memory operations for a direct whole-pair transfer;
  a pair that cannot fit never claims a single color. Narrow residents
  and nonvolatile word residents retain their existing policy.
- **MixedRegisterEffects** distinguishes address-free pair transfers
  from opaque arithmetic. Whole WideLoad/WideStore and WideLoad
  publication/copy use XMM0 and XMM10, with no clobber of other low
  128-bit registers. A pair can remain authoritative through cell copies,
  block handoffs and checked parallel-copy temporaries. Direct
  substitutions preserve the two fixed result halves. Native AVX's
  upper-half clearing is not needed for a pure low-half copy under the
  audited split-boundary invariant.
- Opaque wide arithmetic, FMA, gathers, external memory and calls
  retain the original instruction and effects. Each required pair
  sync is exactly two 16-byte moves at base and base+16, not two
  independent homes. ABI YMM capture and publication use canonical
  memory; the pair is reloaded or materialized as appropriate.
  Initialization zeros both resident low halves without reading
  undefined stack memory. The frame extent remains reserved.
- **MixedRegisterAudit** consumes pair sync and pair-transfer moves
  independently, in order, at the exact displacements and registers.
  The original opaque instruction and relocation identity remain
  mandatory. Forged missing, reversed, torn, duplicate-color or
  neighboring-home transitions are rejected. The existing entire-
  function fallback is unchanged. The wider general SSA segment
  coloring, multi-pair banks, phi *coalescing* (rather than checked
  phi copies), unknown/partial machine operands and variadic
  definition-frame support remain outside this slice.

The portable reference separately scores source-level direct pair uses.
It reserves XMM8/9 atomically, captures incoming YMM arguments before
reloading resident halves, keeps local allocation disjoint, and flushes
at opaque steps. Wide cell initialization now uses two fixed scratch
zero moves instead of the general literal selector, which can use
XMM8. Its source-based policy is not the raw Monad implementation.

## Executable reference evidence

Actual Linux AMD64 hardware supported SSE2, AVX and AVX2 (CPUID/XGETBV
checked). For every supported mode the campaign executes stack-only,
global residency, and global+word-cache variants, with randomized
full-width lane bits. It covers integer and floating representations
(bit-preserving extraction/permutation), a hostile conforming callee
that destroys both resident XMM registers, external-memory guards,
cyclic wide block-parameter swaps and stack/register ABI handoff.
Independent GNU C callers exercise named wide argument/return ABI,
including the ninth vector argument on the stack, on both AVX modes.

| Measurement | Result |
|---|---:|
| Actual mapped-code reference comparisons | 12,480 |
| Independent C-to-generated wide ABI comparisons | 2,048 |
| Rejected forged plans / variadic fallbacks | 21 |
| New raw Monad Boolean canaries (not evaluated) | 26 |
| Available historical/new reference suites | 45/45 |
| Focused source dependency roots | 66 pass, 3 blocked |
| Native root checks / Boolean laws | 69 / 1,486 blocked |

| Fixture (SSE2 split) | Stack frame-memory instructions | Pair + cache | Stack text bytes | Pair + cache |
|---|---:|---:|---:|---:|
| V256 I64 lane/hostile-call fixture | 329 | 49 | 2922 | 2209 |
| V256 F64 lane/hostile-call fixture | 329 | 49 | 2922 | 2209 |
| Cyclic wide phi loop | 177 | 68 | 1673 | 1406 |

These are static RBP/RSP memory-instruction counts from objdump, not
dynamic instruction counts or a measured speedup. AVX2 equivalent counts
are 273 -> 41 (lane fixtures) and 141 -> 56 (loop). All modes passed
the same independently computed exact-bit oracles.

## Supplied archive repair and honest validation status

The full Compiler.tar.gz content matches all 14 entries in the supplied
Cycle 68 delta byte-for-byte, but the full archive does not contain
`optimize_cycle32.py`, `optimize_cycle33.py`, or `optimize_cycle37.py`.
Five additional baseline suites were initially failing on imports of
the missing Cycle 37 helper. The original Cycle 37 campaign itself
was not supplied. Cycle 69 provides independently implemented
`encoding_reference.py` helper interfaces and updates only the imports
in cycles 38/45. Original historical test bodies and assertions remain.
Two more missing examples were discovered when these tests could run:
`Examples/Vector46.json` and `Examples/TypedCFG47.json`. These examples
are newly reconstructed from the Cycle 46/47 documented behavior,
not claimed to be recovered byte-for-byte originals. Their actual
linked executable checks exit 43 and 42 respectively.

Validation: the full integration invocation before the example repair
reported 43 pass / 5 fail; independent full replays of cycles 46 and 47
after fixture restoration both passed. The final Cycle 69 campaign and
focused dependency inventory were rerun after final edits. Thus all 45
available campaigns passed; 3 absent originals remain explicit failures
in the integration harness. The inherited 25 missing internal modules,
including kernel and bootstrap packages, block three focused roots:
`Compiler.Driver.StrengthRuntime`, `Compiler.Test.OptimizeCycle32` and
`Compiler.Test.OptimizeCycle33`. The user Library search found no
historical archives for those missing cycles. No native monadc,
bootstrap executable, source dependency closure, or host adapters were
supplied, and no native laws or actual Nytrix-vs-Monad differential
were executed. There is no full-green or 100% port claim.

Reproduce from the parent of Compiler/:

```sh
python3 -B Compiler/Test/Reference/optimize_cycle69.py
python3 -B Compiler/Test/Integration/check.py --root . --json /tmp/cycle69.json
```

The latter deliberately returns nonzero until the missing historical
material is restored. For strict native acceptance, supply the real
host's check/eval adapters and bootstrap compiler (see `check.py --help`),
all missing modules and external Builtin/Data dependencies, and use
`--strict-tree --require-native --require-bootstrap`. This is the
highest-value next gate; per-opcode actual Nytrix differential is still
needed in addition to the native root and law checks.

## Ledger

392 added / 34 removed raw Monad lines; cumulative gross additions
32,204. The fixed scoped implementation/validation rubric advances
88.125 -> 88.1875 (roughly 88.2%). This intentionally tiny increment
reflects the nearly saturated CFG category and partial, bounded global
pair residency. The native category stays 1/10. The missing 9 native
verification points and other open work packages cannot be awarded
on the basis of reference execution.
