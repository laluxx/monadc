# Cycle 55 — typed global storage and segmented ELF images

Base: verified Cycle 54 (548 files). Incremental delta rooted at
`Compiler/`; no deletions or replacement of unchanged files. The new
native implementation is Monad, reusing the existing typed SSA/CFG,
pointer memory, ABI and ELF layers. Python/GNU/C provide independent
reference execution, not native Monad evaluation.

## Native implementation

- **IR.ScalarFP / IR.Globals:** add distinct `ScalarDataContract` with
  name, representation and writability, separate from fixed function
  contracts. `ScalarGlobalAddress`, `ScalarGlobalLoad` and
  `ScalarGlobalStore` are source-facing expressions. Check ownership
  of the name, exact representation and writability, and require a typed
  value for stores. Reading or addressing a function as data and directly
  calling a data contract are rejected. Direct stores return the address
  of the object, as with the pointer-store route.
- **Global initialization:** fixed-size typed I64, Ptr, F32, F64, V128
  and V256 objects, exact unsigned bit initializers and natural
  representation alignment (4/8/16/32 bytes). Pointer bit literals are
  null only. Explicit function and data pointer initializers preserve
  symbolic references; data byte offsets must be within the target,
  and function offsets must be zero. Support forward/self references
  and typed external data contracts. Definitions and declarations share
  a duplicate-checked namespace. External declarations do not fabricate
  providers. Wide global storage works under the SSE2 split policy,
  independent of a wide function's AVX-only ABI.
- **Pass.ScalarFP:** atomic named address/read/write machine macros
  emit RIP-relative LEA RAX and exact-width memory operations via
  the existing raw pointer selector, with PC32 at the four-byte field.
  SIMD write source homes are opaque to local allocation. Independent
  source-derived effect replay distinguishes function/data address,
  typed global read, and typed global write (including the exact source
  home); scope and call-state checks prevent hijacking frame offsets.
  Both scalar and typed CFG routes use these checks.
- **Format.ELF64.DataObject:** separate canonical six-section ELF64
  data-only ET_REL objects, one STB_GLOBAL/STT_OBJECT provider per
  object, `.data` with WA or `.rodata` with A, corresponding
  relocation section, symtab/strtab/shstrtab. Defined/self references
  use index two. Raw data objects support 1/2/4/8/16/32-byte alignment
  and bounded payload lengths; typed definitions have exactly their
  type's size. Only aligned R_X86_64_64 holes with nonnegative addend,
  eight zero bytes, and nonoverlapping ranges are admitted. Header-field
  readback and exact canonical replay reject forged contents, sizes,
  flags, symbols and relocation records.
- **Format.ELF64.GlobalLink:** consume previous canonical code objects
  and new data objects, check complete provider/import inventory,
  duplicate code/data names, entry and relocation roles. PLT32 may
  target only functions; PC32 may target code or data. The ELF import
  records remain STT_NOTYPE; role is enforced at source and by defined
  provider/relocation admission. R_X86_64_64 writes the true virtual
  address S+A, with zero function addend and bounded data offset.
  Compute text-relative PC32/PLT32 and absolute addresses separately.
  Place each data object with its declared alignment; read back each
  resolved field and mask just authorized bytes to independently
  check all other source contents and alignment gaps.
- **Format.ELF64.GlobalImage:** fixed-base Linux AMD64 ET_EXEC, three
  disjoint page-aligned PT_LOAD segments (RX headers/text, R constants,
  RW mutable data) plus non-executable PT_GNU_STACK. No page is both
  writable and executable. File/memory sizes are equal; no BSS yet.
  Empty R or RW lane receives a single inert zero byte instead of a
  zero-length PT_LOAD. Reconstruct the expected plan, check all ELF
  and program header fields, zero padding and exact file length.
- **Driver.Globals:** compile/verify mixed scalar and CFG bundles and
  closed segmented executables. Code-only callers keep the previous
  byte-compatible writer/linker. Extern-only modules may use the
  declared-object API and a compatible external linker.

## Nytrix anchors consulted

