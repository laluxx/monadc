# Glyph IR v0.7 — typed hierarchical protocol IR

## 1. Scope

Glyph v0.7 is a strict C11 intermediate-representation kernel for Monad. It
combines typed operation/value topology, hierarchical regions, linear/affine
multiplicity, erased proof phases, canonical evidence, and independently
verified QTT resource/effect protocol dialects.

The kernel is intentionally QTT-independent. QTT-specific reconstruction lives
in `integration/monad_qtt.c`; a sealed artifact must satisfy both generic Glyph
well-formedness and the native QTT dialect verifier before publication.

## 2. Core graph model

A sealed graph consists of dense handle-indexed arenas for regions, nodes,
ports, edges, exits, boundary bindings, attributes, proof objects, and source
identities. Handles are semantic identities; internal pointers are not exposed
as stable identities.

A port type is the tuple

```text
(sort, payload, multiplicity, phase)
```

where `sort` distinguishes ordinary values from state/capability/loan/effect/
resumption/proof channels, `payload` is the dialect-defined canonical identity,
`multiplicity` is unrestricted/affine/linear, and `phase` is runtime or erased.

## 3. Operation schemas and instances

Schemas define ordered port groups. A group fixes polarity, sort,
multiplicity, and phase and can choose either a fixed payload or an
instance-dynamic payload. It can be exact-arity or variadic with explicit
minimum/maximum cardinality.

Every concrete node port records both its schema group ordinal and its instance
ordinal. The verifier reconstructs group cardinality and validates each port
against the frozen schema. Dynamic payload means “chosen per instance,” not
“unchecked.”

## 4. SSA and multiplicity

All ordinary data/protocol flow is explicit through edges.

- each input has exactly one producer;
- linear outputs have exactly one consumer;
- affine outputs have at most one consumer;
- edge endpoint types must agree exactly;
- erased values cannot flow into runtime authority;
- cross-region ordinary edges are illegal.

The sealed API exposes topology-derived `input_def`, `output_use_count`, and
`output_use` queries. Cached indexes are convenience data and are not trusted by
the verifier.

## 5. Hierarchical regions

Structured nodes own child regions via named role ids. Parent/child transfer is
only through explicit region imports, exits, and boundary bindings.

Child-role schemas support exact-one, optional, and variadic cardinality.

v0.7 additionally defines `GLYPH_SCHEMA_UNIFORM_CHILD_INTERFACE`: for every
child of such an operation, the set of `(binding kind, parent port)` interface
entries must be identical. This is the generic branch/alternative join
primitive used by the QTT protocol dialect.

## 6. Construction and trust boundary

Construction is mutable and untrusted:

```text
GlyphBuilder -> seal -> GlyphGraph -> glyph_verify
```

The schema registry is frozen before graph construction and authenticated by a
SHA-256 digest. Sealing produces immutable storage and convenience indexes.
`glyph_verify` recomputes semantic topology rather than accepting caches as
proof.

For native QTT artifacts the publication boundary is stronger:

```text
qtt_semantic_ir_verify
  -> native lowerer
  -> seal
  -> glyph_verify
  -> glyph_qtt_native_verify_artifact
  -> publish
```

## 7. Artifact identity

The schema-registry and exact-graph hash domains are versioned `v0.7`. The exact
hash includes operation-instance port structure, regions, topology, attributes,
proof objects, and relevant source identity data.

Changing verifier/schema semantics requires a hash-domain version change rather
than silently reinterpreting an old digest.

## 8. Native QTT value/region lowering

The Cycle-03 native lowering remains the ordinary value IR substrate. Current
Core forms are represented by QTT dialect nodes including literals, globals,
variables, lambdas, applications, lets, conditionals, sequences, places,
writes, borrows, performs, handlers, and quotes.

Canonical `QttTypeId.value` values are used directly as value payload
identities. `let`, `if`, lambda, borrow, and handler constructs create explicit
child regions with imports/exits/boundary bindings rather than hidden
cross-region references.

The returned artifact retains QTT Semantic-IR node -> Glyph value-node
correspondence.

## 9. Resource protocol dialect

### 9.1 Authority identity

QTT resource identity is `(module_id,binder_id)`. The bridge interns this exact
pair into an artifact-local high-half `GlyphTypeId` payload and returns the
bijection in `GlyphQttNativeArtifact.authorities`.

The mapping is not a hash. The dialect verifier requires all pairs and payloads
to be unique.

### 9.2 Capability and loan types

Resource authority is represented as linear erased ports:

```text
CAPABILITY(payload = authority-id)
LOAN(payload = alias-authority-id)
```

The resource state maintained during lowering is only a construction aid. The
published ownership/loan facts are represented by explicit token topology.

### 9.3 Transition operations

The dialect contains executable operations for allocation, borrow, alias,
end-alias, move, projected move, alias move/write, drop, duplication, rehome,
replacement, and branch.

Every non-branch resource op must match the next
`QttSemanticCapabilityTransition` exactly before emission. Transition ordinal,
kind, identities, place, representation, loan kind, before/after capability
state, target state, and control path are replayed.

### 9.4 Self-describing resource operations

