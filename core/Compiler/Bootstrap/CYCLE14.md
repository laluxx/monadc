# Cycle 14 — Module-aware bootstrap objects and independent link provenance

## Scope and baseline

The first supplied archive (`compiler.tar(1).gz`) is the CakeML **reference**
compiler, the second (`core.tar(20261109-130813).gz`) is Monad's baseline,
and `Monad-Cycle-13.tar(1).gz` is the latest incremental compiler delta.
All work in this release is under `core/`; the CakeML reference is read-only.

**Strict scope:** a *single exported typed RuntimeHIR function per module*,
with direct symbol calls, fixed-width integer/pointer arguments and the
existing x86-64 System V ELF64 ET_REL backend. This is a real compositional
object-emission path, but is **not** an executable, linked, self-hosted Monad
compiler and is not a proof of source-level semantic preservation.

The provided `core/` plus Cycle 13 has unresolved imports from older
compiler cycles (including `Compiler.IR.BVIRecursive`,
`Compiler.IR.LabRecursive`, `Compiler.Driver.LabStage`, and several earlier
`FirstOrder` and recursive lowering modules). This delta deliberately does
not synthesize missing prior cycle sources. Its **own import closure** only
uses modules actually present in the supplied baseline.

## Grounded research: what was ported conceptually, and what was not

1. **CakeML — translation dependency ordering and proof-carrying embedding.**
   In the supplied CakeML tree, the file
   `compiler/bootstrap/translation/dependency-order` explicitly lists
   `from_lab`, `from_stack`, `reg_alloc`, `from_word`, `from_data`, `from_bvi`,
   `from_bvl`, `from_clos`, `from_flat`, `from_cake`, and the frontend pieces.
   It explains why `translation_extends` currently requires prefixes in a
   mostly linear order. `compiler/bootstrap/translation/README.md` states
   that translation is proof-producing: each deep embedding has a theorem
   relating it to a shallow embedding. **Adapted:** deterministic dependency
   scheduling and separately checked source preservation. **Not ported:**
   the HOL4 translation theorem, functional correctness proof, or proof-
   grounded construction of a self-hosted native binary.

2. **CakeML — `lab_to_target` machine semantics.**
   The supplied `compiler/backend/lab_to_targetScript.sml` builds encodings
   with label offsets; `compiler/backend/proofs/lab_to_targetProofScript.sml`
   relates encoded abstract assembly to target-machine execution. **Adapted:**
   a source HCall to PLT32 relocation *multiset* replay, exact `-4` addend,
   symbol identity, and checked ELF byte provenance through the Cycle 2–5
   backend. **Not ported:** the machine-level refinement theorem, loader,
   FFI semantics, or general return/call/heap simulation.

