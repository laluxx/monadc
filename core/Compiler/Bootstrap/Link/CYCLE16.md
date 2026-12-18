# Monad Compiler — Cycle 16

## Closed-world ELF64 executable linking with finite relocation/frame evidence

**Artifact:** Strict incremental `core/` TAR.GZ; no full-tree snapshot.

**Source baseline:** The supplied core archive, Cycle 13, Cycle 14 and Cycle 15.
This directory extends the **original-kernel replay** compilation introduced
by Cycle 15. The implementation has **nine newly written Monad `.mon` files**,
**1,070 substantive non-comment Monad source lines**, an independent Python
linker/reference suite, and this research/validation document.

## Status at this release

This is an actual implementation of a small ELF64 executable link path in
Monad *source code*, with an independent executable format/readback checker.
The sources have been statically inspected, their import closure resolves,
and their byte-format arithmetic has been exercised in a Python reference
model against real GNU-produced relocatable objects and real Linux x86-64
process execution. **This cycle has not been compiled or executed by
`monadc`, and no mathematical simulation theorem has been kernel checked.**

Do not conflate the external/host validation with an Agda judgment, source
semantics preservation, or a Monad-compiled self-hosting executable.

## 1. End-to-end vertical slice

New public source-facing entry:

```mon
compile-kernel-executable :
  Nat → (Σ : Signature k) → (Γ : Context n) →
  KernelSourceManifest n → LinkEntryContract →
  Either KernelExecutableError (SourceExecutable Σ Γ)
```

Pipeline:

1. Reconstruct and check source representations from the original Core-backed
   `SourceFunction`, primitive representation world, requests and raw `Σ; Γ`.
2. Use the original Agda kernel replay. Reject unknown globals, fabricated
   typing, failed representation checks and invalid runtime IR.
3. Compile each source unit through the existing RuntimeHIR/EffectSSA/x64
   backend into a verified ELF64 `ET_REL` object.
4. Recompile/recheck the entire source bundle independently of any claimed
   plan or certificate (`replay-kernel-bundle`).
5. Reject **all** external host interfaces and outstanding representation
   host assumptions. This first Linux executable is deliberately closed.
6. Re-check each original source and object pair, ELF export ownership,
   relocation count and symbol multiset (`check-bootstrap-object`).
7. Lay out full `.text` sections in deterministic source-scheduled order,
   with 16-byte-aligned object starts and an explicit entry trampoline.
8. Resolve every `R_X86_64_PLT32` reference using exact local symbol address.
   Require an `E8` CALL and a zero four-byte relocation hole, addend `-4`,
   no interval overlap and a representable signed 32-bit result.
9. Use the checked frame writer for every patch. Require unchanged bytes
   outside the four-byte interval; prevent accidental code expansion.
10. Serialize ELF64 `ET_EXEC`: `e_entry = 0x401000`, one RX `PT_LOAD` at
    `p_vaddr = 0x400000`, `p_offset = 0`, `p_align = 4096`, headers at
    0/64, no dynamic section, section table, or external shared libraries.
11. Independently read back the actual header, program header, padding,
    code payload, every absolute symbol address and all rel32 call targets.
    Mask *only* declared relocation fields and check byte-for-byte equality
    with original, unmodified machine code.
12. Recompute a finite call-frame relation. Only if everything passes does
    the driver return a source-indexed object exposing executable bytes.

### Entry trampoline (14 bytes)

```
E8 xx xx xx xx      call main
89 C7               mov edi, eax
B8 3C 00 00 00      mov eax, 60
0F 05               syscall
```

This is Linux x86-64 specific. The entry must take **zero arguments** and
return Signed64 or Unsigned64. The process exit status is the low 8 bits of
the returned value. This is not a standard hosted `main(argc, argv)` or
Monad runtime initialization. The initial stack alignment is a Linux x86-64
ABI premise, to be justified by a future installed-machine theorem.

### Relocation equation

Let `O_u` be the byte start of function `u` relative to `.text`, and
`r` its relocation offset. The call-immediate field starts at
`P = O_u + r`. If the callee function starts at `L = O_v`, the ELF
`R_X86_64_PLT32` instruction uses `L + A - P` with addend `A = -4`:

```
  displacement = O_v - (O_u + r + 4)
  next_PC      = 0x401000 + O_u + r + 4
  next_PC + displacement = 0x401000 + O_v
```

The image base cancels. A mathematically valid `Nat` address is not assumed
to fit in an x86 signed immediate; explicit `i32` bounds are checked.

### Finite frame invariant