- `backend/mach/arch/x86/format.c` near lines 1485–1565:
  separate text and data RELA writers, defined and imported symbols,
  section-relative offsets and R_X86_64_64 data relocations.
- `format.c` near lines 1621–1850: data region, named sections,
  independent relocation tables, section flags and alignment. The
  Monad port uses its own deliberately smaller canonical one-provider
  protocol rather than cloning the wider Nytrix object format.

## Reference interface

The existing `functions` and optional `externals` schema still works.
A new optional `globals` list contains definitions:

```json
{"name":"counter","type":"i64","writable":true,"init":{"bits":40}}
{"name":"alias","type":"ptr","writable":false,"init":{"data":"counter","offset":0}}
{"name":"callback","type":"ptr","writable":false,"init":{"function":"callee"}}
```

Extern data declarations use `{"name":"external","type":"i64","writable":true}`.
Named expressions:

```json
{"op":"gaddr","target":"counter"}
{"op":"gload","target":"counter","type":"i64"}
{"op":"gstore","target":"counter","type":"i64","value":["p",0]}
```

Code objects and data objects are returned together by reference
`compile_objects`, with the existing function-only ABI manifest.
`compile_executable` chooses mixed linking for nonempty global definitions
and retains the legacy code-only closed linker otherwise.

## Validation

Run `python -B Compiler/Test/Reference/optimize_cycle55.py`. Observed:

| Campaign | Result |
|---|---:|
| GNU independent ELF sections / relocatable bundle link | 3 / 1 |
| Invalid source/declaration/closed link rejections | 50 |
| Object, relocation, provider and image corruption rejections | 41 |
| C/CPU campaigns (scalar + CFG, allocation on/off, SSE2/AVX/AVX2) | 12 / 12 |
| Runtime oracle groups | 247,296 |
| Closed mixed ELF executable campaigns | 12 / 12 |
| Expected real Linux faults (write R/RX; execute R/RW) | 8 / 8 |
| Empty RO/RW segment success cases | 4 / 4 |
| Large multi-page data object/lane case | passed |
| Historical reference suites Cycles 22–54 available | 31 / 31 |

C tests exercise all 12 represented types through pointer wrappers,
exact byte reads/writes and natural alignment, mutable function
pointers, self and interior aliases, foreign code/data symbol
initializers and direct foreign loads/stores. CFG tests include actual
branch-selected global stores. The closed program exits with 73.
GNU readelf confirms STT_OBJECT, PC32 and absolute64 relocations; GNU ld
and cc successfully link emitted code/data objects. The multi-page
closed test uses 8,256 read-only and 10,000 writable data bytes.

Native source path inventory: 456 modules; 52 focused roots resolve
and 3 inherited roots remain blocked (StrengthRuntime, OptimizeCycle32,
OptimizeCycle33). 25 inherited missing internal module paths remain in
strict whole-tree inventory. 50 new native Boolean laws were written.
All 55 native compiler checks and 1,071 native laws remain blocked
because monadc/host adapters/core are not installed. Cycles 32/33
reference scripts are absent and not counted as passing. Cycle 37
historical fixture remains restored outside this delta for regression
execution.

## Accounting and remaining scope

1,692 added and 4 deleted raw Monad lines, including a 496-line native
canary module. Cumulative gross Monad additions since Cycle 22: 20,613.
Fixed scoped estimate: **75/100** (Cycle 54 72/100). No native verification
credit awarded for Python/C reference execution.

**No native Monad compilation or execution is claimed.** The new source
lane admits fixed-size initialized typed objects; raw data objects can
have arbitrary bounded byte extents, but there is no general aggregate
layout or source-level variable-sized global allocation yet. A global
address returns a raw Ptr and inherits the existing caller-valid pointer
contract; direct named stores are checked, raw pointer escapes are not
statically provenance/bounds checked. C interop here uses non-PIE,
non-preemptible PC32 references; no dynamic/GOT/PIC, TLS, BSS, weak
symbols, section merging, variadic/aggregate ABI, CFI or retpolines
are claimed. Next prioritize SysV variadic calls and the register-save
area/va_list contract, with further math/instruction selection work.
