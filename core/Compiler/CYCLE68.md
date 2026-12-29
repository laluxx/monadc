# Cycle 68 — mixed-class physical register ownership

## Scope and implementation

Nytrix's backend/passes/value/regalloc.c separates register classes,
fixed clobbers and resident/spill ownership; mach/arch/x86/object/regalloc.h
distinguishes register and spill locations. This cycle extends the
Monad physical-home allocator from Cycle 67 to checked mixed typed CFGs,
rather than mechanically copying C. Three new raw compiler modules:

- **MixedRegisterEffects**: closed machine-effect inventory declares
  private reads/writes at exact widths, explicit XMM operands, and
  implicit clobber boundaries. Narrow SSE2, packed operations, word,
  wide and FMA macros, raw pointers, direct/indirect calls, variadic
  call envelopes, symbol/GOT/TLS accesses and aligned call frames are
  modeled. Variadic definitions and unknown machine instructions are
  rejected. The existing typed machine/ABI audit remains mandatory.
- **MixedRegisters**: exact physical-type lookup from certified frame
  layout, separate deterministic GPR and XMM scoring/ranking, distinct
  RBX/R12-R15 and XMM8/9 banks. Explicit original XMM operands remove
  colors from the bank. SIMD selection charges two touches per opaque
  clobber. F32/F64/V128 residents keep authority across blocks, cells
  and edge transfers. GPRs are saved/restored at all returns as before.
  XMM residents start with zero in private undefined slots, not a read
  from uninitialized frame memory. RBP homes remain reserved. Direct
  moves and SSE operands are redirected to resident registers. An
  opaque reader materializes its exact operand; a writer reloads its
  destination. Call and wide-macro barriers synchronize all selected
  XMMs; exact scalar or packed widths avoid neighboring-slot corruption.
  Pointer macro effects have individually inventoried private operands
  and a fixed scratch bank disjoint from the resident XMM bank.
- **MixedRegisterAudit**: distinct plan admission, exact transition
  checking, comparison of encoded instructions and symbol/relocation
  identity, explicit GPR frame envelope, independent ordered
  consumption of sync moves. Direct substitutions share the typed
  substitution helper; this is not a full independent semantic proof.
  The original instruction is retained intact inside opaque transitions.
  The existing independently replayed R10/R11 write-back cache is
  reused only on contiguous exact typed word regions, flushing at
  every opaque/mixed instruction or non-private address.
- **Emit**: original word-only route retained; mixed fallback attempted
  when appropriate. Any plan/transition rejection falls back for the
  whole function, cache rejection for only that word run. Original
  branch and relocation layout occurs after the rewrite.

Physical home residency is not a general per-SSA-segment interference
allocator. V256 values themselves are not selected for global XMM
residency; existing block-local allocation remains distinct. If a
machine macro exposes a partial V256 subaddress instead of the canonical
typed home, exact-width admission conservatively rejects that function.
Caller-valid external pointers must not alias private activation homes;
there is no new runtime provenance proof. Variadic definition frame
layout is unchanged. Register initialization does not initialize
source-level undefined values or change checked source semantics.

## Separate actual AMD64 reference campaign

Reference code operates on checked source operands. It uses the same
class/authority principles, but can pass residents directly to
inventoried narrow pointer selectors and uses source-local intervals to
exclude residents from opaque steps. It neither compiles nor executes
the raw Monad allocator. A real linked SysV callee destroys XMM8/XMM9
and R10/R11. The tests execute stack/vector baseline, mixed global
and mixed global+cache code via RX mappings. The 500 randomized trials
per mode cover FP calculation with a conditional edge, caller-valid
typed pointer read/write, packed integer lanes across the hostile call
and a wide split macro with live mixed homes. Results match independent
arithmetic and exact external memory oracles.

| Measurement | Result |
|---|---:|
| Actual CPU comparisons | 6,000 |
| Forged mixed plans and variadic fallback checks | 7 |
| Available historical and new reference suites | 45/45 |
| New raw Monad Boolean canaries | 32 |
| Focused source path checks | 65 passed, 3 blocked |
| Native evaluation/check | blocked (no native monadc/bootstrap) |

| Fixture | Baseline frame-memory instructions | Mixed + cache | Baseline text bytes | Mixed + cache |
|---|---:|---:|---:|---:|
| Scalar FP + calls + edges | 154 | 57 | 1082 | 1128 |
| Typed pointer + FP | 56 | 52 | 715 | 846 |
| Packed vector + calls | 178 | 24 | 1587 | 1433 |
| Wide macros + mixed homes | 187 | 27 | 1609 | 1390 |

Static frame-memory counts use objdump RBP/RSP operands, not dynamic
execution measurements. Some routines grow in text or frame size;
there is no blanket speedup claim. All three source reference modes
were compared. Existing 25 whole-tree internal missing modules and three
blocked focused roots are inherited from the supplied source archive;
historical reference suites 32 and 33 remain unavailable. Replay used
the retained historical suites (including cycle 37), not fabricated
replacements. The 32 new native canaries are present but not evaluated.

## Ledger

1042 added / 5 deleted raw Monad lines; cumulative gross additions
31,812. The fixed scoped implementation/validation rubric advances
88 -> 88.125 (roughly 88.1%). Remaining native verification is 9 of
the 11.875 missing points. The existing near-saturated CFG rubric
cannot honestly assign large additional credit for partial mixed
residency; general SSA interference coloring, register phi coalescing,
global V256 pairs and kernel/proof-artifact migration remain open.
The next high-value gate is native monadc/bootstrap and actual
entry-to-image differential; additional remaining target/ABI packages
are listed in NYTRIX-COVERAGE.md and NYTRIX-PROGRESS.md.
