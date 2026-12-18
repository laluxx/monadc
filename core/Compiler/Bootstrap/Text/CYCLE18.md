# Monad Compiler — Cycle 18

## First executable textual frontend boundary: frozen Core-backed word sources

**Archive contract:** strict incremental TAR.GZ rooted at `core/`. Only files
introduced or modified by Cycle 18 are included; the supplied full `core/`
archive and Cycles 13–17 are the reference baseline.

**Status:** Native Monad source implemented, independent Python reference tests
and source import analysis passed. There is no `monadc` binary available here.
**No Monad module was natively typechecked, no Monad kernel proof checked, and
no stage-one self-hosted Monad compiler was produced.**

### The exact achievement

Cycle 17 connected original Core-backed source to ELF64 compilation, linking,
and a closed-world source-side execution machine, but it did **not** accept
textual `.mon` declarations. The Cycle 18 modules are a conservative first
concrete-text boundary for the subset:

```mon
module Bootstrap where

leaf : Signed64 -> Signed64
leaf x = add(x, 1)

main : Signed64
main = leaf(41)
```

This is a *working implementation in Monad source* of a lexer, recursive-descent
parser, total closed-world resolver, monomorphic word lowerer, and independent
alpha-equivalence auditor. At the public driver entry point it requires an
**existing, original, Core-annotated `KernelSourceManifest`**, so textual
source can never manufacture a kernel declaration or kernel anchor. The
same original manifest is passed through `compile-kernel-executable` (Cycles
15–16), including representation checks, original Agda Core replay and checked
ELF64 emission.

The result is a text-front-end **for already furnished Core-backed definitions**.
It is **not yet a fully generative textual `.mon` -> Agda Core elaborator**:
there is no sound algorithm here to synthesize arbitrary `Term n`,
`KernelAnchor n`, new declarations or dependent-family proof objects from
free-standing syntax. A previously unregistered text function fails closed.
This limitation is an essential part of the trust design, not an implementation
claim to hide.

### Sources actually consulted

#### Supplied CakeML compiler source (not merely a generic compiler paper)

- `compiler/parsing/README.md`: parser soundness, completeness, totality and
  determinism are separate statements. It identifies
  `cmlPEGScript.sml`, `cmlParseScript.sml`, `lexer_implScript.sml` and the
  parser proofs. Our finite recursive-descent fragment is deterministic and
  consumes all tokens, but **none of CakeML's HOL4 proofs were imported**.
- `compiler/parsing/proofs/pegSoundScript.sml` and
  `compiler/parsing/proofs/pegCompleteScript.sml`: motivate explicit lexer
  and parser contract obligations, not a single unexamined `parse` call.
- `compiler/bootstrap/README.md` and
  `compiler/bootstrap/compilation/x64/*`: show the actual bootstrapping and
  compiled-artifact hierarchy against which a future stage claim must be
  checked. A source reader does not itself constitute bootstrapping.
- https://github.com/CakeML/cakeml/blob/master/compiler/README.md
- https://cakeml.org/

#### Lean 4 implementation and reference

- https://lean-lang.org/doc/reference/latest/Elaboration-and-Compilation/
- https://github.com/leanprover/lean4/blob/master/src/Lean/Elab/Command.lean

Lean parses commands into `Syntax` with positions, elaborates through a mutable
command/environment state, and submits terms to an independent kernel. Its
compiler IR and kernel term are deliberately not equivalent representations.
The relevant lesson is to carry source provenance through phases while
**refusing to infer kernel authority from parser success**. Cycle 18 makes its
narrow parser and alpha-checker pure, leaving original Core submission to the
pre-existing kernel driver. Unlike Lean 4, there is no incremental syntax
extension, macro mechanism, tactic elaboration or generative term elaborator.

#### Agda's actual Haskell implementation, and Monad's Agda Core

- https://agda.github.io/agda/index.html
- `Agda.Syntax.Parser.Lexer`, `Agda.Syntax.Parser.Parser`,
  `Agda.Syntax.Translation.ConcreteToAbstract`, `Agda.Syntax.Scope.*`,
  `Agda.TypeChecking.*`, `Agda.Compiler.Backend`.
