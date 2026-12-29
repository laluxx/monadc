# Cycle 59 — Address-only storage, ELF64 NOBITS and compact zero-fill images

Base: the verified Cycle 58 tree. Estimated scoped x86-64 backend
completion **79/100** (previous 78). The native source port and
independently executed reference evidence are kept separate.

## Raw Monad implementation

* `IR/ScalarFP.mon`: distinct `ScalarStorageContract name size alignment
  writable` for address-only storage, as opposed to a scalar or vector
  global. Byte extent and alignment are explicitly bounded and checked,
  lookup preserves the object's data role and true extent, and a raw
  buffer cannot appear as a function. Valid alignments are powers of
  two from 1 through 4096; each individual logical extent is 1 through
  16 MiB. `Pass/ScalarFP/Check.mon` rejects direct typed load/store of
  an address-only symbol, rather than fabricating a scalar
  representation. Its address remains a ptr in both scalar and CFG IR.
  The external-contract driver rejects malformed extent/alignment.
* `IR/Globals.mon`: `GlobalStorage` defines arbitrary bounded storage
  with explicit size, alignment and writability. `GlobalZeroFill`
  requests writable NOBITS storage for either a raw buffer or a
  typed `GlobalObject`; `GlobalByteImage` holds exact initialized
  bytes and up to 4096 checked pointer-field relocations for raw storage.
  Function fields and data fields use distinct target checks. Each
  field has an aligned, disjoint, eight-byte zero hole wholly within
  the byte image, and its target logical extent is independently
  checked, including forward references and self references.
  Typed data-pointer initializers now also accept address-only targets
  and check the addend against their full extent. Initialized zero
  bit literals retain prior behavior: explicit zero-fill is opt-in.
* `Format/ELF64/DataObject.mon`: NOBITS has a distinct
  `DataZeroRelocatable name alignment size file` constructor,
  separate logical `data-object-size` and actual byte content, no
  relocation sites and no materialization proportional to zero
  storage. The canonical one-provider ET_REL has a .bss SHT_NOBITS
  section (flags ALLOC|WRITE), an empty .rela.bss, STT_OBJECT symbol
  with the full logical size, symtab/strtab/shstrtab. The new
  section offset calculator uses the object's actual alignment
  through a page, including for PROGBITS. The NOBITS section consumes
  no physical payload bytes; independent field checks and canonical
  replay validate header fields, zero region padding, table metadata,
  symbol extents and actual file length. Old initialized object
  encodings at their existing alignments are preserved.
* `Driver/Globals.mon`: compiles validated zero-fill definitions
  through the NOBITS writer and initialized storage through the
  PROGBITS writer. Multiple raw pointer fields emit independent
  R_X86_64_64 zero holes; data initializers and code PC32 references
  may target the logical extent of NOBITS. Both typed routes, global
  entrypoint compilation and aggregate adapters use the shared
  source/contract/object pipeline.
* `Format/ELF64/GlobalLink.mon`: stable initialized-first RW
  placement followed by separately aligned BSS symbols. File-backed
  padding remains actual zeros; padding after the file-backed extent
  is logical zero-fill, not file data. Separate lane memory extent is
  independently replayed to check object alignment, exact order,
  disjoint spans, permissions, file boundaries and zero gaps; no
  initialized object may follow a NOBITS placement. An empty lane
  retains its inert byte; a BSS-only RW lane has zero file payload.
  Symbol resolution uses logical object size for pointer-addend
  bounds. Code and absolute-data relocation masks still compare all
  non-hole bytes against originals.
* `Format/ELF64/GlobalImage.mon`: explicit file and memory extents
  for the final RW PT_LOAD. RX and R remain exactly file-backed,
  page-aligned and disjoint, with non-executable RW and non-executable
  stack. The loader supplies the zero-filled region for
  p_memsz > p_filesz, including when p_filesz is zero. The image
  ends at the physical file extent, not the memory extent. The
  independent envelope reader recomputes expected segment positions,
  file/memory sizes, virtual addresses, permissions and padding.
  The old initialized-image interface remains a wrapper where
  memory size equals file size.

## Nytrix anchors consulted

Compared the supplied Nytrix `backend/mach/arch/x86/format.c`:
`ny_c_bss_section` (1561–1563), zero-initializer / relocation
rejection and omitted BSS payload (1924–1941), NOBITS section
header type (2293–2302). Also `backend/mach/linker.c`:
`l_copy_input_sections` skips NOBITS (150–164), allocatable section
placement and separate writable file/memory extents (around 740–825),
file-backed copy bounds and relocation handling (around 946–975).
The Monad version uses a distinct logical-storage constructor,
typed source contracts, canonical independent object replay and
separate physical/memory lane certificates instead of copying
the Nytrix C implementation. Existing source and tests from the
Monad compiler's fixed-size global storage and static linker form
the base of this change.

