# Cycle 57 — SysV natural-record aggregate ABI adapters

Base: the verified Cycle 56 tree. Estimated backend completion **77/100**
(previous 76). This is a raw Monad source port with separate executable
reference evidence, not a native Monad compilation claim.

## Native implementation

* `IR/Aggregates.mon`: explicit natural record layout and prototypes,
  checked field widths, alignment and bounded storage. This slice supports
  flat nonempty records of i64, ptr, f32, f64 (1–16 fields, at most 64
  bytes), and the corresponding scalar argument/result classes. Natural
  field alignment and tail padding are derived instead of trusting
  caller-supplied offsets or arbitrary machine class flags.
* `Target/X64/AggregateABI.mon`: classify each small eightbyte INTEGER
  or SSE, with integer dominance if fields share a chunk. A record
  larger than 16 bytes is MEMORY. Independent GP and FP cursors allocate
  every required piece atomically or roll the entire record back to
  the stack, preserving both cursor positions for later arguments.
  Ordered stack slots are rounded to eightbytes and the final outgoing
  reservation aligns to 16. Return classification assigns RAX/RDX
  and XMM0/XMM1 independently; MEMORY results consume the hidden RDI
  pointer and return it in RAX. The placement replay walks the source
  and candidate separately, checking exact pieces, bank capacity,
  spill feasibility, stack order and total extent.
* `Target/X64/AggregateBridge.mon`: typed bounded import and export
  machine-byte adapters. Ordinary normalized function parameter/result
  contracts consist of scalars and pointers: indirect target first
  (when present), then record-result destination (when present), then
  logical arguments, with each record passed as a storage pointer.
  The actual foreign ABI is by value. Imported record inputs are
  copied/staged into register pieces or outgoing stack locations from
  that storage before the foreign call; returned pieces are written
  into the designated destination. Memory-result import passes that
  destination as sret. The normalized record-return result is the
  original destination pointer.
* Export adapters allocate disjoint private storage for each by-value
  parameter, capture exact bytes without disturbing still-live incoming
  register arguments, then call a normal scalar/CFG body. Small result
  buffers are separately allocated and zero initialized (including
  padding); oversized result storage is the incoming sret pointer.
  The body receives the normalized storage pointer; it must write
  the result itself, and the adapter publishes the actual ABI return
  registers or original sret pointer. Each private-region offset and
  total frame extent is independently replayed and checked before
  byte emission. An ordinary scalar return needs no repackaging.
* Scalar copies and partial chunk accesses use dword/qword MOV or
  MOVSS/MOVSD at their exact object width; 4-byte tails cannot overread
  or overwrite neighbouring bytes. RAX scratch handles stack copies,
  R10 is the borrowed-storage address, R11 the indirect target.
  Copies do not clobber already staged argument registers. The adapter
  does not invoke an assembler, runtime helper, or generic unchecked
  inline assembly. Direct calls have canonical PLT32 holes with the
  exact emitted prefix length, indirect calls have no relocation, and
  aggregate address adapters return a PC32 LEA result without declaring
  the raw prototype as an ordinary scalar-callable symbol.
* `Driver/Aggregates.mon`: distinct raw prototype namespace, normalized
  declaration generation, fixed export-body signature matching,
  uniqueness and arity admission, ELF object roundtrip readback and
  closed executable integration for ScalarFP and TypedCFG. Also composes
  with Cycle 55's global data objects and RX/R/RW closed linker. Raw
  aggregate symbols cannot be used with ordinary scalar calls; an
  aggregate address adapter can expose a raw code pointer to an
  indirect import. Ordinary definitions remain the only entrypoints.
  A nontrivial CFG body can carry private record pointers through phi
  edges. No changes were required to the existing raw scalar or CFG IR.

## Nytrix anchors consulted

Supplied `backend/mach/arch/x86/object64.c`: aggregate parameter home
materialization around 16991–17030; independent register banks and
aggregate classification around 25453–25540; MEMORY by-value copying
and two-pass placement around 25646–25725. Also the use of
`nyr_mach_sysv_aggregate_parameter` in `machine64.c` near 11006.
These were compared with the Monad compiler's existing ScalarABI,
typed checkers, pointer encoding and ELF object/global drivers.
The new bounded implementation uses typed records and explicit
adapters rather than replicating Nytrix's C emitter or its internal
encoded aggregate type flags.

## Portable reference interface

