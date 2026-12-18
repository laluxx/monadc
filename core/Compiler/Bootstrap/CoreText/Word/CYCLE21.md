# Monad Compiler — Cycle 21

## Generative Unit source → source-provenant ELF executable

**Status:** implementation and source-contract tests completed. The native
Monad compiler `monadc` is not installed in this environment. Consequently,
none of these `.mon` files has been natively type-checked, executed in the
Monad kernel, or used to produce a real compiler-generated executable here.
A separate Python reference model validates the intended semantics and link
format; hand-authored and GNU-assembled Linux x86-64 fixtures test the ELF
writer's contract. No mechanized end-to-end correctness theorem is claimed.

The deliverable is a strict incremental `core/` delta, not a full source tree.

## 1. Why this cycle matters

Cycle 19 generates and admits original `Unit` expressions as intrinsically
scoped Agda Core, without a pre-existing frozen signature. Cycle 20 lowers
that source into typed RuntimeHIR and independently checks the exact source
expression/call sequence. It then emits verified relocatable objects.
Cycle 16 had already implemented a closed-world ELF64 x86-64 linker, but its
input type was `KernelCompiledObject Σ Γ`, carrying the *different* Cycle 15
source-to-runtime representation contract. An unchecked conversion from
Cycle 20 `UnitWordObjects` into that type would be a false proof.

This cycle adds the missing vertical slice **without that cast**:

```text
original textual source
  -> parser and scoped Unit declarations
  -> freshly generated Agda Core signature
  -> prefix certification; independent whole-signature recertification
  -> Core/source readback and nominal dependency-ID audit
  -> source-ordered typed RuntimeHIR
  -> independent source/HIR readback, ABI and call-occurrence checks
  -> conditional Unit-to-word abstract interpretation
  -> finite expression/declaration-prefix evidence trees
  -> source/target execution observation; source-derived trace automaton
  -> checked RuntimeHIR ELF64 ET_REL object bundle
  -> independently replayed schedule and object/source provenance
  -> Unit-specific object placement, reusing shared LinkLayout
  -> shared rel32 relocation and ELF64 executable serialization
  -> shared exact ELF header, call, frame and file-image readback
  -> original-source-specific installed call ledger and ABI audit
  -> reproducible recompile and re-link of public artifacts
  -> closed-world Linux x86-64 executable bytes
```

The ELF emitter itself is unchanged. The new input bridge is in
`Executable.Layout`: it takes the **actual compiled object** and builds
`PositionedObject`, after `check-bootstrap-object`, `verify-bootstrap-bundle`,
closed-world checks, and exact original source matching. No `KernelCompiledObject`
or fabricated Agda kernel typing witness is constructed.

## 2. Actual code changes

| New module | Responsibility |
|---|---|
| `Executable/Model.mon` | Named source/object/entry/image artifacts, call-site records and phase-specific failures |
| `Executable/Layout.mon` | Recheck each object and place full ELF text/relocations deterministically without changing provenance |
| `Executable/Provenance.mon` | Independently recover installed PLT32 targets, original Core global owner IDs, nominal ABI and exact per-function HCall multiplicities |
| `Executable/Driver.mon` | Public textual entry; kernel/IR/object/trace/link gates; reproducible independent recompile and file-byte comparison |
| `Proof/Expression.mon` | Inductive expression-shape evidence and independent source-derived checks for `tt`, parameters, earlier nullary globals and saturated calls |
| `Proof/Refinement.mon` | Declaration-prefix evidence checked against the separate zero-knowledge abstract interpreter; explicit outstanding preservation goals |
| `Proof/Trace.mon` | Independent source-derived call-stack trace validator with typed zero-valued call arguments, exact entry visits and return-frame discipline |
| `Compiler/Test/CoreTextWordCycle21.mon` | Native `.mon` canaries, positive and negative, **not run here** |
| `tests/test_compiler_unit_executable_cycle21.py` | Independent Python semantic and ELF oracle; randomized source graphs; mutational and machine-execution fixtures |

Product types are `record ... : Set where`, with `constructor` and named
`field` declarations and generated qualified projections. Genuine tagged
alternatives (`UnitExpressionEvidence` cases, errors, open proof goals) remain
`data ... :: Set`. This follows Agda's record/coprojection convention; there
are no manually duplicated positional record accessors.

## 3. CakeML sources studied (supplied compiler.tar archive)

The user-supplied CakeML tar contains these actual implementation artifacts:

