# Cycle 58 — SysV aggregate variadics and independent cursors

Base: the verified Cycle 57 tree. Estimated scoped x86-64 backend
completion **78/100** (previous 77). This is a new raw Monad source
slice with independent executable reference tests. It is not a claim
that a native Monad compiler has successfully compiled the new source.

## Raw Monad implementation

* `IR/Aggregates.mon`: explicit variadic aggregate prototypes;
  specialized direct and indirect adapter roles with a typed tail.
  The source-facing normalized call contract preserves its original
  scalar types and record storage pointers. Only unnamed **scalar**
  f32 is promoted to f64 at the foreign boundary; named f32 and f32
  record fields are not promoted. Fixed adapters reject variadic
  prototypes and variadic adapter roles reject fixed prototypes.
* `Target/X64/AggregateABI.mon`: actual physical GP/SSE occupancy,
  rather than number of source arguments or fields. A pure native
  cursor transition model with exact register-save/overflow pieces,
  widths, offset alignment and complete bank capacity checks supplies
  independently inspectable transition obligations.
* `Target/X64/AggregateBridge.mon`: specialized outbound variadic
  staging uses the promoted foreign placement and the unpromoted
  normalized snapshot, including CVTSS2SD at the appropriate width
  even for a stack destination. The existing independent placement
  audit verifies the promoted shape. AL is set to the actual occupied
  SSE count immediately after argument placement (and after loading
  the indirect target into R11). PLT32 direct relocations follow the
  actual encoded prefix, indirect calls are relocation-free.
* Variadic exports allocate the standard 176-byte register save area
  and a separately aligned activation-owned 24-byte descriptor
  before the normalized call. All incoming argument registers are
  saved before named snapshots. The descriptor's GP offset includes
  hidden sret, FP offset counts occupied SSE slots, and overflow
  pointer skips every named spilled eightbyte, including MEMORY
  aggregates. The normalized fixed body receives a cursor pointer
  **last**, after the optional record-result destination and named
  scalar/record storage arguments. Private named by-value regions are
  independently replayed including the additional cursor home.
  Named stack extent is bounded by the maximum admitted 254*8 slots,
  not a scalar-only count.
* A record-shape cursor adapter (`AggregateCursorRead`) takes
  `(cursor ptr, destination ptr) -> ptr` using an admitted prototype's
  record result as the shape witness. The witness is not a raw call;
  no symbol relocation is emitted. For small records, compare both
  required bank capacities before any record load or offset update.
  If both fit, consume integer and SSE save slots in their independent
  orders and copy each exact four/eight-byte chunk to the result.
  Otherwise consume the entire object from overflow and advance only
  that pointer by the rounded eightbyte size. MEMORY records always
  take overflow. Dynamic short branch offsets are length-derived and
  checked. RDI, RSI, R8, RCX, RDX and RAX are caller-saved scratch.
* `ScalarVACopy destination source` and `ScalarVACopyHomes` provide
  a checked pointer-result operation in ScalarFP and TypedCFG. All
  three descriptor qwords are snapshotted before any store, so the
  cursors can subsequently advance independently; self-copy also
  works. A source-vs-machine ordered effect records both exact home
  origins. The frame ownership audit, CFG block scope and opaque
  vector-access tracking include both operands. The operation returns
  the destination pointer. The save and overflow area pointers remain
  borrowed from the original live activation; their pointees are not
  duplicated.
* Driver admission, declaration construction, arity, linkage and
  static/global object composition support the new roles across both
  typed routes. The raw aggregate signature namespace remains distinct
  from the ordinary scalar signature namespace. Existing fixed
  aggregate adapters and scalar varargs stay supported.

## Nytrix anchors consulted

Compared the supplied Nytrix code with the existing Monad compiler:
`backend/core/text.c` default C float promotion (1399–1431);
`backend/mach/arch/x86/object64.c` aggregate register banks and
rollback (25453–25540, 25646–25725), final AL placement
(25843–25859), register save slots and scalar cursor setup/selection
(26100–26190); `backend/lower/machine.c` variadic call flags and
optimization barriers. This slice extends the existing typed Monad
layout/adapter design with explicit mixed-bank aggregate reads and
descriptor copies; it is not a mechanical C translation.