Both existing Python typed route entry points accept optional
`aggregate_prototypes` and `aggregate_bridges`. A prototype has
`name`, `params`, `result`, with scalar representations as normal
strings or a record written as `{"fields":["i64","f64"]}`.
Bridges have `role`, `name`, and `prototype`, with these roles:

* `import`: direct foreign call, normalized adapter symbol.
* `indirect`: normalized adapter takes an explicit code pointer.
* `export`: raw prototype name must equal bridge name; `body`
  identifies an ordinary defined fixed-arity normalized function.
* `address`: normalized zero-argument function returns the raw
  aggregate function's address through PC32.

The reference validates the complete namespace and normalized body
contract, generates adapter bytes, and attaches checked arity/call/
address metadata. It calls the existing Python scalar or CFG compiler
with only normal scalar/ptr declarations, then combines their canonical
objects with adapter objects. Normal globals remain available.

## Validation

* Final `python -E -B Test/Reference/optimize_cycle57.py`: 12 C/CPU
  configurations (ScalarFP/TypedCFG, observed split SSE2/AVX/AVX2,
  allocation on/off), **1,726,680 C-oracle checks**, 12 executed closed
  images including direct and indirect aggregate adapters using global
  buffers and a raw code-address adapter. 20 record layouts have
  independent C compile-time size/alignment/offset assertions.
  Fifteen checksum shape families force both GP and FP bank exhaustion,
  single-bank rollback, mixed classes and interleaved stack arguments.
  All record result shapes exercise C-to-generated export, direct and
  indirect generated-to-C imports, normal typed wrappers and
  generated-to-generated calls. Pointer/f32/f64/i64 scalar return
  classes are separately exercised.
* A real CFG branch/phi body (not only a lift of straight-line code)
  passes the same C oracle. Four by-value mutation families prove in
  the executable reference that an exported body writes its private
  copy while an alias of the original input remains unchanged.
  36 protected-page cases cover 4-, 12- and 20-byte records, guard
  boundaries, exact tail writes, and unaligned borrowed storage.
* 4,096 randomized signatures independently replay plans and frame
  regions, giving 24,576 explicit malformed-plan/extent rejection
  checks. 30 malformed source programs reject across both routes.
* All 34 available reference suites spanning Cycles 22–57 pass
  (including this cycle). The supplied snapshot is missing Cycle 32
  and 33 reference scripts. Cycle 37 fixture was restored in historical
  replay only, not added to this delta.
* Source inventory: 463 .mon modules, 54/57 ready focused dependency
  roots, three inherited blocked roots (StrengthRuntime,
  OptimizeCycle32, OptimizeCycle33), 25 inherited missing internal
  paths in the whole source inventory. The new AggregateABI test
  root has complete internal import-path closure.
* 47 new native Boolean canaries cover exact layout/classification,
  rollback, hidden sret shift, return classes, tail byte encodings,
  plan and frame tampering, namespace admission, code-address
  relocations, global images and real CFG phi transport. **1,144
  native Boolean declarations remain blocked**, not passed: native
  monadc/complete core and checking/evaluation adapters are unavailable.
  The path inventory and executable Python/C reference are separate
  evidence; neither proves native Monad parsing, type checking,
  execution or equivalence.

## Accounting and remaining scope

1,387 raw .mon additions, zero deletions; 22,785 cumulative gross
raw Monad additions in the tracked series. The delta contains only
changed/new files under Compiler/, no deletions required.

This is a fixed-arity AMD64 SysV natural-record ABI **adapter** slice,
not first-class aggregate SSA or complete C struct support. Nested
records, unions, arrays, packed/unaligned field layouts, subword
integral fields, long double, vector/SSEUP fields, aggregate varargs,
va_copy/lifetime tracking, Win64 and other target conventions remain
unimplemented. Record buffers must be caller-valid storage of the
declared size and alignment contract, and an export body must not
retain a private by-value argument pointer beyond its activation.
Memory return destinations must obey the actual C ABI aliasing rules.
The normalized export body's returned pointer is not trusted as a
replacement for destination storage. Global functions can get raw
aggregate code addresses only through an address bridge (or a supplied
valid pointer); there is no unchecked raw aggregate call through
the ordinary scalar signature table. No native validation credit
has been awarded.

Next: extend aggregate varargs and independent va_copy/cursor handling
or progress BSS/TLS/GOT while retaining native verification as an
explicit completion gate.
