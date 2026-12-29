# Cycle 64 — function-wide typed CFG optimization

Base: Cycle 63 (81.5/100). Estimated scoped x86-64 backend work-package
completion: **83.5/100** (+2 points in CFG/optimization/liveness/allocation).
This is a work-package estimate, not the percentage of proved correctness.

## Why this cycle

Stop treating every new relocation or opcode as an independent milestone.
The typed backend already has broad selection and ABI support. It needs
whole-function optimization, a canonical dataflow model, and eventual
native integration. This cycle changes the default checked CFG lowering
rather than adding an unused optimization helper.

Nytrix anchors consulted: x86/object/regalloc.h (live segment home
intervals and spill-slot coloring) and x86/object/home_dse.h (private-home
reference/store counting). Monad uses typed checked source facts instead
of copying C or scanning arbitrary encoded instruction bytes. The two
backends have distinct IR contracts.

## Raw Monad implementation

- Typed block-body banks now share physical slots across disjoint block
  lifetimes when their ordered parameter/local representations form
  compatible prefixes. A maximal compatible extension is selected
  deterministically. Function parameters and private cells stay in a
  permanent prefix; edge staging is allocated in a separate typed bank
  region. Incompatible representations do not alias. This is safe even
  when a transfer's source and destination coincide or form a cycle:
  the existing parallel-copy scheduler and origin replay are retained.
- The independent frame audit checks physical plan count/stride, source
  parameters and cells, exact typed slices, bounds, and separation of
  every staging range from every body range. Body access scope still
  admits only the current block's logical homes. The admitted CFG source
  size cap remains in place as a resource bound; overlay does not relax
  validation or claim full global interval coloring.
- New Pass.TypedCFG.CellLiveness converts non-addressable private cells
  to canonical Graph FlowNode/FlowEdge facts. Uses are upward-exposed
  reads; definitions are writes; branch successors are deduplicated.
  The existing Backward/Certificate solver and independent least-point
  replay certify inter-block liveness, including loops and diamonds.
  Solver failure falls back to original lowering.
- Tail-first per-step pruning drops a CheckedCFGWrite only when the
  cell is absent from the certified immediately following live set.
  Original source and all value-producing steps, operand numbering,
  types, calls, pointer/global/TLS effects and traps remain unchanged.
  Zero initialization is emitted only for entry-live cells. No cell
  address escapes through TypedCFG's cell interface; caller-visible
  pointer/global/TLS memory is never part of this dead-store domain.
- Default cfg-lower-function uses the optimized checked body; the
  separate unpruned function remains for differential use. The normal
  driver still rechecks source, audits machine body/edge schedules and
  emits through the existing typed ELF route.
- The old Cycle 47 native frame, scope, handoff and copy canaries are
  revised to reflect actually overlapping physical source/destination
  homes. Eleven new native Boolean laws exercise cyclic liveness,
  overwrites, zero initialization, preserved evaluation, frame/physical
  mutations and full native executable construction. No native test is
  claimed to have run in this environment.

## Independent reference evidence

Reference lowering mirrors the two changes and independently replays
private-cell liveness by synchronous rounds. The campaign additionally
uses existential CFG path search (read before first write) to check
both sets and individual store decisions, rather than relying solely on
the producer's equations.

| Measured campaign | Result |
|---|---:|
| 128-block function stack allocation, unoptimized → optimized | 3,088 → 48 bytes |
| Same function machine text | 10,802 → 5,770 bytes |
| Dead explicit stores removed from that function | 257 |
| Old/new executable calls, chain/diamond/loop/cyclic phi | 546 |
| All 12 admitted scalar, pointer, packed and wide cell representations, old/new CPU | 192 |
| Isolated old/new external call and hardware trap results | 4 |
| Random cyclic graphs / path-oracle checks | 360 / 107,139 |
| Oracle-verified dead stores | 10,652 |
| Random heterogeneous frame inventories / rejected mutants | 300 / 599 |

The 128-block example is deliberately shape-compatible. Its 98.4% frame
size reduction is not a compiler-wide benchmark or general speedup claim.
Machine text reduction is 46.6% for that example. The typed memory tests
check observable initial zero, reachable live store, deleted dead store,
and unchanged external byte guards. The old/new comparison uses the
same independent AMD64 reference backend, not native monadc output.

**41/41 available reference suites passed** in historical replay (including
Cycle 64); the Cycle 32 and 33 reference scripts are absent and explicitly
reported as failures of inventory. The additional all-representation
campaign passed in the final Cycle 64 suite.

477 Monad modules indexed. 61/64 focused paths ready. Three paths remain
blocked; 25 importing modules, 38 distinct missing internal paths. 64
native checks and 1,361 Boolean laws blocked by unavailable native host
and missing core modules; monadc is not installed here. Path checks are
not parsing, typechecking, law execution, machine output or self-hosting.

## Accounting and revised roadmap

468 raw Monad lines added, 50 removed; 28,181 cumulative gross additions
in cycles 37–64. In addition to the core raw changes, this delta includes
the independent reference implementation and campaign, updated integration
inventory and coverage ledger. Apply over Cycle 63 only.

Next cycles should be driven by closed end-to-end gates:

1. Whole typed SSA value liveness/edge projection and call-crossing
   allocation: globally correct program-point live sets, reusable spill
   regions, phi coalescing, pressure/eviction and cross-representation
   ownership. The private-cell analysis made here is not that whole
   allocator. Heterogeneous incompatible frame prefixes still reserve
   separate slots; no cross-block register residency yet.
2. Consolidation with legacy word/effect/kernel paths: replace divergent
   selector/allocation plumbing through explicit adapters, with regression
   and ABI replay. Do not silently reinterpret effects or kernel typing.
3. Native bootstrap unblock: restore/import the actual missing core
   modules and establish a runnable monadc. Native check/evaluation,
   real generated image execution and Nytrix differential are mandatory.
   Do not substitute invented implementations or Python evidence.
4. Close remaining material ABI, math and format contracts in families
   rather than isolated micro-cycles, and move completion only when
   implementation and applicable gates pass.

Native validation is the hard ceiling on a final 100/100 claim.
