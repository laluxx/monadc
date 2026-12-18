# Cycle 25 — Audited control-flow normalization

## Abstract

Cycle 25 adds an independently audited local graph-rewriting stage after
conditional constant propagation, scoped value numbering and demand
projection. It removes empty unconditional forwarding blocks and fuses
linear edges without introducing new local identities, copying bodies,
or changing the function interface. The executable producer and checker
operate over the existing RuntimeHIR language, not a new IR. Each accepted
edit is a typed, decreasing transformation. This makes it possible to
compose edits without an arbitrary heuristic iteration limit.

## Research lineage

* CompCert, `Tunneling` and `Tunnelingproof`: branch threading with a
  simulation argument that accounts for silent source transitions. Monad
  adds positional argument composition because its source dialect has
  explicit block binders. This cycle does not reproduce CompCert's
  union-find implementation or claim its machine-checked theorem.
  https://compcert.org/doc/html/compcert.backend.Tunneling.html
  https://compcert.org/doc/html/compcert.backend.Tunnelingproof.html
  https://github.com/AbsInt/CompCert/blob/master/backend/Tunnelingproof.v
* LLVM, `SimplifyCFG`: empty unconditional blocks, single predecessor
  fusion, and conservative phi handling. The optimization implemented here
  is a subset of that much broader pass; no speculation, select synthesis,
  switch transformations, or target profitability heuristic is included.
  https://llvm.org/docs/doxygen/SimplifyCFGPass_8cpp_source.html
  https://llvm.org/doxygen/SimplifyCFG_8cpp_source.html
* MLIR, language reference and rationale: block arguments express the
  parallel assignment semantics of SSA. Monad preserves its stronger
  lexical restriction: ordinary locals are visible only within their
  block unless explicitly passed as arguments.
  https://mlir.llvm.org/docs/LangRef/
  https://mlir.llvm.org/docs/Rationale/Rationale/

## 1. Semantic contract

An edge `q(a)` transfers from the current environment to a new environment
whose formal `x_i` denotes the value of `a_i` in the *old* environment.
Function parameters are immutable and literals have no evaluation effects.
All formal and instruction-local identities are globally unique under
RuntimeHIR admission. The erasure validator additionally requires unique
predecessor labels per destination, syntactic reachability of every block,
and agreement between original edge arguments and SSA phi operands.

For simultaneous substitution S = [a_i/x_i], the basic lemma is

    eval(rho, b) = eval(sigma, S(b))

where rho is the destination environment induced by evaluating the a_i in
sigma. A substitution replaces a local once, not recursively. The
producer materializes a finite map; the independent checker reads the
original argument positions to validate the actual candidate operand.

### Tunneling

For an empty block q with formals x and terminator `jump r(b)`, replace
all incoming edges `q(a)` with `r(S(b))`. Remove q, retain every other
block's identity, formals and body. Reject q = entry and q = r. If a
branch acquires two equal destination labels, collapse it only when the
complete targets agree. Otherwise decline the proposal. This avoids
collapsing two distinct phi inputs into a single predecessor identity.

### Fusion

If p has terminator `jump q(a)`, q differs from p and the entry, and the
edge from p is q's only incoming edge, replace the body of p by its own
body followed by the substituted body of q. Replace the terminator by the
substituted terminator of q. Remove q. The original body of p is checked
as an exact prefix; q's instruction identities, operators and call
symbols remain unchanged. Substitution replaces formal operands and
preserves q's instruction locals. Global uniqueness ensures the latter
are fresh in the extended lexical scope. No fresh ID supply is required.

## 2. Simulation obligations

Consider admitted source programs on well-represented inputs and a fixed
sequence of external replies. Observable behaviors are return values,
explicit trap reasons, ordered external interactions, and divergence;
internal block labels, instruction positions in diagnostics, and the
number of bounded-interpreter steps are not observations of this contract.

* Tunneling matches a two-transfer path with one transfer. The equality
  of the resulting environment follows from the substitution lemma.
  Branch collapse is justified by checking both original arm targets.
* Fusion matches the original predecessor execution, transfer, and
  successor execution with one block execution. Induction over the
  unchanged successor instruction sequence extends the substitution
  lemma to each new local and preserves its observations.