- In supplied Monad core: `Syntax/Agda/Core/Syntax/Term.mon`,
  `Syntax/Agda/Core/Syntax/Signature.mon`,
  `Syntax/Agda/Core/Checkers/KernelProgramReplay.mon`,
  `Syntax/Agda/SourceElaboration.mon` and `Syntax/Agda/TypedHIR.mon`.

Agda's concrete syntax and scoped abstract representation are distinct from its
checked internal Core. The supplied Monad `Syntax.Agda.SourceElaboration`
mentions `Syntax.Agda.ScopeGraph`, missing from the supplied snapshot, and
exposes explicitly `opaque primitive` elaboration gates. Cycle 18 neither
invokes these as if they were implemented nor creates a counterfeit ScopeGraph.
A future full Monad elaborator must reconstruct scoped dependent terms and
let the canonical Agda Core checkers certify their judgments.

#### GHC implementation / phase separation

- https://gitlab.haskell.org/ghc/ghc/-/tree/master/compiler/GHC/Parser
- https://gitlab.haskell.org/ghc/ghc/-/tree/master/compiler/GHC/Rename
- https://gitlab.haskell.org/ghc/ghc/-/tree/master/compiler/GHC/Tc
- https://gitlab.haskell.org/ghc/ghc/-/tree/master/compiler/GHC/Driver

GHC's parser, renamer, typechecker and driver are separately implemented, and
its actual SCC-aware module pipeline is more advanced than this subset. The
relevant borrowing is the explicit resolution and phase ownership, not an
invented claim of compatibility with GHC's Core or API.

### Concrete implementation

1. `Syntax.mon`: exact parser AST, scalar source spans, typed diagnostic
   variants, and structural list reversal. A parsed term is never a kernel
   derivation.
2. `Lex.mon`: Unicode scalar traversal with ASCII-only identifiers, exact
   decimal tokens, line comments, nested block comments, source offsets and
   explicit invalid-token errors. UTF-8 byte offsets are not confused with
   Unicode scalar positions. Unsupported Unicode names are **rejected**, not
   silently normalized.
3. `Parse.mon`: strict Monad-style module/signature/definition syntax;
   first-order prefix function application; parenthesized primitive operands;
   explicit expression-depth fuel, no error recovery that drops tokens.
4. `Resolve.mon`: unique module declarations, unique parameters, no reserved
   keyword or primitive shadowing; strict `Signed64`-only ABI; exact type-
   chain arity. All applied functions must be declared in the same module.
5. `Lower.mon`: left-to-right order, disjoint local/parameter namespaces,
   exact `Signed64` literal bounds, one entry block per function, explicit
   call foreign signatures, no implicit host calls.
6. `Equivalence.mon`: independent two-sided ABI/foreign agreement,
   permutation-insensitive foreign symbol inventory, alpha-bijection of
   params and local binders, exact literal/operation/call comparison, no
   forward uses. Source CFGs outside the one-block fragment are rejected.
7. `Driver.mon`: public `read-bootstrap-text`, `compile-bootstrap-text`;
   checks exact two-sided function inventory against the **original** manifest,
   independently re-erases each original, verifies the alpha relation, and
   calls the original `compile-kernel-executable` without compiling candidate
   text-produced HIR as trusted source.
8. `Compiler/Test/TextBootstrapCycle18.mon`: Monad canaries for accepted
   alpha shape, altered operations, swapped operands, unsupported source,
   missing imports, bad arity, and mandatory rejection of unadmitted synthetic
   Agda Globals under `SigNil`.
9. `tests/test_compiler_bootstrap_text_cycle18.py`: independent executable
   Python reference lexer, parser, lowerer and alpha-replay model. It tests
   symbolic renaming, call contracts, source mutation and 250 randomly
   generated alpha renamings; this is **not** Monad execution.

### Fundamental invariants and proof obligations

Let `T` be a parsed textual module, `lower(T)` its RuntimeHIR candidates,
`S` the original frozen Core-annotated manifest, and `erase(S)` the original
representation-checked word program. The driver checks:

```
Names(lower(T)) = Names(S)
forall f in Names(S), alpha(lower(T)[f], erase(S)[f])
NoHostInterfaces(S)
```