For a source image `B`, a relocation site `p`, and updated image `B'`:

```
length(B') = length(B)
B'[0:p] = B[0:p]
B'[p+4:] = B[p+4:]
decode_s32(B'[p:p+4]) = O_v - (p+4)
```

The executable checker also restores exactly those holes and compares the
entire prelink image with the masked output. This catches unauthorized
changes to **other** function opcodes, operands, labels, or padding.

## 2. Actual CakeML research — supplied archive inspected

The supplied `compiler.tar(1).gz` contains the real CakeML compiler. The
following source files were inspected for this cycle:

- `compiler/backend/lab_to_targetScript.sml` implements target assembly
  encoding, label placement (`section_labels`, `compute_labels_alt`) and
  target PC resolution (`find_pos`).
- `compiler/backend/proofs/lab_to_targetProofScript.sml` opens
  `labSem`, `asmSem`, `targetSem`, `wordSem`, `ffi`, and `lab_to_target`.
  In particular, its `sec_loc_to_pc_def` and `loc_to_pc_thm` relate symbolic
  labels to concrete machine offsets. Monad's byte-offset/readback checker
  addresses a *finite analogue of that obligation*; it is not CakeML's
  machine-semantics theorem.
- `compiler/backend/proofs/stack_to_labProofScript.sml` gives the upstream
  pass-correctness pattern. A link theorem must compose with those layers,
  not be based on ELF structural well-formedness alone.
- `compiler/bootstrap/compilation/x64/proofs/README.md` identifies
  `x64BootstrapProofScript.sml` as a *real end-to-end theorem* for the
  bootstrapped compiler. Monad is **not** at that milestone.
- `compiler/bootstrap/translation/dependency-order` separates translation
  prerequisites from compilation stage claims. The linker consumes Cycle 15's
  source-derived order; it cannot manufacture an accepted module.

External source:
https://github.com/CakeML/cakeml/blob/master/compiler/README.md

### Proposed CakeML-style proof factoring for Monad

1. `source-to-RuntimeHIR`: original kernel judgments, primitive world and
   proof erasure relation; show preservation of trace, result and divergence.
2. `RuntimeHIR-to-EffectSSA`: state matching plus effect-trace simulation.
3. `EffectSSA-to-x64`: machine register/stack representation, control-flow
   simulation and caller/callee-save ABI proof.
4. `ELF ET_REL -> ET_EXEC`: symbol bijection, layout injectivity,
   disjoint relocation frame, exact PC-relative arithmetic, loader install.
5. `_start + Linux`: ABI initial state, `sys_exit` call and observability.
6. Compose with explicit compiler failure behavior, memory/resource bounds
   and all external primitive axioms to obtain an end-to-end theorem.

Cycles 14–16 mostly address the **finite checking portion of item 4**. None
of items 1–6 is a kernel-checked universal simulation theorem yet.

## 3. Lean 4 implementation research

https://github.com/leanprover/lean4/blob/master/doc/dev/bootstrap.md

Lean builds stage0 from checked-in generated C, uses the previous compiler
for each subsequent stage, and compares stage2/3 as a sanity check. Merely
being able to emit an executable ELF image is not enough: Monad still needs
to run a compiler executable which actually compiles its own `.mon` modules,
then rebuild that compiler at least twice.

https://github.com/leanprover/lean4/blob/master/src/LeanIR.lean

Lean 4 has a distinct IR/codegen executable and serialized module-signature
boundary. The build graph and exported IR declarations are not aliases of
source function names. Monad therefore keeps original Core identity and
symbol binding separate, and does not treat a linker spelling as proof of
Kernel declaration equality.

https://github.com/leanprover/lean4/blob/master/src/Lean/Compiler/LCNF.lean

Lean's LCNF organization includes `SplitSCC`, closure and join-point passes.
Monad's current module scheduler is acyclic; introducing SCCs is future work.
A closed-world linker does not alone permit mutual recursion at the source
admission layer.

## 4. Agda Haskell backend and owned Syntax.Agda Core

https://agda.github.io/agda/Agda-Compiler-Backend.html
https://agda.github.io/agda/Agda-Compiler-Backend-Base.html
https://agda.github.io/agda/src/Agda.Compiler.Backend.html

Agda's Haskell `CheckResult` exposes a type-checked `Interface` to backends;
`preCompile`, `preModule`, `compileDef`, `postModule`, `postCompile` implement
an explicit checked-module lifecycle. `toTreeless` provides a separate
compilation IR. Importing a symbol record from ELF is **not** a substitute
for Agda's checked module interface.