* For one edit, the eliminated block has no self-edge. In tunneling, a
  removed block's transfer always reaches a retained block. In fusion,
  the unique incoming edge and the prohibition of a self-edge imply
  that each visit to the removed block is paired with a retained block
  execution. Silent stuttering cannot persist forever. In particular,
  cyclic empty jump chains retain a cycle; finite execution is not
  manufactured by deleting a divergent path.
* Composition of a finite sequence of these local simulations gives the
  corresponding source-to-final observation relation. The independent
  admission checker is rerun before and after every edit.

These are the intended mathematical obligations and an informal proof
argument, not a kernel-checked simulation theorem. The native code is not
executable in the provided environment. No claim of native semantic
preservation follows from passing the Python model.

## 3. Structural termination and cost

Let B(F) be the number of blocks. An accepted edit F -> G satisfies
B(F) = B(G) + 1, and the entry is retained. At most B(F)-1 edits can
therefore succeed. The manager allows an extra observation of the absence
of a proposal. Selection is deterministic: first a removable tunnel in
block-list order, then a fusible edge in block-list order. The result is
normal with respect to these rules and this selection policy; confluence,
minimum code size, and optimal register pressure are not claimed.

The initial implementation uses lists, scanning all blocks to count
incoming edges or redirect a tunnel. Repeated full typed/SSA admission
also carries a nontrivial cost. In a naive worst case, scanning candidate
redexes and rebuilding graphs over O(B) edits can be cubic in block count,
excluding the admission cost and argument/instruction size. The next
infrastructure step is a persistent predecessor/use index, invalidation
contracts and local certificates checked against a graph revision. A
future profitability policy should account for argument growth, block
layout and live-range extension rather than pursuing block count alone.

## 4. Integration and compatibility

`compile-optimized-runtime` now uses the final CFG-normalized program.
`optimize-runtime` remains the original isolated DCE API. The stage
record retains the original constant/value/DCE stages and adds a checked
control artifact with source, final candidate and edit history. Readback
recompiles the source and checks both the old DCE output and the final
program before native source/byte comparison. It returns the rebuilt
artifact, not the public constructor supplied by the caller.

`stage-function` and `optimized-function` intentionally denote the new
final output. `stage-demand` and `optimized-demand-function` expose the
pre-normalization DCE result. `optimized-live-count` remains the historical
pre-normalization demand-certificate size. Constructor arities of
`StagesAccepted` and `OptimizedObjectAccepted` increase by one; no other
constructor uses were found in the supplied source tree. External clients
that pattern match these constructors require migration.

The previous native canaries' exact old DCE shapes are tested against
that stage, while their observational comparisons still exercise the
final optimized program. A separate Cycle 25 canary checks the final
one-block native publication path. No file deletions are required.

## 5. Validation

From the directory containing Compiler/:

    python3 Compiler/Test/Reference/optimize_cycle22.py
    python3 Compiler/Test/Reference/optimize_cycle23.py
    python3 Compiler/Test/Reference/optimize_cycle24.py
    python3 Compiler/Test/Reference/optimize_cycle25.py

All four executable reference suites pass. Cycle 25 contains 256 edge
observations, 1,800 seeded reachable-DAG observations, 128 finite-loop
observations, 64 exact silent-cycle checks, and five forged-edit checks.
The DAG model includes calls and a conservative future quotient/trap
operation, not an assertion that Monad admits quotient as a primitive.
The native module `Compiler.Test.OptimizeCycle25` contains 13 assertions.
These have not been executed or type-checked: the supplied archive has
neither the full external dependencies nor the monadc executable.

## 6. Module map

* `Analysis.Control.Contract`: shared witness vocabulary only.
* `Analysis.Control.Edge`: producer's positional substitution algebra.
* `Pass.Optimize.Control`: decreasing untrusted graph proposals.
* `Pass.Optimize.ControlAudit`: independent structural and typed checks.
* `Pass.Optimize.ControlPipeline`: sequential audit and structural budget.
* `Test.OptimizeCycle25`: typed regression and native-publication canaries.

Next research thread: checked pass composition and incremental analysis
invalidation; then a canonical loop forest, natural loop construction,
preheaders and loop-invariant code motion with explicit speculation and
zero-trip-loop obligations. Do not confuse a syntactically pure expression
with one that is legal or profitable to move.
