# Cycle 60 — native-shaped local-exec TLS and Variant II placement

Base: Cycle 59 (79/100). Estimated scoped x86-64 backend work-package
completion: **80/100**; subjective, approximately ±8 points. Native
compiler verification is still unavailable. This delta is applied over
the complete Cycle 59 tree, not the original Cycle 48 tarball.

## Raw Monad implementation

- Introduce distinct TLS typed and address-only contracts and definitions:
  `ScalarTLSContract`, `ScalarTLSStorageContract`, `GlobalTLSObject`,
  `GlobalTLSStorage`. TLS names are not ordinary data or function names.
  TLS storage is writable. Typed initializers admit literal bits (pointer
  bits must be null) or explicit zero-fill. Raw initializers admit exact
  byte images with no relocation fields or explicit zero-fill. Ordinary
  pointer initializers cannot refer to TLS symbols.
- Admit `ScalarTLSAddress`, `ScalarTLSLoad`, `ScalarTLSStore` through
  the scalar and typed CFG routes, including direct typed memory widths
  and raw addresses consumed by ordinary pointer operations. Audit their
  source effects distinctly from non-TLS effects and enforce private home
  ownership for stores.
- Emit the local-exec AMD64 sequence `64 48 8b 04 25 00 00 00 00
  48 8d 80 00 00 00 00` (mov RAX from FS:0, LEA signed TLS displacement
  from RAX). The four-byte hole starts at byte 12 and holds
  R_X86_64_TPOFF32 (23), addend 0, not PC32/PLT32. Require the exact
  instruction prefix, zero hole and disjoint instruction spans.
- Undefined TLS imports are global STT_TLS (st_info 22). Reject a TLS
  relocation to the containing function or a target simultaneously used
  as ordinary code/data. ELF readback checks symbol role, kind, addend,
  bounds, prefix and stored reference identity before accepting.
- Canonical TLS data providers use SHF_ALLOC|SHF_WRITE|SHF_TLS (1027)
  and STT_TLS. Initialized .tdata is SHT_PROGBITS; explicit zero .tbss
  is SHT_NOBITS and retains logical size without proportional file bytes.
  Independently inspect symbol metadata and replay the whole envelope.
- `Format/ELF64/TLSLayout.mon` plans a page-alignable Variant II template
  with initialized providers first, zero-fill suffix, exact provider
  order/alignment and maximum-alignment rounded block extent. It checks
  provider canonicality and rejects duplicates and wrong roles. Its
  address displacement is logicalOffset - roundedBlockExtent, rather
  than S+A-P. Independent replay reconstructs the logical offset from
  signed patched bytes. This is a pure planner/resolver, not a thread
  lifetime manager or PT_TLS executable writer.

The existing closed image linkers deliberately reject TLS providers or
TPOFF32 references, including mixed with ordinary globals. They must not
silently reinterpret TLS as a PC-relative global. GNU host linking of
the emitted reference objects supplies actual loader/thread initialization.

## Nytrix and monadc

The supplied Nytrix backend contains host-C TLS in
`runtime/gc.c:27–30`, `runtime/core.c` (e.g. 1147 and 7739),
`core/nyir.c:498`, `lower/eval.c:52–61` and
`lower/machine.c:4493`. Its `mach/arch/x86/format.c` and
`mach/linker.c` are the ELF section/relocation anchors. No TPOFF,
.tdata/.tbss or SHF_TLS emitter was found in the supplied mach subtree.
This is an original native-shaped Monad TLS implementation aligned with
AMD64 ELF semantics, not a claim of literal Nytrix source or executable
parity. The available monadc source set was consulted; no installed
monadc executable or complete core dependency tree was available.

## Executed independent tests

- All 12 scalar/CFG × SSE2/AVX/AVX2 × allocated/unallocated campaigns.
- 678 generated ELF objects; 48 pthread worker runs; 158,208 counted
  runtime comparisons from the repeated per-thread loop. Every
  represented type is exercised, including pointer and packed/wide
  vector payloads; main-thread state remains unchanged. C-provided TLS,
  native-shaped TLS provider addresses, raw wide alignment, exact
  memory access and a TLS pointer carried across a real CFG edge pass.
- 10 GNU/loader checks including independent assembly bytes comparison,
  R_X86_64_TPOFF32 and STT_TLS metadata, relocatable GNU linking and
  actual GNU-resolved logical offset relative to the thread pointer.
- 43 deliberate malformed source/ELF rejections and 3,556 randomized
  template placement/patch checks with corruption rejection.
- 37 available historical+new Python reference suites passed. Cycles
  32 and 33 lack reference scripts in the supplied history; source
  canaries remain distinct. Historical missing fixture files were
  restored in a separate replay tree, not included in this delta.
- 467 Monad modules indexed. 57/60 focused/umbrella dependency closures
  are source-path-ready; three remain blocked by inherited missing
  internal modules (25 importing modules, 38 distinct paths). Native
  checking and evaluation remain unexecuted: 60 checks and 1,236
  Boolean laws, including the 33 new TLS laws, are blocked.

## Accounting and next gate

846 added raw .mon lines, 23 removed; cumulative gross raw Monad
additions over cycles 37–60: 25,068 (same ledger methodology as Cycle 59).
The archive contains only changed/new files under Compiler/.

Next: integrate the audited TLS template into standalone PT_TLS and
separate initialized runtime block placement; install FS via the
freestanding Linux AMD64 startup contract; independently verify startup
patches and execution. Follow with initial-exec/GOT and dynamic TLS
models, extended ABI types, global optimization, and native monadc
typechecking, evaluation, actual Nytrix differential execution and
self-hosting. No native verification credit is claimed from Python,
GNU, or C results.