Project source examined:

- `Syntax/Agda/Core/Checkers/KernelProgramReplay.mon` certifies the raw
  original Signature before checking source kernel programs and typing goals.
- `Compiler/Frontend/Kernel/Representation/World.mon` states that a
  `WordBridge` is an assumed primitive interpretation, **not** a proof of
  machine value correspondence. A Pointer64 is not automatically a safe
  pointer or a GC-managed object.
- `Syntax/Agda/SourceElaboration.mon` has transactional elaboration syntax
  but imports `Syntax.Agda.ScopeGraph`, absent from the supplied core tree.
  This cycle deliberately does not stub it or accept a fake source origin.

**Design consequence:** no externally supplied `CheckedSignature`, no fake
scope graph, no erasure-as-evaluation theorem, and no byte code without the
existing original kernel replay. The linker is below the Agda checker.

## 5. GHC driver comparison

https://ghc.gitlab.haskell.org/ghc/doc/libraries/ghc-9.15-inplace/GHC-Driver-Make.html

GHC's graph discovery `downsweep` is distinct from the dependency-aware
compilation `upsweep`. Its `topSortModuleGraph` returns explicit strongly
connected components (and handles `hs-boot` nodes specially). Cycle 16
preserves the deterministic acyclic schedule from Cycle 14/15. It does **not**
claim SCC admission or recursive module semantics; this should be addressed
together with native source text elaboration and explicit recursive interfaces.

## 6. Verification results and non-results

**Host reference validation:** 22 new Python tests pass. The independent
Python linker parses two ELF64 ET_REL files from GNU `as`, checks PLT32/-4
relocations, builds a minimal ET_EXEC and runs it on Linux x86-64, receiving
exit status 73. A separately hand-authored machine fixture exits 42.
Adversarial cases cover malformed headers, RWX flags, changed call targets,
non-relocation opcode mutations, missing/duplicate names, wrong addends,
overlapping relocations, nonzero holes, wrong entry ABI and overflow.
There are also 80 randomized acyclic-call-graph trials.

**Prior regressions:** Cycle 12 (9), Cycle 13 (7), Cycle 14 (12), Cycle 15
(15) pass. Combined count **65/65 targeted tests**.

**Source closure:** nine new Monad modules, transitive closure through 251
project/prelude modules; no unresolved imports in that closure (Builtins are
resolved externally by Monad's language environment). Some unrelated older
historical compiler files are absent from the supplied baseline.

**Not performed:** native Monad parsing/type checking/compilation,
run of Monad-generated ELF, Agda kernel evaluation, universal correctness
proofs, benchmarking the production linker, or stage0/1/2/3 self-hosting.
Neither the Python checks nor GNU-as process execution provides those facts.

## 7. What must be done next — no infrastructure-only detour

Cycle 17 should **build and execute a genuine Monad toolchain canary**:

1. Repair/finish the actual textual `.mon` reader-to-Agda-Core elaboration
   path with correct nominal identity and no guessed `ScopeGraph`.
2. Establish at least one *positively* admitted original Agda Core primitive
   world and a tiny main calling an imported function; this is needed to
   test `compile-kernel-executable` beyond synthetic negative fixtures.
3. Serialize a `ByteVector` from the actual Monad runner into a file, run
   `readelf -h/-l`, and execute the resulting binary.
4. Verify its exact observable exit code against a separately interpreted
   source fragment. Then incrementally add runtime and compiler modules.
5. Start real stage0/stage1/stage2/stage3 compiler execution measurements,
   retaining source/target trace evidence for each compiler pass.

Do not claim bootstrap success until the compiler has actually compiled its
own source and rebuilt itself, not merely compiled a hand-constructed
RuntimeHIR or emitted a structurally valid ELF image.

## 8. Files in this incremental archive

- `Compiler/Bootstrap/Link/Model.mon`
- `Compiler/Bootstrap/Link/Layout.mon`
- `Compiler/Bootstrap/Link/Relocate.mon`
- `Compiler/Bootstrap/Link/Executable.mon`
- `Compiler/Bootstrap/Link/Readback.mon`
- `Compiler/Bootstrap/Link/Simulation.mon`
- `Compiler/Bootstrap/Link/CYCLE16.md`
- `Compiler/Bootstrap/Kernel/Executable.mon`
- `Compiler/Proof/ELFLink/Frame.mon`
- `Compiler/Test/LinkExecutableCycle16.mon`
- `tests/test_compiler_closed_link_cycle16.py`