- `compiler/bootstrap/translation/README.md`: proof-producing translation of
  shallow HOL functions to deep CakeML syntax, with a theorem accompanying
  each translation. This is *strictly stronger* than a finite Boolean audit.
- `compiler/bootstrap/translation/dependency-order`: compiler translation
  dependency scheduling. Monad's prefix restriction is a narrower, explicit
  version of the predecessor-only premise.
- `compiler/backend/wordLangScript.sml`: the word-level intermediate language
  with explicit machine-word operations; a model for separating the target
  representation from the richer functional source semantics.
- `compiler/backend/lab_to_targetScript.sml`: assembly-label resolution,
  position computation, and concrete target encodings. In CakeML these
  transformations are accompanied by correctness arguments; Monad's
  `Link.Relocate` and `Link.Readback` perform bounded executable checks.

See also *The Verified CakeML Compiler Backend*, JFP 2019:
https://cakeml.org/jfp19.pdf — the source/target **value relation** varies
by pass and is part of the pass correctness theorem. The related environment
and value premises in `Proof/Expression.mon` and `Proof/Refinement.mon` mirror
that decomposition. Monad has *not* imported CakeML's HOL4 proof artifacts.

### CakeML-derived proof obligations, expressed for Monad

1. `RelatedEnv Γ ρs ρt`: each Unit-valued parameter is related to word zero;
   no arbitrary machine integer is silently admitted as a Unit value.
2. `RelatedPrefix Δ Π`: all already certified source definitions and their
   target functions satisfy the pointwise Unit→word relation.
3. For each syntax case, source evaluation and target execution produce
   related results and ordered call observations.
4. Installed object call sites preserve original HCall target identity,
   nominal ABI and occurrence multiplicity.
5. Rel32 relocation changes only its four-byte field, and decoded calls
   reach the intended target function addresses in the final ELF image.
6. The Linux executable's machine execution refines the source observation,
   accounting for calling convention and process exit status.

This cycle implements *finite checks* for premises 1–5 in the supported
fragment, but **not inductive proofs** of all 1–5, and not item 6.

## 4. Lean 4 research and actual compiler interface lessons

Lean 4's official bootstrap documentation
https://github.com/leanprover/lean4/blob/master/doc/dev/bootstrap.md
explains how stage 0's pre-generated C sources bootstrap stage 1, stage 2
recompiles Lean's implementation using stage 1, and stage 3 checks stage
fixed-point behaviour. Merely emitting an ELF executable from a trivial
Unit program does not amount to reaching stage 1 of a Monad compiler.

Lean 4's `src/Lean/Compiler/LCNF.lean` and module structure separate checked
compiler IR, alpha-equivalence, monomorphization, and code emission. See:
https://github.com/leanprover/lean4/blob/master/src/Lean/Compiler/LCNF.lean
Cycle 21 accordingly separates source/representation checks, executable
linking, and independent readback. The emitted artifact has no capability
to elaborate or compile other programs yet.

## 5. Agda and GHC research

Agda's actual Haskell backend interface:
https://agda.github.io/agda/src/Agda.Compiler.Backend.html
and backend base:
https://agda.github.io/agda/src/Agda.Compiler.Backend.Base.html
show checked interface-driven compilation of modules and definitions via
`compileModule`/`compileDef`, with backend processing occurring in the type
checking monad. Monad's generated Core must retain its own kernel authority
through downstream lowering. A runtime ABI record is not such authority.

Agda record syntax and copatterns:
https://agda.readthedocs.io/en/latest/language/record-types.html

GHC's `GHC.Driver.Make` source/API:
https://ghc.gitlab.haskell.org/ghc/doc/libraries/ghc-9.15-inplace/GHC-Driver-Make.html
contains an SCC-aware module graph. This cycle deliberately restricts source
globals to predecessor-only calls, and therefore does not need to claim
support for general mutually recursive module graphs.

## 6. Finite evidence, not a proof-bearing kernel theorem

`UnitExpressionEvidence` is an inductive *tree* with cases for:

- canonical `tt`, which is represented by literal word zero;
- a Unit parameter, conditional on the input environment relation;
- an earlier nullary global;
- a saturated call to a predecessor, with argument evaluation left-to-right.

