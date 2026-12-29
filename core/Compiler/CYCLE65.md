# Cycle 65 — Global nominal SSA liveness and typed spill-home coloring

Base: Cycle 64 (83.5/100). Estimated scoped x86-64 backend work-package
completion: **85.5/100**. The two-point increase is assigned only to
CFG/optimization/liveness/allocation, not native certification.

## Implementation and integration

Nytrix's x86/object/regalloc.h exposes separate block-local and spill
interval pools, typed widths, and live-segment constraints. This cycle
implements the corresponding lifetime/ownership concepts using Monad's
actual checked SSA representation, not a copied C backend.

- Exhaustive raw Monad operand projection for all 80 represented scalar,
  vector, call, variadic, external-memory and TLS expression constructors.
  No catch-all that silently misses the operands of a future expression.
- Nominal SSA value identities: function parameters shared across blocks,
  distinct phi parameter and local-definition identities per block.
  A CFG edge reads its source arguments, while target phi definitions
  kill incoming names at entry. Duplicate-target conditional edges merge
  their distinct uses. Existing canonical Graph/Backward/Certificate
  supplies the least fixed point and ProgramPoint exposes checked point
  data, including values live across a call.
- Closed, inclusive live intervals from each definition through its last
  real use (including branch conditions, all edge inputs, return, call
  arguments, private stores and external effects). Every definition has a
  home even if its value is dead, so effectful/trapping expressions are
  never erased by coloring. All phi destinations remain distinct at
  entry. Read and definition at the same instruction interfere.
- A deterministic exact-type slot pool is shared across mutually exclusive
  blocks, even when their logical type layouts are permuted or
  incompatible by prefix. Expired intervals can reuse a slot within a
  block. ABI homes/private cells remain persistent; edge staging stays
  separate and uses the existing checked prefix-bank allocation. All
  scalar, pointer and narrow/wide vector types retain their exact type
  and frame stride. This does not type-pun physical slots.
- ScalarIndexedHomes maps logical operand ordinals to actual noncontiguous
  or repeated physical ordinals. Checked handoff lists use the true phi
  destination map, preserving the existing cycle-breaking parallel-copy
  scheduler and origin replay. Coincident source/destination moves are
  free, without a new speculative coalescing heuristic.
- Independent forward logical-owner replay checks the source step order,
  rejects stale reads and same-instruction operand/result alias, checks
  distinct incoming and staging homes, exact type and persistent/stage
  disjointness. It does not recompute the interval allocator.
- The production driver builds one frame from original checked source,
  passes it through lowering, independent audit and emission. Importantly,
  private-cell DSE must not change the allocation's source facts: the
  optimized body may omit stores but never changes SSA value numbering.
  Certificate failure uses the existing prefix-frame fallback in Monad.
- The native physical-stream vector register allocator remains active for
  unique eligible homes, including its call, opaque-operand and edge
  barriers. Reused physical homes are not offered as unique producers.
  The Python reference uses logical identities for its existing XMM
  allocator. This cycle is global SSA liveness plus typed stack/spill
  coloring, **not** global register residency, register eviction,
  callee-save allocation or live-interval splitting.
- Old exact-layout regression laws and Cycle 64's benchmark explicitly
  select the prefix mode; normal compilation selects the new colored
  mode. Fourteen new native Boolean laws exercise the actual colored
  frame, nominal identities, edges, points, call survival, mutants,
  explicit physical mapping, and executable construction.

## Reference campaign (actual AMD64 output, not native monadc output)

| Measured campaign | Result |
|---|---:|
| 2,001-value straight-line arithmetic stack frame | 16,016 → 32 bytes |
| Same generated machine text | 35,936 → 24,023 bytes |
| 32-block heterogeneous layout frame | 4,992 → 384 bytes |
| Physical exact-type homes in mixed layout | 156 → 12 |
| Old/new executable arithmetic, calls, loops, diamonds, cyclic phi and 100 randomized CFGs | 4,526 results |
| All 12 representations, colored/prefix, vector allocation on/off, external memory | 384 results |
| Isolated hardware divide traps | 2 |
| Random cyclic graphs / independent path and interval checks | 360 / 1,793,150 |
| Independently replayed point checks | 31,086 |
| Independently tested colored edges | 10,464 |
| Coincident phi moves (no copy) | 3,612 |
| Recycled non-overlapping interval pairs | 19,255 |
| Invalid same-instruction allocation mutants rejected | 5,534 |

The arithmetic frame shrinks by 99.8% and generated text by 33.1%;
the heterogeneous frame shrinks by 92.3%. These are deliberately selected
stress fixtures, relative to Cycle 64 prefix storage; they are not a
general speedup or a benchmark of compiled Monad source. The independent
path oracle tests whether each nominal value can be read before its
definition or phi kill; interval pair checks and owner mutation tests
are distinct from the worklist solver's fixed-point replay.

All 42 available historical reference suites (including Cycle 65)
passed in the combined replay tree. Cycle 32 and 33 reference programs
are absent and are reported as inventory failures, not passes.

## Accounting and remaining gates

806 raw Monad lines added, 60 removed; 28,987 cumulative gross raw Monad
additions in cycles 37–65. Four new raw modules (operand adapter, global
liveness, home coloring, native canaries), integrated with the existing
checked compiler and executable driver.

481 Monad modules indexed. 62/65 focused source dependency roots are
path-ready; 25 importing modules, 38 distinct missing internal paths.
65 native checks and 1,375 Boolean laws blocked: monadc is absent from
this workspace, and reconstructed core sources are incomplete. This is
a path/declaration check, not parsing or typechecking.

The most meaningful next implementation packages are:

1. Bridge the legacy word/effect/kernel compilation paths to the unified
   typed IR and certified value/home allocation; explicit adapters and
   effect/ABI equivalence tests should retire duplicate lowering routes.
2. Global register residency (including call-crossing saves, interval
   splitting, eviction, and phi coalescing), on top of the certified
   value liveness now shared by the typed CFG backend. Preserve exact
   memory contracts and existing SIMD/SysV barriers.
3. Restore the actual missing core modules and runnable monadc to run
   native checks, laws, real generated machine output, native Nytrix
   differential and repeatable self-hosting. This is the hard remaining
   gate, not something reference-only tests can certify.
4. Close remaining material instruction, ABI, relocation, and format
   families as cohesive work packages rather than isolated micro-cycles.

Apply this delta over Cycle 64. No whole-tree replacement is implied.
