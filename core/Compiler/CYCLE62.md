# Cycle 62 — typed GOT and initial-exec TLS

Base: Cycle 61 (80.5/100). Estimated scoped x86-64 backend work-package
completion: **81/100** (subjective, not a percent of formally proved
correctness). Apply this delta over the Cycle 61 tree, not over Cycle 48
or an earlier unpatched distribution.

## Raw Monad implementation

- Seven explicit source operations: GOT function address, GOT data
  address/load/store, and initial-exec TLS address/load/store. Both
  scalar and typed CFG routes reuse the existing function, ordinary data,
  TLS, writable and representation contracts. Every value representation
  already admitted by the pointer-memory selector is supported, including
  split SSE2 and observed AVX/AVX2 wide representations.
- Exact AMD64 relocation-bearing address macros:
  - GOTPCREL (ELF relocation 9), `48 8b 05 disp32`, field at +3,
    addend -4. Loads the pointer stored at the GOT slot.
  - GOTTPOFF (ELF relocation 22), `64 48 8b 04 25 00 00 00 00
    48 03 05 disp32`, field at +12, addend -4. Loads the thread pointer
    from FS:0 and adds a signed 64-bit thread-offset from the GOT.
  - Existing PC32 LEA and TPOFF32 local-exec LEA retain their distinct
    instruction forms and addend rules. A direct reference and its GOT
    counterpart may coexist for one ordinary symbol; local-exec and
    initial-exec may coexist for a TLS symbol.
- The canonical ELF writer/reader validate opcode prefixes, zero
  relocation holes, exact addends, code/ordinary versus STT_TLS symbol
  roles and the existing relocation inventory from the canonical object
  model. The checked call-layout lane validates whole instruction spans.
  The source-to-machine effect audit distinguishes the four ordinary
  GOT and three initial-exec TLS forms from direct accesses. Machine home
  ownership, CFG operand scope and vector allocation are extended.
- `Format/ELF64/GOT.mon`: deterministic first-occurrence deduplication
  by symbol and model, one aligned, read-only 8-byte cell per request.
  Ordinary cells are canonical absolute64 pointer objects, while TLS
  cells encode the signed Variant II displacement from the validated
  TLS template. The closed provider budget includes synthesized cells.
  Generated cell names cannot collide with original providers; original
  data references are checked against the original provider set before
  cell creation. Original code imports undergo the existing strict
  provider check. Internal cell names are thus not source-level providers.
- The global/TLS linker resolves GOTPCREL and GOTTPOFF to their slots,
  never to the original direct symbol. Patch readback follows the signed
  PC-relative field to the slot, then checks ordinary ABS64 and exact
  readonly-lane content (including signed TLS offsets from the prepared
  template). Both models share the existing segment permissions. The
  old code-only static format linker explicitly rejects GOT relocation
  inputs; high-level source bundle linking handles function-only GOT
  without user data definitions. The normal no-global/no-GOT rejection
  is retained for the native global object bundle API.
- Portable object contracts add optional `got` and `tls_ie` inventories,
  separate from `addresses`, `calls` and local-exec `tls`. Unknown, missing,
  duplicated or mixed-role inventories reject. Both source and raw-object
  CLIs dispatch function-only GOT to the mixed link path.
- The Python vector-allocation oracle now explicitly marks TLS/GOT vector
  stores as requiring external-memory input homes, matching native audit
  intent rather than relying on implicit spill assumptions.

## Nytrix anchors and scope

Nytrix's supplied backend has GOTPCREL emission in
`mach/arch/x86/machine64.c:3703,11255`, object relocation selection in
`mach/arch/x86/object64.c:4596` and `mach/arch/x86/object.c:3484`,
and ELF number/name mapping in `mach/arch/x86/format.c:1518,2243`.
`mach/object.h:63` defines its GOTPCREL kind. Monad ports the mechanism
into its typed model rather than translating C verbatim. Initial-exec
GOTTPOFF was not found in the supplied Nytrix mach tree; the new TLS model
and closed slot allocator are original Monad-shaped implementations,
checked against GNU tooling. The supplied monadc Compiler source is the
base; no installed executable or complete native core was available.

## Executed independent tests

- **72** closed ELF64 images across **12** scalar/CFG × SSE2/AVX/AVX2
  × allocation on/off configurations; **13,776** counted typed checks.
  All supported representations flow through ordinary GOT and initial-exec
  TLS loads/stores; addresses, initialized and NOBITS storage, same-symbol
  direct/GOT and local-exec/initial-exec, CFG edges, and function-only
  GOT indirect calls are exercised.
- **456** independently inspected GOT slots: deduplication, 8-byte extent
  and alignment, readonly placement, exact ordinary absolute target, signed
  TLS offset back to the real runtime TLS location, and PC-relative reach.
- **26** hosted GNU PIE/DSO runs: 24 TLS campaigns (four pthread workers,
  64 iterations, every represented type, external TLS provider, initialized
  and zero TLS, caller buffer guards, and per-thread isolation), and two
  explicit executable-over-DSO data/function/TLS preemption runs.
  GNU readelf confirms TPOFF64/GLOB_DAT in the applicable dynamic outputs
  and absence of TEXTREL for the hosted TLS DSO. Seven assembler/ELF
  metadata checks independently compare canonical macro bytes, relocation
  codes, addends and symbol types.
- Two actual CLI runs and four OS-level slot permission probes passed.
  Writing or executing either synthesized slot model faults.
- **66** deliberate malformed relocation, provider, manifest, scope,
  readonly, representation, reserved name, provider-budget and linked
  byte mutations reject.
- **39/39 available reference suites passed** in historical replay;
  cycles 32 and 33 lack their historical scripts and are reported absent,
  not passing. The final expanded Cycle 62 suite was rerun separately.
- 473 Monad modules indexed. 59/62 focused source dependency closures
  are path-ready; three remain blocked (25 importing modules, 38 distinct
  missing internal paths). Native check/evaluation unavailable: 62 native
  checks and 1,305 Boolean laws blocked, including 39 new GOT laws.
  Python/GNU execution does not evaluate these Monad definitions.

## Accounting and next gate

**771 added raw Monad lines, 18 deleted; cumulative gross raw Monad
additions 26,950** in the existing Cycles 37–62 ledger. One new raw
implementation module and one native law module are included, with
integration throughout the existing compiler pipeline. Only changed
and new files are included, rooted at Compiler/.

Closed images remain static ET_EXEC (not relocatable ET_DYN); their GOT
contains final fixed addresses or initial-thread offsets. Hosted DSO and
PIE generation is performed by GNU ld/cc from canonical Monad-shaped
ET_REL reference objects, not a native Monad dynamic ELF writer. Initial
exec assumes static TLS allocation by the host loader in hosted use;
no general-dynamic/local-dynamic, TLSDESC, late-load static TLS guarantee,
lazy PLT, loader, DTV or freestanding multi-thread runtime is claimed.
No pointer provenance or native self-hosting guarantee is introduced.

Next: broaden checked dynamic TLS/ELF boundary models and close remaining
math, typed global liveness/allocation, ABI and route-consolidation gaps.
The native executable and missing core paths remain the critical gate
before claiming complete parity or self-hosting.
