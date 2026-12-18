# Nytrix → Monad: maintained migration timeline

The migration targets the canonical Compiler.Target.X64 route and the
experimental executable bootstrap where appropriate. This is a staged
algorithm-level port using Monad's actual representations. No importing
the C implementation, no parallel competing backend. Status refers to
implemented source and reference validation; native-host verification
remains outstanding in the supplied environment.

## Delivered cycles

| Cycle | Work completed | Monad lines added | Monad lines removed | Cumulative added |
|---|---|---:|---:|---:|
| 37 | Compact operand encodings; REX/ModRM/SIB; direct ALU/IMUL; wide ABI in bootstrap; rel8/NOP helpers | 1,118 | 161 | 1,118 |
| 38 | Non-destructive and memory-source literal multiplication; LEA and internal SHL; SETcc/MOVZX; semantics and regression tests | 832 | 35 | 1,950 |
| 39 | Actual local rel8/rel32 relaxation, capped loop-target alignment, ELF and external CALL readback, growing regression campaign | 1,154 | 319 | 3,104 |
| 40 | Conservative block-local stack-home reuse and register residency, signed32 literal rematerialization, graph-facing certificate and real ABI reference campaign | 1,018 | 145 | 4,122 |
| 41 | Strict call-live classification, five preserved registers, exact save/restore frame region, independent ABI and verified liveness gates, reentrant reference tests | 825 | 59 | 4,947 |
| 42 | Physical-home dead stores across CFG edges and loops, call barriers, checked leaf frame omission and ELF replay, growing AMD64 differential tests | 751 | 8 | 5,698 |
| 43 | Explicit signed/unsigned quotient and remainder, masked shifts/rotates, fixed-register preservation, power-of-two reductions, raw divide faults and concrete machine model | 883 | 8 | 6,581 |

Counts are added/deleted lines in .mon files compared to the immediately
previous cycle (new files in full). They include Monad regression laws,
not the Python reference suite or prose. Cumulative gross additions are
not the size of the remaining backend. These counts do not estimate
percent completion from C LOC.

## Remaining work packages

| Cycle | Next deliverable | Nytrix anchor / expected gate |
|---|---|---|
| 44 | Production multi-function ELF64 native linking and driver | object.c, object64.c, format.c; independent readelf/objdump and runnable directly emitted objects |
| 45+ | Scalar SSE2 and gated SIMD, optional target features; general constant division and BMI2 scheduling | object/features.h, mach_vex, XMM load/store and machine64.c/object64.c magic division; feature-off fallback, ABI, NaN and rounding; signed/unsigned edge cases |

This is a work-package timeline, not a promise of calendar dates.
Advance components only with actual implementation and explicit tests.
An enabling port may be split over more cycles rather than claiming
unimplemented support. See CYCLE37.md through CYCLE43.md for detailed gates.

## Running and growing the corpus

The integration harness can record real host failures, advance seeds,
and replay regressions; reference-only observations remain separate
from native Monad evidence. Keep one delta archive per cycle rooted
at Compiler/. Preserve source behavior and deliver a LOC accounting
and updated roadmap each cycle.
