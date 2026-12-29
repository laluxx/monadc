# Cycle 56 — scalar SysV variadic calls and variadic activation

Base: the verified Cycle 55 tree. This delta adds source-facing raw Monad
implementation to the two established typed routes. It is not a native
Monad compilation claim. Estimated completion: **76/100** (previous 75).

## Native path

* IR: `ScalarVariadicContract`, `ScalarVariadicDefinition` and
  `CFGVariadicDefinition` distinguish fixed from variadic symbols. Function
  addresses and global function-pointer initializers recognize both roles.
  `ScalarVariadicCall name target named tail args` has an optional explicit
  indirect code target, exact named types and explicit original tail types.
  The checker matches the named contract and every original operand
  representation, verifies target pointer type, and caps the total arity.
  Ordinary fixed calls cannot invoke variadic contracts or vice versa.
* `ScalarVAStart named` is only legal inside a matching variadic owner.
  CFG phi parameters are not named ABI parameters. `ScalarVAArg type cursor`
  accepts a caller-valid pointer and consumes promoted i64, ptr or f64.
* `Target/X64/VariadicABI.mon` classifies the promoted sequence using the
  existing independent GP/XMM banks; each scalar overflow uses one
  eightbyte, with 16-byte call alignment. Unnamed binary32 is widened
  by CVTSS2SD in registers or into eightbyte stack slots; **named**
  binary32 retains its representation. The count of occupied XMM argument
  registers (including named arguments) is written to AL after all
  staging, including an optional R11 indirect-target load. The atomic
  call macro includes balanced reserve/release and the relocation offset
  is derived from the exact prefix length. Direct PLT32 uses addend -4.
* A variadic activation reserves 208 additional bytes under its usual
  frame. Before parameter snapshots, six GP registers and eight XMM
  registers are saved into the standard 176-byte area. All XMM save
  operations use unaligned SSE2 stores. The 24-byte descriptor is
  disjoint from the register-save area and ordinary homes; eight bytes
  of padding preserve alignment. A start resets gp_offset, fp_offset,
  overflow_arg_area and reg_save_area. The first overflow position skips
  named overflow eightbytes. The va_arg macro chooses the correct bank
  until exhausted (GP limit 48, FP limit 176), then increments the
  overflow pointer by eight. Bank advances are 8 and 16 bytes.
* The existing typed result capture and fixed SysV return classes
  remain unchanged. Both straight-line and CFG sources have the same
  caller and callee ABI. A va_list pointer may be passed to a fixed
  external helper or carried through block parameters.
* Independent machine replay checks exact named and tail representations,
  ordered argument homes, direct/indirect mode and target home, cursor type
  and location, frame size and required save prologue. A variadic invoke
  cannot be inserted into a fixed-call staging window. The optimizer treats
  opaque argument homes as non-resident and the call as a barrier.
  CFG scope admission separately checks accessible homes. The audit is
  structural, not a proof of arbitrary pointer provenance or full general
  machine equivalence.

## Nytrix anchors consulted

Supplied `backend/mach/arch/x86/object64.c`: approximately 25843–25867
for final AL assignment and 26100–26220 for VA_SAVE, VA_START and VA_ARG
register/overflow transitions. These mechanisms informed the typed Monad
implementation; no dependency on the C emitter or assembler is added.

## Reference interface

An optional `"variadic": true` flag on a function or external declaration
specifies the scalar variadic contract. JSON operations:

* `callvar`: target symbol, named list, tail list, args list (named + tail).
* `icallvar`: prototype symbol, pointer target operand, named, tail, args.
* `vastart`: named list (exactly the owner's function parameters, not phi).
* `vaarg`: type, arg (the descriptor pointer).

The portable Python reference emits bytes and ELF, not assembly text.
It is for testing the same domain and is not the native compiler.
The external linker receives the fixed named arity for direct variadic
imports; the source checker validates the actual tail signature.

## Validation

* `python -E -B Test/Reference/optimize_cycle56.py`: 12 C/CPU campaigns
  (straight-line/CFG × split SSE2/AVX/AVX2 observed on this host ×
  allocation enabled/disabled), 433,152 individual oracle comparisons,
  12 executed closed images, and 30 expected source rejections.
  Ten shape families test empty, integer, mixed, FP/named overflow,
  pointer and interleaved register/stack cases; direct C receiver,
  C-to-generated callee, generated-to-generated, indirect symbol and
  caller-provided pointer. Eleven separate AL-count cases test 0–10
  floating operands, preceded/interleaved by GP stack staging.
  Further checks cover C-created and Monad-created descriptors passed
  across calls, cursor reset, CFG loop/phi transport, f32/f64/pointer
  results, and values live across an allocated variadic call. GNU C
  compilation and actual CPU execution exercise the reference objects.
* All 33 available reference suites spanning Cycles 22–56 (including
  this cycle) pass in the historical replay tree. Cycle 32 and 33
  scripts are absent from the supplied source set; historical Cycle 37
  fixture is restored in the replay tree only. No old fixture is added
  to the delta.
* Source inventory: 458 .mon modules; 53/56 focused dependency roots
  ready; 3 inherited blocked roots (StrengthRuntime, OptimizeCycle32,
  OptimizeCycle33), 25 inherited missing whole-tree internal paths.
  The new VariadicABI root has complete internal path closure.
* 26 new native Boolean canaries cover exact bytes, layout, representation
  rejection, scope, direct relocation, indirect no-relocation, argument
  substitution, save/initialization tampering, register allocation
  barrier, closed scalar/CFG images and external object emission.
  Total 1,097 native Boolean declarations are blocked, not passed:
  native monadc/complete core and checking/evaluation adapters are
  unavailable in this environment. No native compile/typecheck or
  generated image execution credit is inferred from Python/C results.

## Accounting and limitations

785 raw .mon additions, 18 deletions; 21,398 cumulative gross raw Monad
additions in the tracked series. The delta contains only changed/new
files rooted at Compiler/. No deletions are required.

Scope is the AMD64 SysV scalar subset (i64, ptr, f32, f64). All integer
values already have word width. No structs/unions, long double, narrower
C integer default promotions, vector varargs, Win64, or other ABI is
admitted. No independent va_copy/end lifetime tracking or bounds checks:
one activation-owned descriptor resets on each start; aliases share that
cursor. As in C, the descriptor must not outlive its activation, the
caller must supply the actual type and sufficient arguments, and raw
pointers/indirect targets must be valid at runtime. va_end has no machine
cleanup in this restricted ABI; source lifetime semantics are not modeled.
No runtime AVX dispatch, general alias/provenance analysis, or dynamic
linker is claimed. Native type and execution validation remain mandatory.

Next: broaden typed ABI to aggregate classes and independent cursor-copy
semantics, or progress initialized-storage format gaps (BSS/TLS/GOT)
while retaining native verification as an explicit completion gate.
