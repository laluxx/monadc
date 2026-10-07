# Glyph IR v0.6 — typed hierarchical graph IR

## 1. Scope

Glyph v0.6 is a compact C11 intermediate-representation kernel for Monad. Its
semantic center is a **typed hierarchical port graph**: operations own typed
ports, ports are connected by explicit region-local hyperedges, structured
operations own child regions, and boundary bindings are the only legal way to
relate parent operation ports to child-region imports/exits.

The kernel is intentionally dialect-neutral. QTT is a producer of Glyph, not a
trusted dependency of the kernel. The QTT dialect and native adapter live in
`integration/monad_qtt.c`.

This version is intended to be strong enough to host real compiler analyses and
rewrites while keeping claims precise. It does not yet claim an executable
encoding of every QTT ownership/effect judgment. See
`QTT_GLYPH_CYCLE_03.org` for the exact migration frontier.

## 2. Mathematical object

A sealed Glyph artifact can be viewed as

\[
G = (\Sigma, R, N, P, E, B, X, A, \Pi)
\]

where:

- `Σ` is a frozen schema registry;
- `R` is the region arena;
- `N` is the operation/node arena;
- `P` is the port arena;
- `E` is the region-local directed hyperedge arena;
- `B` is the parent/child boundary-binding arena;
- `X` is the named region-exit arena;
- `A` is the operation-attribute arena; and
- `Π` is the proof-object arena.

All semantic references are integer handles. Pointer identity is never
semantic identity.

### 2.1 Port type

A port has type

\[
\tau = (s, a, \mu, \phi)
\]

with:

- sort `s ∈ {value,state,capability,loan,effect,resumption,proof}`;
- payload identity `a : u64`;
- multiplicity `μ ∈ {unrestricted,affine,linear}`; and
- phase `φ ∈ {runtime,erased}`.

An ordinary edge is valid only when source and target port types are exactly
equal. This deliberately avoids implicit casts, payload reinterpretation, or
phase changes in the graph kernel. Such changes must be represented by explicit
operations in a dialect.

### 2.2 Operation schemas and instances

A schema contains an ordered list of **port groups**. Each group constrains:

- polarity;
- sort;
- multiplicity;
- phase;
- either an exact payload or a dynamic per-instance payload; and
- exact or bounded variadic cardinality.

For node `n` with schema groups `g_0 ... g_k`, the materialized port sequence is

\[
P(n) = g_0^0, ..., g_0^{m_0-1}, g_1^0, ..., g_k^{m_k-1}
\]

where each `m_i` satisfies the group's cardinality and each concrete port
satisfies the group's type constraint. Every port stores both `i` and its
instance ordinal. The verifier re-derives this partition from `Σ`; it does not
trust the builder's requested shape.

This distinction between schema type and instance type is required for calls,
closure captures, tuple-like operations, polymorphic operations, and other
ordinary compiler IR forms.

## 3. SSA and dataflow discipline

Each ordinary edge has exactly one output source and one or more input targets.
Edges never cross regions.

For every input port `p`:

\[
|def(p)| = 1
\]

For output port `p`, multiplicity constrains the number of target uses:

- unrestricted: no upper bound;
- affine: `|uses(p)| ≤ 1`;
- linear: `|uses(p)| = 1`.

The trusted verifier computes these facts from the edge arena. Seal-time
adjacency counts are caches only.

The public sealed API exposes input-definition and output-use queries so
compiler passes do not need internal structures.

## 4. Hierarchical regions

Every non-root region has:

- a parent region;
- an owning structured operation; and
- a schema-declared child role.

Ordinary edges are strictly local to one region. Cross-boundary data is made
explicit by two mechanisms:

1. **region imports** are region-owned output ports; and
2. **region exits** contain region-owned input ports.

A boundary binding associates a parent operation port with one child import or
exit. There is therefore no hidden capture or hidden cross-region SSA edge.

### 4.1 Child role cardinality

A schema child role is an interface contract:

- no flags: exactly one child region;
- `OPTIONAL`: zero or one;
- `VARIADIC`: one or more;
- both: zero or more.

The verifier counts actual child regions for every operation and enforces these
bounds.

This is important for structured control: an `if` schema cannot claim `then`
and `else` roles while omitting one arm, and a `let`/lambda/borrow schema cannot
silently lose its body region.

## 5. Phase and proof discipline

Proof values can exist as graph ports with erased phase. The kernel rejects an
edge from an erased proof output into a runtime or non-proof target. This is the
minimal generic non-escape invariant.

Opaque proof objects in `Π` are separate from proof-valued SSA ports. Proof
objects are useful for imported certificates and replay material that a dialect
checker understands. The generic kernel validates storage/range integrity but
does not pretend to understand every dialect's theorem.

That separation is deliberate:

- universal structural/type invariants belong in `glyph_verify`;
- QTT-specific certificate interpretation belongs in a QTT checker/dialect
  layer; and
- imported evidence is not automatically promoted to executable IR authority.

## 6. Construction, sealing, and verification

The lifecycle is:

```text
frozen schema registry
      |
      v
mutable GlyphBuilder
      |
      | seal (copy + indexes + exact hash)
      v
immutable GlyphGraph
      |
      | glyph_verify
      v
trusted consumer input
```

Sealing is not verification. This is important because a builder is an
untrusted producer and because tests intentionally mutate sealed internal
storage to prove the verifier recomputes important facts.

The schema registry has its own SHA-256 digest. A graph stores that digest and
verification rejects a graph checked against another registry.

## 7. Artifact identity