`UnitDefinitionEvidence` and `UnitPrefixCertificate` are named-field records
carrying this tree and its source/target assumptions. The verifier rereads
the original declaration, reconstructs the call-order ledger, and compares
the independently computed zero-state transfer summary. It is **not** a
proof object of type `Syntax.Agda.Core.HasType` nor a theorem such as
`evalCore e tt -> evalX64 code zero`. All instances are publicly
constructible data and must be rechecked before use.

`Proof/Trace` adds a source-derived automaton for the Cycle 17 `ClosedEvent`
trace. On each call it consumes precisely one original `HCall`, checks the
caller/callee, expected depth, related argument words and provider arity,
then pushes a frame. A callee can return only after its own calls finish,
with a zero-valued `Signed64`; `FinishedFunction` is accepted only at the
root after full call consumption. This remains a finite outcome check.

## 7. ELF and ABI contract

The shared native linker retains these Cycle 16 limitations:

- Linux x86-64 static `ET_EXEC`, one RX `PT_LOAD`, 4 KiB header page;
- functions aligned to 16 bytes, startup `_start` calls zero-argument
  `main` and executes `exit(low8(result))`;
- only `R_X86_64_PLT32` call relocations, addend `-4` and zero-filled holes;
- all external references must resolve to original admitted in-image
  functions with matching ABI; no dynamic loader, libc, heap or runtime I/O;
- target displacement fits signed32; no overlapping writes; all bytes
  outside permitted relocation fields are identical to original code.

`Executable.Provenance` additionally verifies that the final machine
relocation sites correspond exactly to original source HCall occurrences
per function, including duplicates. Every provider's identity, declared
arity and `Signed64` result match its original source environment.

## 8. Validation performed in this environment

Commands from the complete baseline directory:

```sh
cd core/tests
python -m unittest -q \
  test_compiler_lab_to_x64_cycle12 \
  test_compiler_machine_state_cycle13 \
  test_compiler_bootstrap_cycle14 \
  test_compiler_kernel_bootstrap_cycle15 \
  test_compiler_closed_link_cycle16 \
  test_compiler_closed_execution_cycle17 \
  test_compiler_bootstrap_text_cycle18 \
  test_compiler_core_text_cycle19 \
  test_compiler_core_word_cycle20 \
  test_compiler_unit_executable_cycle21
```

The new reference tests include 120 random acyclic, nullary Unit worlds;
source-function/order/binder mutations; foreign ABI changes; unexpected
object injection; missing, extra and retargeted call relocations; modified
final machine displacements; forged call-stack events, return frames and
nonzero Unit arguments. GNU assembler-generated relocatable inputs are
parsed and linked independently from the Monad ELF writer. On Linux
x86-64 the reference program was executed and returned exit status 0.

**Separate validation classes:**

| Validation | Status | What it establishes |
|---|---|---|
| Python source/ELF reference suite | Passed | Internal oracle contract and adversarial failure cases |
| Existing targeted cycle regressions | Passed | No regression in the selected earlier reference suites |
| New Monad import closure | Resolved | Imports are present; not a type checker |
| Native `.mon` syntax and type-checking (`monadc`) | Not run | No compiler installed |
| Native generated ELF execution from Monad | Not run | GNU/handmade fixtures only |
| Mechanized Unit relation theorem | Not completed | Finite evidence only |
| Stage 1 self-hosted Monad compiler | Not reached | Unit fragment cannot implement a compiler |

Historical full-suite discovery in the provided tree may still be blocked
by absent older-cycle module sources. Do not conflate targeted green tests
with a complete clean build.

## 9. Remaining work before true self-hosting

1. Run the native Cycle 21 canaries with a real `monadc`, then repair
   source-level type, termination or elaboration issues rather than treating
   static import closure as execution evidence.
2. Express Unit logical relation soundness as actual Agda/Monad kernel
   terms or an equivalent small-step/big-step proof, including source
   substitution and previous-definition delta rules.
3. Extend the trusted representation to operational primitives, especially
   justified `Signed64` arithmetic and control flow. Do not insert unchecked
   axioms into `Syntax.Agda.Core` just to admit integers.
4. Implement recursive modules/SCC compilation and the runtime facilities
   needed by a real compiler: data allocation, strings, lists, parser state,
   error handling and file I/O.
5. Compile a nontrivial compiler module **with Monad itself**, then execute
   successive compiler stages and compare reproducible stage output.

The next useful compiler milestone is a kernel-justified scalar/primitive
fragment and a real native runner that can execute the generated outputs;
repeatable source proofs and compiler-stage artifacts must accompany it.
