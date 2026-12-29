# Cycle 63 — general-dynamic TLS and checked GD-to-LE relaxation

Base: Cycle 62 (81/100). Estimated scoped x86-64 backend work-package
completion: **81.5/100** (subjective, not a percent of formally proved
correctness). Apply over Cycle 62.

## Raw Monad implementation

- Three explicit source forms, `ScalarTLSGDAddress`, `ScalarTLSGDLoad`
  and `ScalarTLSGDStore`, reuse the existing TLS provider, writable,
  representation and operand contracts. Both scalar and typed CFG
  lowering emit a distinguishable resolver effect; address/load/store
  are audited separately from local-exec and initial-exec. The implicit
  resolver is reserved; a GD expression cannot admit a user-supplied
  `__tls_get_addr` signature or storage provider.
- The canonical AMD64 general-dynamic TLS macro is exactly 16 bytes:
  `66 48 8d 3d 00 00 00 00 66 66 48 e8 00 00 00 00`.
  It carries R_X86_64_TLSGD (19) at +4 and R_X86_64_PLT32 (4) at +12
  targeting __tls_get_addr, both with addend -4. The TLS descriptor goes
  to RDI; the resolver returns a pointer in RAX. The normal aligned
  function frame surrounds the atomic call. Typed pointer-access code
  follows the resolver for reads/writes. The writer and reader reject
  malformed prefix, hole, symbol role, addend, missing/reordered pair,
  wrong resolver symbol, extra resolver reference and self-resolution.
  An ordinary explicit reference to the reserved resolver is not admitted
  in this canonical protocol. The relocation inventory preserves pair
  order; absolute/PC32/GOT/IE/LE forms remain distinct.
- Machine ownership admits GD only in idle call state; stores require
  an exact typed physical home. The allocation pass regards every GD
  macro as a caller-saved vector-bank clobber barrier. GD stores also
  mark their value home opaque so that no value is consumed from a live
  caller-saved register across the call. The portable SSA allocator
  uses the equivalent call-liveness and external-store-home rules.
- New `Format/ELF64/TLSRelax.mon`: original canonical object readback
  with the implicit resolver import admitted only for paired GD;
  reject any original provider named __tls_get_addr when GD is present.
  In a closed image replace each verified 16-byte GD pair with the
  existing 16-byte FS:0 local-exec sequence, remove the resolver PLT32
  record, and replace TLSGD with TPOFF32 at the second hole (+12).
  Function size, every unrelated instruction, branch displacement, and
  other relocation site remain unchanged.
- Independent reverse audit restores each original GD macro in the
  proposed relaxed stream and compares all bytes to the original while
  independently checking output relocation inventory/order, target
  symbol, kind and addend. Re-emitted canonical objects are admitted
  again with original providers only; the resolver import must disappear.
  The existing TLS template/linker verifies final signed offsets,
  masked text, segment permissions and immutable data. No resolver or
  DTV is fabricated in freestanding images.
- The native global object bundle API accepts GD-only external TLS
  declarations even without local globals. Closed link still requires
  a real local TLS provider and rejects absent, ordinary or otherwise
  wrong roles. Source programs can mix GD, IE and LE for a single
  TLS symbol. Portable manifests explicitly inventory `tls_gd` and
  keep the hidden resolver separate from ordinary source calls.

## Nytrix anchors and scope

The supplied Nytrix C backend's GOTPCREL and PLT/machine-object paths
were consulted again (`mach/arch/x86/machine64.c:3703,11255`,
`mach/arch/x86/object64.c:4596`, `mach/arch/x86/format.c:1518,2243`,
`mach/verify.c:49–54`). No TLSGD, TLSLD, DTPOFF, TLSDESC or
__tls_get_addr lowering was found in the supplied mach subtree.
The new model is an original typed Monad implementation independently
compared with the installed GNU assembler/compiler and loader, not a
claim that that Nytrix source contains these TLS models.

## Executed independent tests

- **48** actual closed ELF64 reference executions across **12**
  scalar/CFG × SSE2/AVX/AVX2 × allocation on/off configurations;
  **6,906** counted typed checks and **942** independently inspected
  GD-to-LE macro rewrites. Includes every admitted scalar/pointer/packed/
  wide representation, initialized and NOBITS storage, high alignment,
  ordinary aliases/callbacks, CFG edges and same-symbol GD/IE/LE.
- **24** GNU-hosted PIE/DSO executions of four pthread workers × 64
  iterations covering all represented types, TLS isolation, external
  TLS provider and initialized/zero template. DSO output has DTPMOD64,
  DTPOFF64 and resolver JUMP_SLOT; no TEXTREL or STATIC_TLS.
- **12** actual late-load campaigns. Four workers exist before two
  separately scoped 1 MiB TLS-bearing DSOs are loaded with dlopen;
  verify alignment, zero-fill, separate module identities, per-thread
  isolation and untouched main-thread values. One module wraps the
  resolver and explicitly zeroes caller-saved XMM registers, including
  the allocation bank, forcing vector live-across-call correctness.
- **2** executable-over-DSO TLS preemption executions, **7** independent
  assembler/ELF metadata checks, **2** CLI runs and two explicit
  vector-allocation barrier checks.
- **83** malformed object, paired relocation, TLS provider, manifest,
  source, rewritten byte and replay target canaries reject.
- **40/40 available historical reference suites passed** in replay.
  Cycle 32 and 33 reference scripts are absent and are reported as
  missing, not passing.
- 475 Monad modules indexed. 60/63 focused source dependency closures
  are path-ready; three remain blocked (25 importing modules, 38
  distinct missing internal paths). Native check/evaluator unavailable:
  63 native checks and 1,350 Boolean laws blocked, including 45 new
  laws. These independent reference results do not typecheck or
  execute the actual Monad implementations.

## Accounting and remaining gates

**763 added raw Monad lines, 21 deleted; cumulative gross raw Monad
additions 27,713** in the existing Cycles 37–63 ledger. New raw relaxation
module and native law module, with full integration into the existing
typed compiler and ELF paths. Delta contains only changed and new files,
rooted at Compiler/.

Closed images remain static Linux AMD64 ET_EXEC. GNU ld/cc generates
hosted PIE and shared libraries from reference ET_REL objects; the Monad
native implementation is not a dynamic ELF writer or loader. No
local-dynamic TLS, TLSDESC, libc-compatible freestanding TCB/DTV,
freestanding worker-thread creation, general pointer provenance,
extended platform ABI or native self-hosting is claimed. Next priorities:
local-dynamic/TLSDESC or dynamic ELF boundary, remaining math/intrinsics,
and cross-block allocation/liveness. Actual monadc/native validation
and a real Nytrix differential remain the critical gates.