v0.6 exact hashing covers the semantic arenas and the concrete operation
instance structure, including schema-group/instance ordinals. Schema hashing
covers dynamic/variadic group flags and bounds plus child-role flags.

`H_exact` is a byte-exact artifact identity, not yet semantic alpha identity.
Two equivalent graphs with different non-semantic identities are not promised
to have equal exact hashes.

A later `H_sem` should normalize alpha-renamable handles and pair with
per-region Merkle hashes for incremental invalidation.

## 8. QTT native lowering

Let `F` be a `QttSemanticFunction` and `t = source(F)`.

The native bridge admits translation only if

\[
verify_{QTT}(F,t) = valid.
\]

It then lowers the verified Core tree and Semantic-IR preorder together. At
each visited term the Semantic-IR node must reference the same Core source and
kind and carry a nonzero canonical `QttTypeId`.

We can write the structural lowering judgment informally as

\[
F ; \Gamma ; r \vdash t \Downarrow_G v
\]

where `Γ` maps qualified `QttCoreVar = (ModuleId,BinderId)` identities to
region-local Glyph value references, `r` is the current region, and `v` is the
result output port.

### 8.1 Variables

A variable lookup resolves a qualified binder in `Γ`. Glyph emits an explicit
`qtt.var` identity operation whose input is connected to the bound value and
whose result has the same `QttTypeId` payload.

This makes use sites explicit rather than treating a binder lookup as invisible
metadata.

### 8.2 Let

For strict call-by-value `let x = a in b`:

1. lower `a` in the parent region;
2. create `qtt.let` with a typed value input, capture group, and result;
3. create a lexical body region;
4. bind the value input to a child import for `x`;
5. bind any outer captures through explicit owner inputs and child imports;
6. lower `b` in the child environment; and
7. connect the child result to an exit and export it to the owner's result.

Evaluation of `a` remains in the parent, matching strict CBV structure; the
lexical scope of `x` is the child region.

### 8.3 Conditional

The condition is lowered in the parent. The operation owns exactly one `then`
and one `else` region. Outer references used by either arm become explicit
capture operands and separate imports into each arm. Each arm exports its
result to the common structured result port.

This is structurally close to region-based SSA and RVSDG-style control: the
branch bodies are explicit subgraphs with explicit interfaces rather than
hidden CFG side channels.

### 8.4 Lambda

A lambda emits capture operands plus a closure result and owns a closure-body
region. Free outer references become explicit captures. Formal parameters are
represented as child-region imports and are materialized lazily when a
parameter is actually referenced.

The closure-body normal exit is intentionally not exported to the lambda's
construction result: executing the body and constructing the closure are
separate dynamic events.

### 8.5 Borrow and handler

Borrow creates a loan-scope child region and imports the base resource/value
through the owner. Handler computation and clause are distinct child regions.
This cycle gives them correct structural containment and value interfaces;
first-class loan/effect protocol edges remain the next semantic layer.

## 9. QTT evidence transport

The native adapter serializes QTT evidence into versioned canonical proof
objects using explicit big-endian scalar encodings. It does not `memcpy` C
struct representations into proof identity.

The imported sets are:

- grade evidence and solved usage;
- destructor IDs and partial-move masks;
- capability transitions and control paths;
- branch edge/context summaries;
- call transfer/type/representation/nominal-authority contracts;
- closure field storage/exit/destructor evidence; and
- root effect-judgment fingerprints/constraint result.

Node-indexed evidence is attached to the mapped semantic operation. Function
scope evidence is attached to the `qtt.function` anchor.

## 10. What is independently established in v0.6

If `glyph_qtt_native_lower(F)` succeeds, the following have been checked at
runtime:

1. QTT's own Semantic-IR verifier accepted `F` against its Core source;
2. the native adapter observed exact source/kind preorder agreement;
3. every materialized Glyph operation satisfied its frozen schema instance;
4. every ordinary Glyph edge is region-local and exactly type-equal;
5. every input has one producer;
6. linear/affine output fanout rules hold;
7. structured owner/child roles and cardinalities hold;
8. exits and boundary bindings have valid owners, directions, roles, and types;
9. erased proof edges cannot escape to runtime dataflow; and
10. the graph's schema digest matches the registry used to verify it.

This is a strong structural preservation boundary, but it is **not** a proof
that Glyph has independently re-derived QTT's capability/effect theorems. Those
certificates are transported, not fully replayed, in this cycle.

## 11. Trust boundary

The intended trusted computing base is small:

- schema-registry digest rules;
- graph structural representation;
- exact type equality;
- region/boundary invariants;
- multiplicity/phase checks; and
- dialect-independent verification.

The QTT adapter, renderers, caches, correspondence maps, and future optimization
passes are untrusted producers/consumers. A pass may produce a candidate graph;
it does not gain authority merely by being part of the compiler.

## 12. Next theoretical/engineering cycle

The highest-value next work is protocol IR, not more annotations:

1. introduce first-class capability and loan transitions whose ports encode
   checked before/after authority;
2. reconstruct QTT branch contexts into region interfaces and check
   extensional join equality;
3. represent effect rows/handler resumptions as effect/resumption protocols;
4. add a dialect verifier that replays imported QTT certificates against those
   protocols;
5. add canonical serialization/decoder verification;
6. add semantic alpha hashing and region Merkle identities;
7. add transactional rewrites with post-rewrite verification and preserved
   proof obligations; and
8. perform differential parity against real QTT resource, ANF, destructor and
   effect corpora before deleting any legacy authority path.

That is the point at which Glyph can credibly become the sole semantic IR
between QTT elaboration and execution lowering.
