# Cycle 61 — freestanding initial-thread TLS, PT_TLS and checked startup

Base: Cycle 60 (80/100). Estimated scoped x86-64 backend work-package
completion: **80.5/100** (subjective, not a percent of formally proved
correctness). The limited increase is intentional: this completes the
standalone initial-thread slice, not all TLS models, platforms, runtime
thread creation, provenance or native self-hosting. Apply this delta over
the Cycle 60 tree.

## Implementation in raw Monad

- `Format/ELF64/TLSImage.mon`: checked ELF64 layout separates ordinary
  RX/R/RW segments, a read-only initialized template PT_LOAD, and the
  PT_TLS descriptor. The template file offset and virtual address are
  separately page-aligned; virtual placement follows the entire RW
  memory range rather than its file extent. A zero-only TLS template
  maps one inert byte while PT_TLS.p_filesz remains zero. PT_TLS.p_memsz
  is logical template extent. The file never materializes the runtime
  zero-fill block. The independent reader checks all six program headers,
  file/memory extents, addresses, permissions, stack NX, padding and the
  immutable template bytes.
- Variant II runtime placement reserves the rounded block immediately
  before the aligned thread pointer plus a 64-byte minimal TCB in the
  ordinary RW segment's zero-memory suffix. TP is at least 16-byte aligned
  and respects template alignment up to 4096; moving the whole block
  (rather than changing its size) preserves the Cycle 60 GNU-validated
  TPOFF32 formula. Combined ordinary BSS and TLS storage each support
  the prior 16 MiB limit, with bounded alignment/TCB overhead.
- `Format/ELF64/TLSStartup.mon`: fixed 88-byte Linux AMD64 startup copies
  the initialized template prefix using CLD/REP MOVSB, writes FS:0's self
  pointer, performs arch_prctl(ARCH_SET_FS), and calls the normal entry
  only when the syscall succeeds. Nonzero result exits 127, before any
  source TLS access. The initial stack is not modified before CALL.
  Four startup immediates (template VA, runtime block VA, copy length,
  TP) and the entry rel32 field are independently read and checked;
  every remaining startup opcode, register, branch, syscall and exit
  tail must match exactly.
- `Format/ELF64/TLSLink.mon`: closed-world source/object inventory,
  canonical object readback, duplicate/missing/wrong-role rejection,
  ordinary code/data lane placement, and distinct TPOFF32 vs PC32/PLT32
  vs ABS64 patch domains. The entry and all relocation targets are
  reconstructed from final bytes. The exact non-relocation text and
  data bytes are checked. Ordinary references/absolute pointers cannot
  resolve TLS symbols; no TLS address is interpreted as a fixed normal VA.
- `GlobalTLSPlaced` exposes the TLS image plan without fabricating
  ordinary absolute TLS symbols. The source bundle driver automatically
  selects TLSLink for TLS providers/references and verifies with the
  matching reader; the scalar, CFG and aggregate/variadic adapter routes
  share it. The existing ordinary raw linker remains explicitly restricted.
  The portable scalar and raw-object CLIs accept mixed objects and retain
  atomic publication.
- Correct five inherited duplicate guard fragments across three native
  files (Driver/Globals.mon, Format/ELF64/StaticLink.mon,
  Format/ELF64/GlobalLink.mon), found by Cycle 61 source inspection.
  Cycle 60's legacy raw-link rejection laws now test the restricted route
  directly; the new high-level driver supports standalone TLS.

## Nytrix anchors and compiler availability

Supplied Nytrix uses C _Thread_local in runtime/gc.c:27–30,
runtime/memory.c:177 and :271, runtime/core.c:7737–7741, and other
runtime/analysis caches. The supplied mach/arch/x86/format.c and
mach/linker.c are the section/relocation anchors; no PT_TLS/TPOFF/SHF_TLS
implementation was found within the supplied mach subtree. The new
standalone path is original Monad-shaped code for the compiler's
freestanding canonical ELF envelope, not a literal port of an observed
Nytrix TLS startup. The supplied monadc/Compiler tree was the baseline;
no installed native monadc executable or complete core was available.

## Executed independent tests

- **108** closed ELF64 images, across **12** scalar/CFG × SSE2/AVX/AVX2
  × allocation on/off configurations. Every supported scalar, pointer,
  packed and wide representation flows through typed TLS; 6,882
  counted exact typed checks. Actual CFG edge transfer, nested function
  calls, ordinary global aliases, indirect callbacks, initialized/zero
  TLS, unreferenced TLS and aggregate variadic adapter integration pass.
- 768 independent metadata checks using GNU readelf and structural
  program-header readback. A combined 16 MiB ordinary BSS and 16 MiB
  TLS zero-fill image remains under 32 KiB.
- Four real permission checks: writes to runtime TLS succeed; writing
  or executing the immutable template and executing the runtime block
  fault. Two independent raw probes confirm FS:0 self identity, zero
  TCB tail, SysV entry stack alignment and immutable source template
  after runtime mutation. A real seccomp policy rejects arch_prctl and
  the resulting process exits 127 as required.
- Two CLI executions (source and raw object/manifest) pass. 66 deliberate
  malformed executable/header/startup/relocation/provider checks reject.
  1,280 randomized geometry corruptions reject.
- **38/38 available reference suites** passed, including Cycle 60's
  hosted GNU/pthread tests. Cycles 32–33 lack historical reference
  scripts; a separate historical replay tree retained prior fixtures.
- 471 Monad modules indexed. 58/61 focused/umbrella dependency closures
  are source-path-ready; three remain blocked (25 importing modules,
  38 distinct missing internal paths). Native checking/evaluation
  unavailable: 61 native checks and 1,266 Boolean laws blocked, including
  30 new Cycle 61 laws. The native startup byte canary was compared with
  the independently generated reference literal, but that is not native
  typechecking or execution.

## Accounting and next gate

**1,111 added raw Monad lines, 21 deleted; cumulative gross raw Monad
additions 26,179** in the existing Cycles 37–61 ledger. Three new
implementation modules and one new native test module are included.
Archive root is Compiler/ and only changed or new files are included.

This runtime is for a freestanding Linux AMD64 initial thread only.
No libc-compatible TCB/DTV, dynamic loader, actual pthread creation,
initial-exec/general-dynamic TLS or shared-object PIC/GOT is claimed.
The source-level raw pointer promise remains caller-valid memory.
Next: initial-exec TLS and general GOT/PIC relocation contracts,
followed by broader ABI and cross-block allocator/optimization work.
Actual native monadc compilation, evaluation, Nytrix differential and
self-hosting remain the largest verification gate.