## Reference interface and validation

The reference adds `"variadic": true` to an aggregate prototype.
`varimport` and `varindirect` require a `tail` representation list;
`export` uses the prototype's variadic bit to choose the cursor-last
body contract; `varead` uses a record-result prototype as a shape
witness. A `vacopy` expression has `dest` and `src` pointer operands.
Aggregate shapes are the same bounded natural records as Cycle 57.

* `Test/Reference/optimize_cycle58.py` passes 12 configurations:
  ScalarFP / TypedCFG × observed SSE2 / AVX / AVX2 × allocation off/on.
  **544,140 C/CPU oracle comparisons**, verified by actual host C
  ABI calls and execution of separately emitted ELF objects, including
  12 executed closed images returning 73.
* Twelve named/tail families exercise register fit and rollback,
  both exhausted banks, named MEMORY and mixed records, scalar float
  promotion in registers and on stack, a range of record shapes and
  empty tails. Each generated body interleaves reads from two copied
  descriptors, compared against C va_copy and va_arg. Seven record
  result shapes exercise mixed-register returns and hidden sret.
  Assembly AL probes verify direct and indirect count staging.
  Guard-page tests (60 cases) check exact-width result stores and
  cursor transitions; descriptor copy checks return pointer, exact
  24-byte write and self-copy. A real CFG edge passes the copy's two
  pointer arguments through block parameter homes.
* 4,096 randomized signatures supply 16,384 malformed-plan/role
  rejection checks; 22 malformed source cases reject across routes.
* All 35 available reference suites spanning Cycles 22–58 pass.
  Historical replay retains the restored Cycle 37 fixture; missing
  reference scripts for Cycles 32 and 33 are not invented.
* Source inventory: 464 raw .mon modules, 55/58 focused dependency
  roots path-ready, three inherited blocked roots (StrengthRuntime,
  OptimizeCycle32, OptimizeCycle33). 25 importing modules have
  unresolved internal paths in the full inventory (38 distinct
  missing module paths); none newly introduced by this cycle.
  The new AggregateVariadicABI test root has full internal closure.
* 24 new native Boolean canaries cover promoted shapes, occupied
  banks, sret offsets, exact cursor transitions, bank rollback,
  tail width, invalid states/roles/plans, relocation invariants,
  independent copy effect order, machine audit substitution, both
  global image paths and a CFG copy edge. The native check/evaluation
  adapters, native monadc/complete core are unavailable: all 1,168
  inventoried Boolean laws remain **blocked**, not passed.
  The Python reference machine code was tested; the raw Monad
  implementation has not been natively type-checked or executed.

## Accounting and scope

616 raw Monad line additions, 13 deletions, 23,401 cumulative gross
raw Monad additions in the tracked series. The delta contains only
changed/new files under Compiler/, no deletions required.

Only SysV AMD64, scalar i64/ptr/f32/f64 and bounded flat natural
records (1–16 fields, <=64 bytes) are admitted. No nested/packed
records, arrays, unions, SSEUP/vector fields, long double, subword
integer promotions, first-class aggregate SSA, Win64 or general
lifetime/provenance enforcement are claimed. Cursor and result
storage must be valid; record destinations must be disjoint from
live cursor/save/overflow storage; descriptors must not outlive
their activation. va_copy destination storage must be at least
24 bytes, as required by the caller-valid pointer contract. A
normalized variadic export body is fixed arity and cannot reset
the adapter's cursor through ScalarVAStart. A record cursor read
does not dynamically validate that the next supplied argument has
the requested type, just as a C va_arg call has a type contract.

Next cycle: expand variable-sized/aligned and zero-initialized
global storage and ELF64 BSS, or further typed aggregate/ISA
coverage. Keep native verification and differential execution
as explicit completion gates.
