# Cycle 50 — mixed FPR/vector live intervals and call-safe spills

Base: exact Cycle 49 tree, including the Cycle 49 shared XMM/YMM SysV ABI.
This is an incremental port in the existing scalar/typed CFG drivers, not
another backend or a replacement for the word/kernel compiler.

## Source research and implementation

Consulted the supplied Nytrix C backend, in particular:

- `backend/passes/value/regalloc.c`: `segment_color_at_rank` (1238),
  `segment_color_survives_clobbers` (3709), vector class conflict handling
  (4216–4295), `nyr_mach_regalloc_build_class` (5246).
- `backend/mach/arch/x86/object/regalloc.h`: typed home sizes (30),
  block-local versus spill-coloured home intervals (51), range facts and
  explicit home pinning (65–116).

The original Monad selector and frame/ABI audit, especially
`Pass/ScalarFP/Lower.mon`, `Pass/TypedCFG/Layout.mon`,
`Pass/TypedCFG/Emit.mon`, and `Target/X64/WideVector.mon`, determine the
actual safe physical register set. This is a conservative algorithm-level
port of class allocation and clobber admission; it does not copy Nytrix's
C implementation or assert parity with its global segment allocator.

### Native Monad pass

- Added `Pass/ScalarFP/VectorAlloc.mon`, which enumerates typed local
  candidates from the checked physical home plan. Only audited canonical
  negative RBP addresses are considered, not private cells, function
  parameters, block parameters or edge staging.
- Map scalar SSE, packed SSE, and wide load/store/assign instructions to
  indexed read, write, opaque-use and barrier facts. A register-resident
  interval must have exactly one definition, at least one later read of
  the correct width, and no opaque use or barrier between the closed
  endpoints. Explicit XMM1–5 operands in the original instruction stream
  and all call reserve/release/call markers are barriers.
- Colour all eligible values in checked definition order with shared
  XMM1–5. F32/F64/V128 occupy one colour; V256 occupies two distinct
  colours. No live YMM upper half depends on survival across
  `vzeroupper`. Closed endpoints intentionally forbid same-instruction
  register reuse. Pressure, calls and opaque accesses fall back to the
  original typed stack representation for the entire interval.
- Independently validate the proposed plan's owner, exact interval,
  width, legal register bank, unique pair members and noninterference.
  An empty/invalid plan or an excessive scan budget emits the unmodified
  machine. The per-home scan is capped at two million candidate × machine
  positions, preventing an unbounded allocation compile-time regression.
- Rewrite qualifying memory accesses into actual scalar register forms,
  SSE2 register moves, or two-register wide loads/stores. In particular,
  break fused whole-YMM memory publication if its source or destination
  is register-resident. No reordering, frame layout changes, or ABI
  marshaling changes. The original source and physical machine audits
  run before the optimization; the emitted ELF still goes through
  the original checked encoder, relocation pipeline and readback.
- Integrate in the linear scalar driver and per typed CFG block.
  CFG branch/edge owners are *excluded* from allocation, including
  handoff sources with a use in the current block. Return blocks include
  their final return load in the allocation region.

### Executable reference

Added `Driver/VectorAlloc.py` and connected the same reserved bank to
both reference selectors. `allocate_vectors=False` selects the original
stack-only path for differential testing. Wide direct publication from a
resident source falls back to pair reconstruction. The Python path can
assemble a resident pair into YMM0 for an AVX return or capture a call
result into a pair after cleanup; the native pass currently treats ABI
YMM address reads/captures as opaque and keeps those homes. The Python
source liveness analysis and Monad machine-access analysis are related
but not identical implementations; reference execution is not native
Monad execution.

## Validation

Two independently seeded CPU campaigns, with actual SSE2, AVX and AVX2
feature admission, scalar and CFG route, allocation on and off, and an
independent C/assembly ABI provider that clears *all 16 XMM registers*:

| Seed | Generated cases | Trials | CPU oracle observations |
|---|---:|---:|---:|
| 500050 | 32 | 128 | 49,920 |
| 500051 | 64 | 128 | 99,072 |
| Total | 96 | | 148,992 |

The independent interval checks performed 37,708 checks; over 2,400
pressure graphs, 8,896 candidate ranges obtained registers and 32,825
live candidates were left in homes. Tested mixed scalar/vector pressure,
all six V128 views, wide split/extract/insert/reinterpret, native
whole-width arithmetic publication, scalar register arithmetic and
compare, call-live spills, CFG edge and cell transfers, allocation
certificate mutations, and bit-exact results. The C harness checks both
versions against a separate integer/lane oracle.

Total generated machine text in these campaigns: 1,229,064 bytes
stack-only versus 1,123,512 bytes allocated (8.59% smaller). This is
specific to the tested corpus, not a general speedup claim. All five
historical reference suites 45–49 were also replayed successfully using
the previously supplied missing historical fixtures in a separate replay
tree; no restored fixtures enter this delta. New regressions exposed and
fixed the resident-source/fused-wide-copy path.

Native Boolean canaries cover scalar/pair rewrites, volatile call/staging
boundaries, opaque memory macros, duplicate definitions, pair width and
alias mutations, interval reuse, pressure and fused copies. The focused
import inventory resolved the new module and both drivers. Whole focused
suite inventory: 43 resolved roots, 3 historically blocked roots.
**Native monadc type-checking, native law evaluation and generated native
Monad ELF execution remain blocked:** the supplied environment contains
the compiler source distribution, not an installed monadc/bootstrap or
complete external core. Do not equate reference results with those gates.

Reproduce:
```sh
python3 Compiler/Test/Reference/optimize_cycle50.py --seed 500050
python3 Compiler/Test/Reference/optimize_cycle50.py --seed 500051 --cases 64
python3 Compiler/Test/Reference/optimize_cycle50.py --corpus .compiler-state/corpus50 --grow --replay
python3 Compiler/Test/Integration/check.py --root . --no-reference
```

## Remaining work

Global/cross-CFG liveness, splitting and eviction of active intervals,
stack-slot recolouring/frame shrinking, a larger bank or full YMM
residency, dynamic save/restore across calls, and general memory aliases
are not completed here. This pass intentionally favours a small safe
class over aggressive register selection. Next cycle: specialised
Nytrix vector operations (byte sum, per-dword popcount, and safe
feature-gated scalar POPCNT), followed by an explicit gather/addressing
contract. Native integration remains a mandatory open gate.

Gross Monad source additions: 604 lines, removed: 2 lines (including
native test laws); cumulative gross additions since Cycle 37: 15,299.