Here `alpha` is a finite, fully syntax-directed relation. It maps each source
parameter to the corresponding original parameter and extends the local
bijection after checking each instruction's **already bound** operands. Its
induction premise for an instruction `i` is:

```
R_env(args_text(i), args_original(i))
kind_text(i) = kind_original(i)
operation/callee_text(i) = operation/callee_original(i)
ABI(binder_text(i)) = ABI(binder_original(i))
```

The textual grammar's result is never used as the Core input to the backend.
Only `S` crosses the original kernel and linker driver. In informal Hoare style:

```
compile-bootstrap-text(T,S) = Right exe
  => alpha(lower(T), erase(S))
     and compile-kernel-executable(S) = Right exe
```

This follows from code-path inspection, **not** from a native formal proof.

Proof work still outstanding:

- `LexicalScalarSpanPreservation`: token positions cover their exact source
  substrings; line/column use a pinned newline convention.
- `ParserConsumesWholeTokenStream`, parser soundness for the restricted
  grammar, parser totality under fuel; a complete-source roundtrip.
- `TextLoweringPreservesStrictEvaluationOrder`: expression operational
  semantics versus the actual RuntimeHIR small-step evaluator.
- `AlphaRenamingPreservesRuntimeHIRStep`: preservation and reflection of
  bounded transitions, including exact HCall event traces.
- Original Agda kernel term typing, erasure relevance, primitive semantics
  (`Signed64` meaning versus checked Core terms), source-to-machine forward
  simulation, stack/heap/runtime ABI and executable loader correctness.

A bijection of printed names and machine ABIs **cannot** establish a Core
typing judgment. An alpha checker being executable does not imply these
metatheorems are proved.

### Strict limitation catalogue

- No arbitrary source-to-Core elaboration, dependent binder inference, module
  imports, pattern matching, recursion, higher-order closures, GADTs,
  universes, tactics, generated proofs or polymorphic APIs.
- No guarantee that text's `module` header equals a semantic origin in the
  frozen manifest: this older manifest stores global function symbols, not
  source module owners. The header is a parsed presentation only.
- Single basic block, no control-flow join, no block phi, no traps;
  `Signed64` exclusively. No optimization and no implicit truncation.
- No trusted `ScopeGraph` stub, no new Monad runtime, no claimed stage1/2/3.
- EOF missing-token diagnostics lack a precise terminal-source span in this
  restricted implementation; location support is strong for *present* tokens.
- The parser/lexer implement their own small pure grammar rather than the
  complete `Syntax.Reader` / `Text.Parser` language grammar. Replacing that
  boundary with an actual unified grammar and Agda scope resolver is the next
  substantive architecture milestone.

### Validation reproduced

```
cd core/tests
python -m unittest -q \
  test_compiler_lab_to_x64_cycle12 \
  test_compiler_machine_state_cycle13 \
  test_compiler_bootstrap_cycle14 \
  test_compiler_kernel_bootstrap_cycle15 \
  test_compiler_closed_link_cycle16 \
  test_compiler_closed_execution_cycle17 \
  test_compiler_bootstrap_text_cycle18
```

Result in this environment: **103 Python tests, all passing**.

A static import-closure walker over the seven new production modules and
`Compiler.Test.TextBootstrapCycle18` resolved **275 existing project or prelude
modules**, with zero missing imports (including each `Builtin.*` and prelude
path). This verifies path resolution, **not** syntax, type inference or
machine compilation.

`monadc`: not installed. No native Monad typing, kernel evaluation,
performance, or executable compilation is claimed.

### Cycle 19: strongest next vertical slice

Replace the frozen-only correspondence gate with a **generative, scoped
source-to-Agda Core declaration constructor** using the actual
`Syntax/Agda/Core` kernel's signature admission functions. Recover and
integrate the absent `Syntax.Agda.ScopeGraph` implementation and ensure
`Syntax.Agda.SourceElaboration` no longer depends on opaque unimplemented
primitives. Start from well-scoped first-order nonrecursive function
signatures with an actual admitted `Signed64` interpretation and upgrade
positive kernel tests. Only after that prove alpha/lowering simulation and
run a native compiled `monadc` to establish the first reproducible stage1
compiler module. Avoid replacing a missing proof with structural ABI matching.
