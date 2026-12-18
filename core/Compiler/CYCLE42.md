# Cycle 42 — dead physical homes and zero-frame leaves

## Implemented port

Nytrix anchors: `backend/mach/arch/x86/object/home_dse.h`
(`mach_home_dse_analyze`) and `backend/mach/arch/x86/object64.c`
(`mach_encode_function_with_dead_frame_omit`). The C implementation
probes encoded instruction references against counted stores and may
retry with a smaller or omitted frame. The Monad port instead exploits
the typed ISA and explicit nominal CFG already present in the backend.

* `Pass/Effects/DeadHomes.mon`: backward physical value-slot liveness
  over all original blocks and emitted phi bridges, including successor
  unions and loop fixed points. A write is removable only when no read
  observes its slot before overwrite or exit. Reads hidden in ALU/CMP/
  literal-IMUL operands participate. Parameter, callee-save, phi staging,
  call snapshots and outgoing arguments are not candidates.
* Foreign calls observe every candidate slot conservatively, and their
  entire canonical fragments are preserved; return capture and ordering
  remain unchanged. Terminator preparation is retained verbatim.
* An independent ordered-subsequence check against original suffix
  observations validates each proposed deletion using a checked post-fixed
  liveness bound. Missing successors conservatively retain all homes.
  Duplicate labels, budget overruns or rejected certificates retain
  original blocks. The pass is limited to 4,096 value words, 256 blocks,
  32,768 fragment/atom work units and 128 fixed-point rounds.
* `Pass/Effects/FrameOmit.mon`: forward a captured parameter only from
  its exact incoming ABI register, only if that register is not written
  anywhere in the function and there is no intervening foreign call.
  Stack-passed parameters are not forwarded. After pruning and forwarding,
  a whitelist requires every remaining instruction to be register/immediate
  only, with no RSP, RBP, nonvolatile GPR or external call. The original
  prologue and return release may then disappear. Otherwise the canonical
  frame and parameter captures survive.
* `Pass/Effects/Object.mon`: the admitted source witness remains
  unchanged. The final emission plan is applied before branch relaxation,
  relocation placement and ELF writing. The relocation and exact-text
  readback gates independently replay the selected emission plan.
  New accessors expose actual frame bytes, removed stores and frame
  omission independently of the source frame ownership record.

The pass deliberately does not compact partially used frames, perform
arbitrary RSP-relative rebasing, use a red zone, remove arithmetic producing
dead results, or optimize calls/saves. Asynchronous unwind metadata remains
outside the current backend contract. These choices favor a small, auditable
leaf rule instead of reproducing the C byte-pattern pass verbatim.

## Validation

19 new nullary Monad-facing laws cover overwrite, ALU reads, CFG joins,
loops, phi routes, foreign barriers and captures, duplicate labels, missing
targets, forged deletion certificates, overwritten incoming ABI registers,
stack arguments, calls, nonvolatile/RSP rejection, bad forwarding and the
real source-to-object pressure fixture. The native object text reduction law
compares canonical and optimized encoding paths.

The independent reference suite analyzes GNU Intel assembly operands,
walks each proposed dead store forward through the original CFG, generates
both baseline (Cycle 41) and optimized functions, assembles and links
them, runs each on AMD64 and checks return values and exact foreign traces
against the SSA interpreter. The inherited hardware wrapper checks all
nonvolatile GPRs including RBP; the foreign callee clobbers volatile GPRs
and checks call alignment. Native results below refer to GNU reference
assembly, not bytes emitted by an executed Monad compiler.

| Evidence | Count |
|---|---:|
| Graph pairs | 204 |
| Actual AMD64 executions | 6,528 |
| Successful ABI preservation checks | 6,528 |
| Foreign trace entries checked | 4,860 |
| Certified reference store removals | 767 |
| Live/barrier reference stores protected | 1,028 |
| Frame-free reference functions | 15 |
| Synthetic path-check assertions | 7 |

| Reference corpus metric | Cycle 41 | Cycle 42 | Reduction |
|---|---:|---:|---:|
| Stack frame bytes | 32,144 | 31,856 | 0.90% |
| Static frame-memory instruction operands | 10,475 | 9,661 | 7.77% |
| Assembled function text bytes | 88,168 | 83,376 | 5.43% |

The corpus includes intentionally spill-heavy fallback fixtures; these
numbers are not a benchmark of all workloads, dynamic memory traffic, or
compiler wall-clock speed. The new reference lane is separate from Cycle
41's reentrant campaign, which remains registered in integration.

Integration: 35 source-path roots passed and 3 inherited roots blocked;
19 reference suites passed and two missing inherited references (32/33)
failed. All 38 native checks and 528 native laws are blocked without a
Monad host adapter. The whole-tree historical inventory still has 25
missing internal modules. The new focused source path has no missing
internal modules; source inventory is not native typechecking.

## Growing the regression corpus

```sh
python3 -B Compiler/Test/Reference/optimize_cycle42.py --grow \
  --corpus .compiler-state/homes42
```

Failures save reproducible graphs, a pending checkpoint survives a native
fault, and the next seed is committed only on success. Stable graph digests
select input vectors. A short growth run (18 randomized graphs plus the
12 anchors) passed 960 executions and advanced from seed 420042 to 420043.

## LOC and next gate

Compared with the exact Cycle 41 baseline: 751 added and 8 removed Monad
lines, net +743, including test laws. Cumulative gross additions for
Cycles 37–42: 5,698 Monad lines. Python and prose are excluded.

Cycle 43: implement actual x86-64 division/remainder and shifts/rotations,
including explicit signed/unsigned and trap/count semantics, before wider
constant-division strength reductions or multi-function direct linking.