## Reference interface

For an explicit typed zero-fill global:
`{"name":"counter","type":"i64","writable":true,"init":{"zero":true}}`.
For a raw address-only zero buffer:
`{"name":"buffer","size":8193,"alignment":4096,"writable":true,"init":{"zero":true}}`.
An initialized raw storage declaration has the same size, alignment
and writability, with `"init":{"bytes":[...],"relocations":[...]}`;
the relocation list is optional, exact bytes length is mandatory.
Each field is `{"at":8,"function":"callee"}` or
`{"at":16,"data":"buffer","offset":8192}`. These represent explicit
pointer fields, not fabricated absolute address bits. External
address-only declarations use the same name/size/alignment/writable
contract without init. A C-compatible provider remains required
when actually linking such a declared symbol.

## Validation

* `Test/Reference/optimize_cycle59.py`: 12 C/CPU configurations
  (ScalarFP/TypedCFG, observed split SSE2/AVX/AVX2, allocation on/off),
  **13,764,252 oracle checks** (primarily byte-by-byte initial-zero
  verification by C, plus generated loads/stores, pointer identity,
  alignment, callbacks, external storage and true CFG edge transport).
  The GNU system linker consumes the emitted ET_REL objects; a
  separately assembled GNU NOBITS object verifies the section
  type/flags/size/alignment, and GNU ld -r preserves NOBITS.
* 60 successful closed Linux ELF executions returning 73, including
  pure BSS with no RW file bytes, partial-page and page-sized
  initialized RW prefixes, a maximum-size 16 MiB zero-filled mapping,
  and 12 cross-cycle aggregate variadic adapter executions with
  genuine BSS record scratch storage. The largest omitted payload
  is 16,777,216 bytes. In addition, 24 expected SIGSEGV tests validate
  protections against stores to raw read-only storage and execution
  from BSS. These are isolated reference images, not native Monad.
* 4,096 randomized mixed-lane layouts give 12,288 malformed-placement
  rejection checks; 63 source/ELF malformed or unsupported contract,
  initializer, relocation, NOBITS metadata and program-header
  mutations reject. Exact logical last-byte addends work while
  one-past-addends, duplicate/unaligned/dirty holes and overflowing
  lane extents are rejected.
* All 36 available executable reference suites covering Cycles
  22–59 pass, with Cycle 37 fixture restored in historical replay
  only; Cycle 32 and 33 reference scripts are absent from the source
  distribution (not invented or counted as passed).
* Source inventory: 465 .mon modules; 56/59 focused dependency
  roots path-ready, three inherited blocked roots (StrengthRuntime,
  OptimizeCycle32, OptimizeCycle33). 25 importing modules have
  unresolved internal paths in the full inventory (38 distinct
  missing module paths); none newly introduced by this cycle.
* 35 new native Boolean canaries cover distinct source roles, true
  storage extents, explicit typed zero-fill, invalid size/alignment,
  field bounds/overlap/roles, compact NOBITS, section and symbol
  tampering, initialized large alignment, zero-only mappings,
  file/memory bounds and tampering, lane replay, logical BSS symbols
  and both native source-to-image paths. All **1,203** native
  inventoried Boolean declarations remain blocked: the native
  monadc/complete core and checking/evaluation adapters are not
  supplied here. No claim is made of native type checking,
  native execution or complete behavioral equivalence to Nytrix.

## Accounting and remaining scope

821 raw Monad line additions, 96 deletions, 24,222 cumulative gross
raw Monad additions in the tracked series. This delta contains only
changed/new files under Compiler/, no paths removed.

The scope is bounded, fixed-address AMD64 SysV ELF64 static
compilation. Each lane is bounded to 16 MiB including alignment
gaps; raw initializers allow up to 4096 aligned pointer fields.
Writable zero-fill is explicit; read-only zero storage can be written
as initialized PROGBITS. No runtime provenance/bounds proof for
escaped raw pointers, TLS, dynamic linking, GOT/PLT construction,
general ELF input, other platform formats or native self-hosting is
claimed. The user-facing completion estimate is a fixed category
rubric, not a LOC ratio. Reaching 100% requires an installed complete
native Monad toolchain and actual differential/native image evidence
in addition to the remaining port work.

Next: TLS/GOT/dynamic relocation infrastructure, wider aggregate
storage or exact typed ISA/intrinsic coverage, while preserving the
full native verification gate.
