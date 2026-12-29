# Cycle 54 — code symbols, declared externals and indirect SysV calls

Base: verified Cycle 53 (544 files). Incremental delta rooted at
`Compiler/`, with only added or changed files. All native implementation
and canary sources are written in Monad; the Python code is a portable
reference compiler and the C/GNU tests independently exercise its output.

## Native implementation

- **IR.ScalarFP:** `ScalarFunctionAddress name` returns the explicit Ptr
  representation for a declared fixed-prototype function.
  `ScalarIndirectCall prototype target args` checks that the target is a
  lexically available Ptr and all argument representations and arity
  match the named contract; its result type follows that contract.
  The prototype and actual runtime target are intentionally distinct.
- **Driver.Symbols:** explicit checked declaration inventory for both
  scalar and CFG object/executable routes. Validate names, duplicate
  declarations/definitions, combined function limits, parameter limits
  and packed/wide feature admission. Definitions alone supply providers;
  a prototype-only declaration emits no import unless addressed/called
  directly. No missing provider may masquerade as an entrypoint.
- **Target/Pass:** emit RIP-relative `LEA RAX,[RIP+disp32]` with the
  PC32 relocation at byte three of the instruction. Indirect calls reuse
  the ABI classifier, GPR/XMM/YMM and overflow staging, including aligned
  V256 overflow areas and whole-YMM result publication. After all staging,
  load the target's canonical Ptr home into R11 and emit `41 FF D3`.
  The indirect call itself has no ELF relocation. R11 is outside both
  argument banks; the load cannot overwrite SysV AL. Allocation treats
  indirect calls as clobber barriers.
- **Independent audit:** exact pointer home/type, call order, reserve and
  release, stage destination/width checks and wide result transitions;
  source-derived effect events distinguish address, direct call and
  indirect call, its prototype and its exact target home. In addition,
  replay the origin of every staged argument from the original source
  home list, detecting substitutions even between equally typed homes.
  Both SSA and real CFG bodies consume the same argument/effect gates.
- **ELF64:** retain the canonical six sections and existing writer,
  symbol table and defined/self-symbol indexing. Admit only PLT32
  `E8 rel32` and PC32 `48 8D 05 rel32`, both with addend -4 and an
  initially zero field. Check entire instruction spans for overlap.
  Resolve each defined function using S+A-P; reject unresolved names,
  malformed prefixes, dirty holes, absolute relocations and overlaps.
  Read back the destinations and mask each four-byte hole to verify
  all non-relocation bytes remain identical. Keep the legacy CALL-only
  relocation validator unchanged for old word paths. Typed CFG local
  branch fields are checked against symbol instruction spans.

## Nytrix anchors consulted

- `backend/mach/arch/x86/object64.c`, CALL selection near lines
  25875–25920: argument placement first, home reload into R11 and
  FF /2 indirect calls, call-clobber invalidation. Retpoline alternatives
  are explicitly not ported in this cycle.
- `backend/mach/arch/x86/format.c`, ELF64 relocation emission around
  4300–4355: explicit PC32 versus PLT32 relocation kinds and addend -4.
  Monad retains its own canonical section and readback protocol.

## Reference interface

Existing documents containing only `functions` remain valid. For
optional external declarations supply `externals` as a list of records
with `name`, `params` and `result`, using supported scalar representations.
For example (inside a module with a declaration
`{"name":"callback","params":["i64"],"result":"i64"}`):

```json
{"op":"fnaddr","target":"callback"}
{"op":"icall","prototype":"callback","target":["p",0],"args":[["p",1]]}
```

The first requires a link-time provider for callback. The second requires
a caller-valid function pointer and does not import callback merely by
naming its prototype. Ordinary `call` may name an external declaration.
Host-linkable canonical ET_REL objects support non-preemptible PC32
references; this is not shared-library PIC or dynamic symbol resolution.

## Validation

Run `python -B Compiler/Test/Reference/optimize_cycle54.py`. Observed:

| Campaign | Result |
|---|---:|
| GNU assembler instruction forms / bytes | 19 / 85 |
| Invalid typed source/declaration/closed link rejections | 32 |
| ELF/manifest/image tampering rejections | 18 |
| C/CPU campaigns (scalar + CFG; allocation on/off; SSE2, AVX, AVX2) | 12 / 12 |
| Independent runtime oracle groups | 43,520 |
| Closed canonical ELF executables | 12 / 12 |
| Available historical reference suites, Cycles 22–53 | 30 / 30 |

The test harness uses real C foreign direct calls, dynamic choice of
callbacks, memory-loaded function pointers, pointer returns, mixed
8-integer/10-double overflow and nine-YMM signatures. CFG cases include
a real branch/phi-selected code pointer. GNU readelf also confirms PC32
with addend -4. The closed compiler-generated images exit with 73.

Native source path inventory: 450 module paths, 50 focused roots ready,
3 inherited blocked roots (StrengthRuntime, OptimizeCycle32 and
OptimizeCycle33), 25 inherited missing internal paths whole-tree.
28 new native Boolean laws were written. All 53 native checks and
1,021 laws remain blocked by missing native monadc/host adapters/core;
the strict whole-tree check fails on the inherited missing modules.
Cycles 32/33 reference scripts are absent from this distribution,
not counted as passing. Cycle 37 historical fixture was restored
outside this delta solely for regression execution.

## Accounting and remaining scope

680 added and 22 removed raw Monad lines, including 288 new native law
module lines; cumulative gross Monad additions since Cycle 22: 18,921.
Fixed scoped estimate: **72/100** (Cycle 53: 69/100). No native test
credit awarded for Python/C reference execution.

**No native Monad compilation or execution is claimed.** Code-pointer
validity and actual foreign ABI correctness remain caller obligations;
there is no runtime CFI, signature-tagged function pointer, retpoline,
variadic/aggregate ABI, dynamic linker or GOT, object/global data sections,
absolute data relocation, object-address provenance or TLS support.
Next prioritize typed global storage, distinct function/data symbols,
data relocations and RX/R/RW segment layout. Broader ABI and external
native verification remain necessary.
