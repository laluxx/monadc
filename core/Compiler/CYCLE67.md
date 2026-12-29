# Cycle 67 — physical word registers, call preservation and split spills

## Scope

Nytrix's `backend/passes/value/regalloc.c` separates fixed clobbers,
call-crossing values, live segments and post-allocation verification.
`backend/mach/arch/x86/object/regalloc.h` distinguishes resident and
spill home intervals. Cycle 67 implements a checked word-only physical
allocation layer on top of Monad's existing certified frame coloring,
not a line-for-line C port. All Cycle 66 canonical typed executable
routes inherit the new allocation when admitted.

## Raw Monad

- **Pass.TypedCFG.WordRegisters**: a closed eligibility test admits only
  the audited i64 physical machine family (fixed word operations,
  exact frame loads/stores, ordinary direct SysV calls and checked
  stack staging). The bounded-depth radix counter counts each physical
  home's static machine touches, including frame snapshots and edge
  transfers. Deterministic highest-frequency selection assigns up to
  five frequently accessed homes to RBX/R12-R15. These physical home
  identities remain authoritative in those registers across every
  control-flow edge and direct call. Original stack homes remain reserved;
  aligned, disjoint save slots extend the frame by at most 48 bytes.
  The original prologue saves the incoming registers before transforming
  parameter/cell initialization; every normal return restores precisely
  the selected bank. Existing checked parallel phi copies work without
  special casing swapped or coincident register homes.
- **Volatile write-back allocation**: unselected word homes remain
  memory-backed but can enter R10/R11 as clean reloads or dirty definitions.
  A bounded next-touch lookahead chooses the farthest-next-use victim
  and bypasses a new candidate that would displace a sooner-needed
  resident. Dirty evictions spill to the exact original home before
  reuse; a boundary flushes all remaining dirty owners. Every fragment
  begins with an empty volatile map. Calls, magic division, stack
  adjustments, opaque memory operations, explicit cache-register
  operands and control-flow handoffs end the region. There is no
  speculative read of an uninitialized home.
- **Pass.TypedCFG.WordRegisterAudit** is separate from the allocation
  heuristic. It checks unique register/home inventories, frame extent,
  actual global moves and popcount forms, exact save/restore registers
  and addresses, and original call-symbol identity. Its independent
  cache replay uses distinct logical tokens for authoritative home
  contents, stale memory and original registers. Every emitted move,
  reload, and spill is replayed against the original access, allowed
  physical home set, final cache owners and required result. Barrier
  spills and end-of-fragment flushes are independently checked. A global
  rejection falls back for the entire function; a cache rejection falls
  back only to the independently checked global fragment.
- **Pass.TypedCFG.Emit** integrates the optimizer after the existing
  source/physical-frame audit and before branch/relocation encoding;
  `cfg-emit-stack-for` preserves explicit comparison with the previous
  stack/vector route. A typed register-to-register word move is added
  to the field encoder; it is not admitted from source machine streams.

## Reference campaign (actual AMD64, not monadc-generated output)

The reference driver selects global homes from checked source accesses
and uses the same class/authority policy, with a separate source-level
bounded lookahead rather than executing the raw Monad machine-stream
planner. It retains explicit stack, global-only and global-plus-cache
modes. Reference tests execute all three code paths, including actual
native code called through ctypes and checked static ELF linking.

| Campaign | Result |
|---|---:|
| Actual AMD64 program comparisons | 6,666 |
| Real SysV caller sentinel checks (all five nonvolatile GPRs) | 900 |
| Independent randomized cache operations | 16,000 |
| Randomized cache evictions | 2,071 |
| Randomized dirty writebacks | 2,050 |
| Isolated division fault checks | 2 |
| Invalid plans / mixed fallback checks | 5 |

The 90 randomized CFGs exercise taken/not-taken branches, explicit phi
payloads, and an ABI-conforming assembly callee which checks incoming
stack alignment and deliberately destroys R10/R11. The pressure kernel
uses 12 parameters (including stack arguments), 18 live temporaries,
hot persistent inputs and a direct call. The assembly preservation
wrapper explicitly saves its original caller's nonvolatile registers,
sets all five sentinels, copies stack arguments, calls the generated
functions and checks that every sentinel survives. Recursive calls,
loops, parallel phi swaps and long sequential arithmetic are included.

| Measured fixture | Cycle 66 stack | Global GPR | Global + cache |
|---|---:|---:|---:|
| 2,001-value serial arithmetic text (bytes) | 24,023 | 20,045 | 20,045 |
| Serial frame-memory instructions (objdump static count) | 4,002 | 6 | 6 |
| Pressure frame-memory instructions | 237 | 123 | 99 |
| Combined 98-function test text (bytes, compiled units only) | 201,528 | 169,122 | 169,354 |
| Pressure frame size (bytes) | 256 | 304 | 304 |

Static counts are counts of instructions using RBP/RSP memory operands
in disassembly, not dynamic runtime or cycle measurements. Global
allocation substantially reduces frame traffic even though the reserved
frame becomes larger. The volatile cache trades a small text increase
over global-only for fewer memory accesses on the pressure fixture.
No general speedup is claimed. The complete reference cache campaign
recorded 123 hits, 18 evictions, 11 dirty writebacks, 118 fills across
the compiled test module.

## Native canaries and limits

33 new native Boolean laws exercise encoding, selected-bank constraints,
radix ranking, opaque/variadic fallback, frame extent, exact nonvolatile
save/restore, call identity, real production linking, stale-read,
missing/wrong-spill, fabricated-owner and call-boundary mutants, farthest
next-use eviction and bypass, and explicit old/new object emission.

The allocator is deliberately restricted to the admitted i64-only
machine family. Mixed FP/SIMD, pointer/opaque memory, indirect calls,
variadic, and future unclassified machine instructions take the
unchanged prior stack/vector route. This is global *physical home*
residency plus split volatile cache segments, not yet general
per-SSA-live-interval register interference allocation, mixed-class
global residency, arbitrary cross-edge register coalescing, unwind
metadata, or removal of now-unneeded frame slots. The exact existing
source/physical-frame audit is a precondition. Native raw replay and
typechecking remain unexecuted because the actual monadc and incomplete
core distribution are unavailable.

## Accounting and status

1,087 gross raw Monad lines added, 3 removed; 30,770 cumulative gross
raw Monad additions in cycles 37–67. Three new raw modules including
the native canary module. 487 modules indexed; 64 of 67 focused roots
path-ready, 25 importing modules still referencing 38 distinct missing
internal paths. 67 native checks and 1,428 Boolean laws remain blocked.
Inventory is not a native typecheck.

Estimated scoped completion: **88/100**, up from **87/100**. The increase
is assigned to CFG/backend allocation only. Native verification
remains 1/10; the estimate is subjective, not a measured percent of C
translated or fully certified parity.

Next package: generalize safe global allocation to mixed scalar/SIMD
word homes and opaque/fixed-register boundaries, then finish the
kernel proof-artifact migration and remaining ABI/format families.
Native monadc/core restoration remains necessary for 100%.

Combined historical replay: all 44 available reference suites passed,
including Cycle 67. Cycle 32 and 33 reference programs remain absent and
are reported as inventory failures, not passes. Apply this delta over
Cycle 66 only.
