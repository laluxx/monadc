# Cycle 27 — Dominance, natural regions and certified graph shape

## Abstract

The optimizer of Cycle 26 can repeat a connected sequence of checked
rewrites. Cycle 27 supplies the graph-theoretic information required by
loop transformations: exact dominance, immediate dominators, natural
loops with merged latches, nesting, dominance frontiers, occurrence-aware
entry and exit boundaries, and reducibility. The producer and checker
use different path directions and algorithms. The public snapshot is
anchored to the control shape, with explicit invalidation when edges
change. The implementation is a reference-quality, deterministic
algorithmic foundation, not a claim of linear-time performance or of
kernel-checked semantic preservation.

## 1. Research lineage and design constraints

* Allen and Cocke's classical dataflow formulation of dominance is the
  producer's specification. See Cooper, Harvey and Kennedy,
  [A Simple, Fast Dominance Algorithm](https://www.cs.tufts.edu/comp/150FP/archive/keith-cooper/dom14.pdf),
  for the historical equations and the practical immediate-dominator
  alternative. The implementation here uses full-set descending
  iteration, not the CHK reverse-postorder algorithm.
* Georgiadis and Tarjan,
  [Dominator Tree Certification and Independent Spanning Trees](https://arxiv.org/abs/1210.8303),
  provide the research direction for a scalable certifier. We do not
  implement their linear-time certificate. Instead, the independent
  oracle checks the literal path-deletion characterization, which is
  particularly easy to audit and test against simple-path enumeration.
* LLVM's [Loop Terminology](https://llvm.org/docs/LoopTerminology.html)
  motivates the header/latch/preheader/exit vocabulary and the fact
  that natural loops alone cannot describe every cyclic CFG. Its
  [Cycle Terminology](https://llvm.org/docs/CycleTerminology.html)
  distinguishes irreducible cycles from single-entry natural loops.

RuntimeHIR labels are nominal Nat identifiers, not dense positions.
Block arguments are positional; parallel occurrences must remain
separate when selecting a preheader or describing exits. Graph analysis
itself admits parallel occurrences, including ones current erasure may
reject. The typed driver still requires the existing runtime admission.

## 2. Exact dominance

Let G=(V,E,s) be a finite directed graph with distinguished entry s.
The graph contract requires a nonempty vertex universe, unique labels,
closed edge endpoints, and reachability of every vertex from s. We
reject malformed domains instead of assigning unreachable blocks
vacuous dominance facts.

A vertex d dominates v iff every path from s to v passes through d.
The descending equations are

    D(s) = {s}
    D(v) = {v} union intersect_{p -> v} D(p)

for non-entry v. All non-entry rows start at V. The transfer is monotone
under inclusion, and its first application can only decrease the
initial relation. By monotonicity, each following sweep also decreases.
A strict sweep removes at least one pair; at most |V|^2 pairs can be
removed. The bound |V|^2+1 includes the equality observation.

Path argument: for a non-entry endpoint, paths arrive via a predecessor;
intersecting all predecessor facts and adding the endpoint therefore
implements the path definition. Inductively, successive sweeps remove
candidate dominators when a path avoiding that candidate has been
exposed. Any counterexample path has a simple representative, so the
stable descending result is exact. This is a mathematical argument,
not a proof term checked by the Monad kernel.

### 2.1 Independent checking

For every d in V, run reachability from s in G with d removed:

    d in D(v)  iff  v not in Reach(G - d, s).

The checker scans original terminators, without using the incoming
index or the producer's meet equation. A simple path has at most
|V|-1 edges. A synchronous extension budget of |V| therefore suffices.
The entry case d=s yields the empty reachability set. The case d=v
establishes reflexivity. Checking every column plus canonical, complete
row domains checks omissions and extra facts equally.

The immediate dominator of v != s is the strict dominator p such that
all strict dominators of v dominate p. Strict dominators of a reachable
vertex form a chain. The audit requires one such parent per non-entry
vertex, with no extraneous parent rows. This is independent of the
producer's search order and does not merely accept a plausible tree.

## 3. Natural loops

A dominance backedge is an occurrence u -> h where h dominates u.
For each header h, L_h is the set of source labels of all such edges.
Its region is

    B_h = {h} union {v | exists u in L_h.
                         v reaches u in G - h}.

The producer starts a reverse worklist from the latches other than h,
with h already marked. The marked header is a barrier. Marking on enqueue
bounds the number of pops by |V|. A singleton self-loop contributes its
header without any non-header work. All latches of a common header are
merged; multiple backedge occurrences from a single label contribute
one latch, not several independent loop regions.

The checker computes the same path relation forward from each possible
member with h removed. It also recomputes latch sets from the syntax,
requires exactly one region for each nonempty latch set, and checks that
h dominates every member. No region may be omitted. The audited family
must be laminar: distinct bodies are disjoint or strictly nested. The
nearest strictly containing body is the parent. This representation
supports natural loops inside irreducible graphs but does not claim to
compute a full Havlak cycle hierarchy or SCC partition.

## 4. Reducibility and the residual certificate

Delete every dominance backedge from G. A reachable flow graph is
reducible precisely when this residual graph is acyclic. The producer
peels zero-indegree vertices, giving a topological prefix P and a
residual set Q. The audit checks that each prefix element belongs to the
remaining universe and has no predecessor there; at the boundary,
Q must exactly equal the remaining universe and every element of Q
must have an incoming edge from Q in the residual graph.

If Q is empty, P is a topological ordering. Otherwise, indefinitely
following a predecessor within finite nonempty Q repeats a vertex,
proving a residual cycle. Q may contain downstream vertices not in
any cyclic SCC; its name and API intentionally do not claim otherwise.
This distinction prevents an irreducible cycle with no natural-loop
header from being mistaken for an acyclic function.

## 5. Interfaces for subsequent SSA and loop transformations

`Queries.mon` derives:

* the nearest containing header and header lookup;
* exact external-entry and exit occurrences with original payloads;
* a dedicated preheader, only when the header is not the function
  entry, exactly one external occurrence enters it, and its source has
  exactly one outgoing occurrence;
* the dominance frontier DF(x), defined by an edge p -> y with x
  dominating p but not strictly dominating y. Self-frontiers are valid.

These are preconditions for loop normalization and SSA repair, not a
permission to hoist a computation. LICM will additionally require
value availability and transport across block-local lexical scopes,
loop invariance, effect and trap safety, and a control/semantic argument.
Loop canonicalization may insert blocks, so it cannot blindly reuse
Cycle 26's strictly non-growing round-size policy.

## 6. Source identity and integration

`LoopSnapshot` stores the source anchor, exact dominance relation,
and audited forest. Refresh validates the old witness before using
Cycle 26's `same-control-shape?`; an invalid old snapshot is rebuilt.
The shape preserves entry, ordered nominal block labels, arms and
successor labels. It is deliberately stronger than unordered graph
isomorphism. Operand-only and edge-payload-only changes are irrelevant
to dominance, but all boundary queries inspect the current source to
avoid stale payloads. No numeric revision identifier is authoritative.

`Driver.OptimizedRuntime.analyze-runtime-loops fuel source` first
constructs and verifies erasure, then publishes a checked loop snapshot.
`analyze-optimized-loops fuel object` analyzes the final source exposed
by an optimized artifact. It does not authenticate an externally forged
object; use the existing readback API for that. Loop analysis is opt-in,
not imposed on every native object emission. Existing optimizer APIs,
artifact constructors, and reducing schedule remain unchanged.

The older mutable-CFG SSA dataflow subsystem has its own dominator
representation; this delta does not migrate it. A later consolidation
should abstract the finite adjacency view and reuse a shared certifier
across the mutable and typed pipelines. Keeping the change confined to
RuntimeHIR avoids an untested migration of the original SSA verifier.

## 7. Cost, trust and future work

Storage for the explicit dominance relation is O(V^2), in addition to
the incidence index and loop membership sets. With list-backed sets and
rows, lookup, intersection and repeated scans are not constant time.
The solver has a conservative quadratic bound on strict sweeps, each
performing predecessor meets. The deletion oracle performs up to V
reachability closures for dominance and up to V closures per loop
header for membership. These are deliberately independent reference
algorithms, not modern asymptotic implementations. No performance
claim follows from the mathematical fuel bounds.

A future producer can use reverse postorder and immediate-dominator
intersection (CHK), or a semidominator algorithm, while preserving the
exact reference audit as a differential oracle. A production certifier
should explore divergent spanning trees and interval-numbered tree
queries. Compact dense indexes and bitsets can improve both worklists
and reachability. For irreducible regions, a separate cycle hierarchy
is necessary before applying transforms that assume reducibility.

The important trust boundary is that public constructors are not
proofs. The checkers are executable Boolean predicates over graph
syntax. Their soundness arguments above are mathematical sketches;
no native type checking or kernel-checked correctness theorem was
established in this environment.

## 8. Reproduction and validation

Apply the archive after Cycle 26 from the directory containing
`Compiler/`. There are no deletions. Run:

    for cycle in 22 23 24 25 26 27; do
        python3 "Compiler/Test/Reference/optimize_cycle${cycle}.py" || exit 1
    done

Cycle 27's executable Python reference model compares descending
iteration against independent enumeration of simple paths and compares
residual-cycle claims against DFS. It covers all reachable graphs of
size one through four with at most two distinct outgoing edges, seeded
random graphs including parallel edges and sparse labels, nested loops,
multi-latch loops, irreducibility, malformed graphs and forged certificates.
The source-level module `Compiler.Test.OptimizeCycle27` provides 14
native assertions. Those assertions were NOT executed. The complete
Prelude/Core and native monadc toolchain are absent; the internal import
inventory remains 27 unresolved modules. Passing Python tests does not
establish that the Monad implementation compiles or is correct.