Each concrete transition node stores canonical attributes for:

- resource kind and transition ordinal;
- representation and loan kind;
- source authority pair + exact artifact payload;
- target authority pair + exact artifact payload when present;
- parent alias pair + exact artifact payload when present; and
- canonical structural place: root authority, legacy projection id, depth, and
  projection path in big-endian encoding.

The dialect verifier cross-checks those attributes against the exported
authority table and the node's concrete protocol port payloads.

### 9.5 Structured branches

`qtt.resource.branch` has variadic capability/loan inputs and outputs and two
child regions. Both arms import the same parent authority interface. Each arm
lowers from an independently cloned state and must exit with extensionally equal
capability/loan shape.

The QTT branch-edge certificate is replayed against the actual transition
slice, live counts, and context fingerprints. Generic uniform-child-interface
verification independently checks both children expose the same parent-port
contract.

## 10. Effect protocol dialect

### 10.1 Effect authority

An explicit QTT effect capability id maps directly to a linear erased
`EFFECT(payload=capability_id)` token. The protocol region creates one seed per
capability and consumes every final token at `qtt.effect.finish`.

### 10.2 Perform

`qtt.effect.perform` consumes and reproduces one exact effect authority token
and records the capability and constructor ids. Input/output token identity must
be equal; this is rechecked by the sealed-artifact dialect verifier.

### 10.3 Branch

`qtt.effect.branch` transports the entire effect-token set across independent
then/else regions. Both children must have identical external interfaces and
return equal effect-state shape.

### 10.4 Handler

A deep handler is represented as a structured `qtt.effect.handle` with
computation and clause children. The selected operation must be a `perform` of
the same capability.

Current admitted runtime policies are abortive-direct and one-shot-linear.
Multi-shot/unrestricted policies currently reported unsupported by QTT are
rejected by Glyph rather than mapped to an invented protocol.

### 10.5 Resumption

A one-shot clause receives a synthetic linear erased `RESUMPTION` authority
bounded by `qtt.effect.resumption_contract` and `qtt.effect.resumption_end`.
The dialect verifier requires exactly one use and a terminal end node.

This proves scope, non-duplication, and non-escape. It does not yet prove an
actual dynamic resume invocation because current Core does not expose an
explicit resume operation.

## 11. QTT dialect verifier

`glyph_qtt_native_verify_artifact` is a public verifier over a sealed native
artifact. It first invokes generic `glyph_verify` and then checks properties the
generic dynamic schema cannot know.

Resource checks include:

- transition and branch mapping/ordinal integrity;
- schema-to-resource-kind agreement;
- exact authority-map membership;
- canonical structural-place encoding;
- source/target/parent metadata vs port payload identities; and
- exact type preservation for identity-preserving transitions.

Effect checks include:

- Semantic-IR index correspondence;
- allowed protocol operation kind;
- exact input/output effect authority equality;
- required capability attributes; and
- scoped one-shot resumption termination.

A regression test demonstrates this verifier adds semantic strength: changing
both endpoints of one effect edge preserves generic graph typing but violates
the operation's input/output authority identity, so generic verification passes
and dialect verification fails.

## 12. Proof objects

Canonical QTT proof objects remain available for audit and migration parity:
quantitative grade evidence, destructor/drop masks, resource transitions,
branch edges, call contracts, closure fields, and root effect judgments.

Executable topology and proof evidence are intentionally redundant in this
migration stage. Topology is used for operational authority invariants; proof
objects retain source certificate provenance and richer facts not yet migrated.

## 13. Honest semantic frontiers

v0.7 does not claim:

- executable lambda-body effects: lambda bodies are latent and require a
  callable-local effect interface;
- call-summary effects as protocol edges: call evidence remains proof data;
- exact dynamic one-shot invocation count without an explicit Core resume node;
- multi-shot continuation/frame semantics while QTT reports them unsupported;
- executable partial-destruction/drop-mask state;
- verified mutation/rewrite transactions;
- canonical binary decoding;
- alpha-equivalent/region-Merkle semantic identity; or
- backend migration to Glyph as sole resource/effect authority.

These boundaries are architectural rather than accidental omissions.

## 14. Verification targets

The default test suite covers the generic kernel, generic QTT importer,
deterministic renderer, instance/variadic schemas, and native QTT lowering.
Native tests include executable resource chains, branch-certificate replay,
effect perform/branch, one-shot handler scope, unsupported multi-shot rejection,
and a dialect-only hostile mutation.

`make qtt-native-check QTT_ROOT=...` compiles the production bridge against the
actual Monad QTT API. CMake exposes the equivalent optional production bridge
target through `GLYPH_MONAD_ROOT`.

## 15. Next direction

The next useful advances are protocol completeness and transformability:

1. fuse destructor/drop-mask certificates into executable resource state;
2. add callable effect interfaces and verified call-boundary authority flow;
3. connect explicit resume operations if/when Core exposes them;
4. run large differential parity corpora against QTT resource/ANF/drop output;
5. add transactional verified rewrites and dialect rewrite contracts;
6. add checked canonical serialization plus semantic alpha/Merkle identity; and
7. migrate backend authority only after parity is established.