3. **Lean 4 — staged bootstrapping.**
   [`lean4/doc/dev/bootstrap.md`](https://github.com/leanprover/lean4/blob/master/doc/dev/bootstrap.md)
   documents prebuilt stage-0 C, stage-1 compilation by the previous-stage
   compiler, repeated stages, and fixed-point checks. The Lean compiler
   uses a separate LCNF/IR pipeline (see
   [`src/Lean/Compiler/LCNF.lean`](https://github.com/leanprover/lean4/blob/master/src/Lean/Compiler/LCNF.lean)
   and [`src/LeanIR.lean`](https://github.com/leanprover/lean4/blob/master/src/LeanIR.lean)).
   **Adapted:** exact typed-source identity and byte-level stage-output
   comparison. **Not ported:** the actual compiler-compiles-compiler stage
   dependency: Monad's `.mon` frontend is not invoked by this bundle driver.

4. **Agda in Haskell — checked modules before backend emission.**
   [`Agda.Compiler.Backend`](https://agda.github.io/agda/src/Agda.Compiler.Backend.html)
   loads checked `Interface` values, drives `compileModule` and `compileDef'`,
   and distinguishes scope-check-only from full typechecking. Its source
   is also explicit about recompilation and interface caching. Agda's
   [`Agda.Syntax.Internal`](https://github.com/agda/agda/blob/master/src/full/Agda/Syntax/Internal.hs)
   is a separate, typed internal calculus. **Adapted:** insist that a linker
   protocol consumes typed interfaces, not unresolved text or a guessed ABI.
   **Not ported:** interface caching, Agda elaboration, mutual recursion,
   dependency telescopes, or the Haskell backend implementation itself.

5. **Monad's own Agda Core:** `core/Syntax/Agda/Core/Syntax/Signature.mon`
   models ordered, nominal and reducibility-aware kernel declarations;
   `core/Syntax/Agda/Core/Checkers/KernelAdmission.mon` makes signature
   admission transactional; `core/Syntax/Agda/TypedHIR.mon` stresses that
   well-scoped HIR is not a kernel typing derivation. Our `RuntimeHIR`
   exports are deliberately runtime *projections* and **cannot grant** any
   authority in those dependent source-language judgments.

6. **GHC — build graph separation and recursive module diagnosis.**
   [`GHC.Driver.Make`](https://hackage-content.haskell.org/package/ghc-lib-9.12.3.20251228/docs/GHC-Driver-Make.html)
   separates dependency discovery (downsweep) from scheduling and build
   (upsweep), and uses SCC classification to distinguish resolved and
   unresolved cycles. **Adapted:** a distinct resolution phase and a
   source-auditable build order, with a cycle-path diagnostic. **Deferred:**
   SCC compilation, interface boot files and incremental caching; no
   arbitrary recursive compiler source graph is accepted in Cycle 14.

## Vertical slice

```text
 ORIGINAL List BootstrapUnit / explicit HostInterface contracts
                 |
                 v
  Resolve: uniqueness + exact typed import/export ABI
                 |
                 v
  Schedule: stable dependency-first ordering / cycle refusal
                 |
                 v
  Audit: independently replay original source, full typed bodies,
         exact imports, all exports, and prerequisite order
                 |
                 v
  Driver.RuntimeHIR.compile-runtime-object (for each export)
       | erasure and effect-SSA independent checks
       | x86-64 call-aware lowering, ELF writing and readback
                 v
  ObjectLink: exact owner + call relocation multiset/ABI/addend
                 |
                 v
  List BootstrapObject (independently checked ET_REL objects)
                 |
                 v
  Stage: source-audited byte-for-byte reproducibility comparison
```

## Source modules

| New file | Substantive responsibility |
|---|---|
| `Compiler/Bootstrap/Interface.mon` | Single-function exports, exact RuntimeType ABI, nominal lookups, explicit host contracts |
| `Compiler/Bootstrap/Resolve.mon` | Closed-world validation, source-directed internal and external links, precise failure modes |
| `Compiler/Bootstrap/Schedule.mon` | Fuel-bounded stable topological compilation order, diagnostics, transition trace |
| `Compiler/Bootstrap/Audit.mon` | Independent replay of a proposed schedule with full typed-source identity, duplicates and prefix checks |
| `Compiler/Bootstrap/GraphCheck.mon` | DFS cycle path witness, edge-by-edge replay and bounded transitive reachability |
| `Compiler/Bootstrap/ObjectLink.mon` | Original HCall site multiset against accepted ELF PLT32 relocations |
| `Compiler/Bootstrap/Driver.mon` | Atomic checked multi-unit object pipeline over existing RuntimeHIR backend |
| `Compiler/Bootstrap/Stage.mon` | Re-audited exact stage artifact equality; explicitly non-self-hosting |
| `Compiler/Test/BootstrapCycle14.mon` | Positive and adversarial source canaries, including complete driver entry |
| `Compiler/Proof/CakeML/Obligations.mon` | Incremental Cycle 14 proof-family state and further self-hosting requirements |
| `tests/test_compiler_bootstrap_cycle14.py` | Independently executable reference-model and hostile-case regression checks |

## Explicit safety and correctness invariants

- An exported ELF symbol has exactly one original RuntimeHIR owner.
- A host symbol cannot silently shadow a local export.
- Every declared `ForeignWord` has an exact type and a unique symbol.
- A source-export ABI is checked in order, preserving `Pointer64` versus
  `Unsigned64`, even though both currently use one SysV machine register.
- A source object is rejected if any typed block, instruction, branch,
  literal, parameter, return representation, or foreign declaration changes
  between the original manifest and the proposed compilation order.
- Direct dependency edges must precede their callers; a blocked graph is
  rejected, and `GraphCheck` can produce a separately replayed cycle path.
- Every source `HCall` maps to exactly one PLT32 relocation; duplicates
  cannot cancel missing calls. The call readback is order-independent because
  the backend may reorder basic blocks.
- A host contract is an admitted trust dependency, never a certificate of
  a closed source program. A program with any host import is **not** closed.
- The driver cannot return a partly compiled bundle after a backend or
  object-level rejection; its public result is `Either`.
- The stage comparator has no authority to say that either side was actually
  compiled by the prior stage. Equality of bytes is necessary, not sufficient.

## Validation run in this environment

**Executed:**

```sh
cd core
python -m unittest discover -s tests -p 'test_compiler_bootstrap_cycle14.py' -v
python -m unittest discover -s tests -p 'test_compiler_lab_to_x64_cycle12.py' -q
python -m unittest discover -s tests -p 'test_compiler_machine_state_cycle13.py' -q
```

A broader `test_compiler_*.py` sweep was also attempted: **149 tests ran,
with 11 errors** due to missing source modules and missing
`test_compiler_recursion_cycle08.py` in the uploaded baseline (not due to
a Cycle 14 assertion failure). The regression status of that incomplete
whole tree is therefore **blocked**, not green.

The Python suite independently tests scheduling, ABI mismatches, exact
full-source audit, host/export collisions, missing modules, cycle witnesses,
relocation multiplicity, and reproducible random DAGs. It also checks that
all new `Compiler.*` imports name existing `.mon` files. It is a **reference
oracle** plus source-level import check, not execution of any new Monad module.

**Not executed:** `monadc` compilation of these new modules, a native source
parser or kernel proof replay, a linker creating a runnable multi-object image,
compiler self-application, a stage2/stage3 rebuild, and the HOL4 proofs. The
binary is not present in this environment. Do not interpret passed Python
unittests as native Monad certification.

## Next logical vertical slice

An SCC-aware `RuntimeHIR` internal-call linker, with a separately checked
module-export relocation table and operational semantics for direct recursive
calls, is the next architecture step. To make the term *self-hosted* true,
subsequent cycles must additionally compile actual `Compiler/*.mon` sources
through an independently checked `Syntax.Agda` kernel-to-runtime bridge, link
and execute the resulting compiler, and demonstrate stage2/stage3 agreement.
