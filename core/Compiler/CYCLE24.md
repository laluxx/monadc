# Cycle 24 — Scoped value numbering and inductive availability

## Abstract

This cycle extends the optimizing runtime driver with checked global
redundancy elimination and copy propagation, between conditional constant
propagation and demand projection. It respects RuntimeHIR's existing
block-local naming discipline: equality is insufficient for substitution
unless an equivalent value is already available in the lexical scope. An
expression can be reused across a block boundary when its operands and
result are transported by the existing positional block arguments (or its
operands are immutable parameters or literals).

The producer performs bounded forward must analysis and lexical numbering.
The independent checker verifies an inductive entry invariant by pulling
each claimed equation backwards along every original incoming edge. It
then checks the original and candidate bodies in lockstep, admitting only
justified copies and operand substitutions. Fresh erasure admission is
required before and after the transformation. The subsequent checked DCE
pass removes unused copies and dead arguments.

## Research and design lineage

* Briggs, Cooper and Simpson, *Value Numbering*, Software: Practice and
  Experience 27(6), 1997. Distinguish hash-based lexical availability from
  global congruence partitions. DOI: 10.1002/(SICI)1097-024X(199706)27:6<701::AID-SPE104>3.0.CO;2-0.
  https://www.cs.tufts.edu/~nr/cs257/archive/keith-cooper/value-numbering.pdf
* LLVM EarlyCSE uses a dominator-tree traversal and scoped tables for
  inexpensive redundancy elimination. RuntimeHIR cannot simply reference
  an arbitrary dominating definition, so this design transports existing
  carriers through block arguments instead.
  https://llvm.org/doxygen/EarlyCSE_8cpp_source.html
* LLVM NewGVN separates congruence classes from elimination decisions. This
  cycle adopts the distinction, not the full cyclic partition refinement,
  phi-of-ops or memory-numbering algorithm.
  https://llvm.org/doxygen/NewGVN_8cpp.html
* CompCert's RTL CSE tracks equations between abstract value identifiers;
  its semantic preservation development motivates the explicit invariant
  and narrow arithmetic contract here.
  https://compcert.org/doc/html/compcert.backend.CSE.html
* GCC's SCC value numbering is a subsequent direction for cyclic congruence
  and stronger loop optimizations, not a claimed feature of this cycle.
  https://gnu.googlesource.com/gcc/+/e17936f842d2885447b6b8b82c2fb9cbf2679d7e/gcc/tree-ssa-sccvn.cc

## Semantic domain and transfer

A fact `Denotes r (WordKey t op xs)` says that the local r denotes the
result of evaluating the typed total word primitive op at xs. Keys compare
result representations as well as operations and ordered operands; Add,
Mul, Equal, BitAnd, BitOr and BitXor additionally permit a binary operand
swap. Copy is treated as a value alias rather than an expression key. No
other arithmetic identity is implicit. Calls, division, allocation, field
loads and unsupported operations are never numbered as expressions.

For block b, let I_b be its entry equations and G_b the equations generated
by original eligible instructions. The nominal SSA discipline and the
absence of mutable expression operands give E_b = I_b union G_b. For edge
e: p -> b, T_e is the partial renaming induced by the positional argument
map. A local has a carrier only if it is passed on that edge; the first
matching slot is selected deterministically. Parameters and literals
retain their identities. Only equations with transported result and all
operands survive. The producer computes the approximation

    I_entry = empty
    I_b = intersection { T_e(E_p) | e: p -> b }   (b != entry).

All tables start empty. Transfer is monotone under inclusion because
projection of each equation is independent of the other facts in its
set. Consequently the iterates form an ascending chain. After B sweeps
(or earlier equality), the produced tables satisfy I <= F(I). The bound
B is a precision/resource policy, not a lattice-height proof. It can miss
facts that would be discovered by additional iterations or an optimistic
must analysis. In particular, a cyclic invariant that must be discovered
coinductively can remain absent. No optimization relies on completeness.

## Independent validation and the proof boundary

For every destination fact the checker substitutes each destination local
by its exact incoming argument. A pulled result must be a predecessor
local. The pulled equation must match an original predecessor primitive
or a predecessor entry fact. The checker traverses original terminators,
not the producer's edge projection, and verifies both arms of a branch.
The original signature, row inventory and typed scope are checked.

