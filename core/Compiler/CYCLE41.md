# Cycle 41 — Call-aware residency and preserved-register frames

## Concrete migration

This cycle extends the actual first-class EffectSSA-to-x86-64 ELF64 route.
It ports the semantics of Nytrix's mach_push_callee_saves,
mach_pop_callee_saves, mach_call_gpr_home_mask and
mach_flush_colored_mask_to_home / mach_flush_colored_to_home in
backend/mach/arch/x86/object64.c, and integrates with Cycle 40's local home
planner. It does not import the C backend or replace the separate
Virtual/Machine allocation pipeline.

**825 added Monad lines, 59 removed (net +766)**. Of the additions,
405 lines are the new native Monad regression module; five added lines
update the previous module's call-boundary expectations. Cumulative gross
Monad additions since Cycle 37: 4,947.

### 1. Precise local call boundaries

The planner still pins phi destinations, phi edge inputs, nonlocal
values, and nonliteral values in blocks over 512 instructions. It
rematerializes signed32 literal copies as before. Other local spans now
have two lifetime constructors:

- LocalLifetime: no call strictly between the defining instruction and
  last read. A definition by Invoke is after the call clobber; a last
  read as an Invoke argument is before the clobber. Both may use the
  volatile R8/R9/RCX/RDX bank.
- CallLiveLifetime: a call strictly inside the closed interval. The
  allocator uses R12/R13/R14/R15/RBX (in that order), spilling to the
  existing compact word pool when preserved registers are exhausted.
  It does not pretend a volatile register survives a call.

Both constructors interfere at touching endpoints. The active set
and physical stack-slot inventory continue to support reuse across
disjoint closed lifetimes. No coloring across block edges is claimed.
The old Cycle 40 allocation and unique all-stack allocation remain
checked comparison routes.

### 2. Call ABI and frame ownership

Instead of Nytrix's pushes and pops of the preserved bank, the Monad
route saves to dedicated, aligned RBP-relative words. A deterministic
mask is derived from the actual assigned preserved registers, not from
the number of values colored to them. Each physical register is saved
once and restored in reverse order after the normal return value is
loaded into RAX.

Frame regions, from RBP downwards:

1. Persistent and interval-colored value words.
2. Captured incoming parameters.
3. Exactly one save word per used preserved register.
4. Simultaneous phi transfer staging.
5. Call argument snapshots.
6. Alignment padding if necessary.
7. Outgoing stack arguments at current RSP.

The frame remains a multiple of 16 bytes after the RBP push. No extra
callee pushes change the incoming stack argument offsets or outgoing
argument order, even with an odd number of saved registers. RSP/RBP are
never allocation candidates, and RAX/R10/R11 remain scratch.

Every call operand is snapshotted before installing any outgoing
argument registers, including a volatile value whose lifetime ends at
that call. A call result is captured from RAX to its admitted stack or
resident location. A call result may itself cross a later call and
therefore use a preserved register.

### 3. Independent admission and ABI verification

HomeIntervals independently scans the complete source block to verify
whether a call falls strictly inside each proposed interval. It checks
actual last uses and the absence of phi/nonlocal reads rather than
trusting the first-fit active set or its suffix analysis. The
source-facing frame admission validates the corresponding register bank,
nonoverlapping home pairs and exact frame geometry. Thus a forged
volatile value crossing a call cannot be admitted.

Pass.Effects.CallABI additionally consumes the existing independently
verified program-point liveness in the full compile-effect-object
path. Every member of live-before intersect live-after minus result
must have a stable word, exact rematerialized literal or a preserved
resident; it may not depend on a caller-saved register surviving.

The ABI-envelope gate checks the complete prologue, disallows unauthorized
nonvolatile writes or explicit RSP/RBP changes in body fragments,
protects every save slot against body reads/writes, and requires exact
reverse restore and release on every normal return. The ELF layout
entry now repeats that envelope validation, even if the caller bypasses
the ordinary source-to-native audit. The complete source-to-native
audit remains necessary for full fragment and CFG provenance. A
nonreturning trap does not require an epilogue; exception unwinding,
CFI, global register coloring and selective caller-save spill/reload
across calls are not introduced here.

### 4. Actual hardware reference campaign

Run from the root containing Compiler/:

```sh
python3 -B Compiler/Test/Reference/optimize_cycle41.py
python3 -B Compiler/Test/Integration/check.py
```

The independent reference suite seed 410041 generates the old Cycle 40
and new Cycle 41 plans for the same SSA graphs, validates hostile
locations using a use-site scan, and generates GNU Intel assembly.
An SSA interpreter supplies expected returns and effect traces. The
native System V wrapper seeds all five nonvolatile GPRs and checks RBP
after every call. The foreign callee computes a weighted result from
eight arguments, checks alignment, records trace results, and clobbers
the caller-saved GPRs. The reentrant tests invoke a generated function
inside that callee, temporarily disabling further nesting, and compare
both the nested result and the exact combined trace. A deliberately
broken restore is rejected by the hardware wrapper.

| Evidence | Count |
| --- | ---: |
| Placement comparisons | 167 |
| Hostile location certificates rejected | 16,990 |
| Ordinary actual AMD64 executions | 5,344 |
| Ordinary foreign-call trace entries | 8,892 |
| Reentrant actual AMD64 executions | 96 |
| Reentrant foreign-call trace entries | 448 |
| Successful nonvolatile preservation checks | 5,440 |
| Deliberately faulty epilogue detected | 1 |
| New preserved-register logical occupants | 698 |

| Corpus total | Cycle 40 | Cycle 41 | Reduction |
| --- | ---: | ---: | ---: |
| Physical value words | 3,268 | 1,428 | 56.30% |
| Stack frame bytes (including saves) | 49,504 | 40,176 | 18.84% |
| Static frame-memory instruction operands | 16,761 | 13,320 | 20.53% |
| Assembled function text bytes | 113,191 | 103,396 | 8.65% |

There are 626 per-function saved-register words in the optimized corpus;
the number of resident logical values rises from 268 to 2,063. These
figures measure the independent GNU reference and include save/restore
overhead, not the actual Monad-generated object bytes. Static memory
operations do not equal dynamic traffic. The reentrant reference tests
are not a claim that production recursive linking is complete.

Integration: 34 source-path roots passed and 3 inherited roots blocked;
18 reference suites passed, two missing inherited references (32/33)
failed. All 37 native checks and 509 native laws are blocked because
the native Monad host is unavailable. Whole-tree historical inventory
still has 25 missing internal modules. The new Monad regression module
contains actual source-facing tests for call-result capture, odd save
counts, multiple normal exits and hostile object plans; it has not been
typechecked or evaluated in this environment.

### 5. Growing corpus

```sh
python3 -B Compiler/Test/Reference/optimize_cycle41.py --grow \
  --corpus .compiler-state/calls41
```

A failing graph is saved for replay; a pending checkpoint survives a
native fault. Input vectors derive from a stable graph digest. The
reentrant anchor fixtures are repeated even when the randomized count
is zero. Seed advances only on a successful campaign. The deterministic
growth run passed 7 graphs, 1,913 hostile certificate rejections,
224 ordinary and 96 reentrant executions, and advanced to seed 410042.

## Next gate

Cycle 42: dead stack-home store elimination with phi and foreign-effect
barriers, explicit save-region nonaliasing, and proven frame omission for
eligible leaf bodies. The current RBP-based preserved-register contract
must not be elided by that optimization.