The semantic argument is induction on the sequence of actual control-flow
transfers. The entry facts hold vacuously. If all predecessor entry facts
hold, its original eligible instructions establish the generated facts.
An edge binds the destination locals simultaneously to its operands, so
pullback validates each destination equation. This argument works on a
backedge without trusting an optimistic analysis seed. A circular fact
without an initial justification cannot pass all incoming edge checks.
The checker uses existing reachability admission; it does not itself
prove the reachability checker correct.

For the candidate, a lexical induction establishes equality of every
corresponding local. A changed computation must be a Copy of an earlier
available leader whose typed key agrees modulo established aliases and
permitted commutativity. Every retained instruction, foreign call,
terminator, target argument and trap is checked. Aliases are introduced
only by accepted copies; their representatives are flattened at insertion.
The checker records original equations, not speculative candidate facts.
Both inputs and outputs receive the existing typed-erasure checks.

These are executable validation conditions and a mathematical soundness
argument, not a completed kernel-checked simulation theorem. Primitive
congruence/commutativity and totality remain shared semantic obligations.

## Integration and infrastructure correction

The driver publishes SCCP -> value numbering -> DCE -> checked native
object compilation. It retains the original, SCCP, value-numbered and
final HIR source anchors. Public readback reconstructs the full route and
compares the additional intermediate artifact. `optimize-runtime` remains
DCE-only; `optimize-values` provides an isolated value-numbering entry.
Internal constructors `StagesAccepted` and `OptimizedObjectAccepted`
now have an additional checked value-number argument. All references in
the supplied tree are updated. Outside-tree pattern matches may need an
update. No existing module is deleted.

During integration a pre-existing bug was found in Erasure.Verify's
`source-incoming`: its first HBranch pattern matched either branch and
shadowed the false-arm clause. The corrected implementation tests both
actual destinations within a single constructor match. This matters for
phi-bearing branches and loop backedges. Duplicate destination arms are
still rejected by the existing ambiguity check. A native regression
fixture exercises a nonempty argument list on each branch arm.

## Scope and limitations

This is conservative global CSE with scoped value numbering, not full
SCC-based GVN, PRE, MemorySSA or e-graph saturation. It introduces no new
block arguments and performs no speculation, code motion or memory reuse.
The forward analysis uses lists, synchronous sweeps and repeated predecessor
lookups. The result can be less precise than an indexed dominator/SCC
solver, especially with duplicate carriers or expressions hidden behind
copies on predecessor edges. It also does not include a register-pressure
profitability model; redundancy elimination can lengthen live ranges.
The existing structural identity helpers are reused from Driver.RuntimeHIR;
extracting those helpers to a lower-level canonical IR utility is future
infrastructure work. No native runtime performance claims are made.

## Validation

Run from the directory containing Compiler/:

    python3 Compiler/Test/Reference/optimize_cycle22.py
    python3 Compiler/Test/Reference/optimize_cycle23.py
    python3 Compiler/Test/Reference/optimize_cycle24.py

The new independent Python model passed 1,024 diamond comparisons, 160
multi-hop comparisons, 64 loop comparisons and 1,000 seeded randomized
effect/trap comparisons, plus four forged-invariant/replacement rejection
checks. Both previous reference suites passed unchanged. The model covers
an untyped subset and does not execute Monad source. Native test module
`Compiler.Test.OptimizeCycle24` contains eleven assertions, including the
new false-arm erasure regression and a native-object canary. It was not
executed: the archive lacks a complete native toolchain and dependency
closure. The distinct unresolved Compiler.* import inventory is unchanged
at 27. No new unresolved internal import was added.

## Next vertical slice

Canonical CFG simplification is a natural next step: transparent jump
forwarding, positional edge composition, safe block merging, parallel
argument semantics, and a checked iteration policy for the optimization
pipeline. This will also help expose more opportunities to SCCP, GVN and
DCE without inventing illegal local references. A separate longer-term
track should establish native validation, prove the shared primitive laws
and introduce efficient persistent finite maps and indexed graph analyses.
