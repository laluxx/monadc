# Glyph IR v0.7 — implementation status

Cycle 04 turns QTT's resource and explicit effect evidence into independently
checkable Glyph protocol graphs. QTT remains an untrusted producer. A native
artifact is published only after QTT source verification, generic Glyph
verification, and the QTT dialect verifier all succeed.

## Implemented in v0.7 / cycle 04

### Generic kernel

- `GLYPH_SCHEMA_UNIFORM_CHILD_INTERFACE`: every realized child of a structured
  operation must expose the same set of `(binding kind, parent port)` boundary
  bindings. This makes branch/interface equality a verifier fact.
- Dedicated verifier diagnostics for duplicate and mismatched child interfaces.
- The v0.6 instance-typed/variadic schema system and immutable SSA def/use API
  remain the basis of the protocol dialect.
- Schema and exact-graph hash domains advanced to v0.7 because verifier/schema
  semantics changed.

### Executable resource protocol

- A separate structured resource region is lowered from the actual
  `QttResourceBlock` returned by `qtt_semantic_ir_resources`.
- Every flat `QttSemanticCapabilityTransition` is replayed against its concrete
  resource operation and control path before a Glyph protocol node is emitted.
- `ALLOC`, `BORROW`, `ALIAS`, `END_ALIAS`, `MOVE`, `MOVE_PLACE`, `MOVE_ALIAS`,
  `WRITE_ALIAS`, `DROP`, `DUP`, `REHOME`, and `REPLACE` have explicit linear
  capability/loan topology.
- Exclusive reborrows suspend and later restore the parent loan through linear
  `LOAN` values rather than mutable side metadata.
- Branches are structured operations with identical child authority interfaces;
  each arm is lowered independently and must produce extensionally equal
  protocol state.
- QTT branch certificates are independently replayed: transition slice,
  entry/exit live counts, control path and context fingerprints must agree.
- Source, target, parent-loan and structural-place identities are encoded as
  canonical operation attributes and cross-checked against actual port payloads.
- Exact QTT `(module_id,binder_id)` authority identity is interned into a
  collision-free exported payload table; it is not replaced by a hash.

### Executable effect protocol

- One linear erased `EFFECT` token is created for each explicit capability id
  executed by the current Core invocation.
- `perform` threads the exact effect token through a dedicated protocol node.
- `if` transports the whole effect-authority interface through independent then
  and else regions and rejoins only after interface equality is established.
- Deep handlers become structured effect boundaries with computation/clause
  regions and complete effect-token interfaces.
- Abortive handlers need no resumption token.
- One-shot handlers receive a scoped linear `RESUMPTION` token that must have
  exactly one use and terminate at `qtt.effect.resumption_end`.
- Multi-shot/unrestricted handlers fail closed because the current QTT runtime
  policy reports them unsupported; Glyph does not fabricate a continuation
  frame model.

### Sealed-artifact QTT dialect verification

`glyph_qtt_native_verify_artifact` first re-runs generic `glyph_verify`, then
checks QTT-specific semantic invariants without consulting QTT source state:

- transition and branch ordinal correspondence;
- resource schema/kind agreement;
- exact source/target/parent authority attributes and exported authority table;
- canonical structural-place encoding;
- resource port payloads against declared authority identities;
- effect semantic-node correspondence and authority preservation;
- scoped one-shot resumption consumption.

A hostile regression mutates both ends of an effect edge so the generic graph
remains type-correct; generic `glyph_verify` accepts it, while the dialect
verifier rejects the semantic authority mismatch. This demonstrates the two
verification layers enforce distinct properties.

## Retained foundations

- Frozen SHA-256 schema registries and exact graph hashes.
- Opaque builder / immutable sealed graph split.
- Explicit regions, imports, exits and boundary bindings; no ordinary
  cross-region edges.
- Linear/affine fanout and erased-phase non-escape verification.
- Per-instance typed and variadic schema ports.
- Structured child-role cardinality.
- Immutable descriptors and topology-derived SSA def/use queries.
- Canonical proof objects for grades, destructors/drop masks, calls, closure
  fields, resource/effect evidence and root effect judgments.
- Deterministic renderers and the generic fail-closed QTT view importer.

## Validation completed for this cycle

The final source was exercised through independent toolchains and build paths:

- clean GCC `make test` with `-Wall -Wextra -Wpedantic -Werror`;
- production bridge compile against the uploaded real QTT headers via
  `make qtt-native-check`;
- CMake build with the real-QTT bridge target plus 5/5 passing CTest suites;
- clean Clang `make test` with warnings as errors;
- full AddressSanitizer + UndefinedBehaviorSanitizer test suite; and
- Clang static analysis of the kernel sources and native QTT bridge.

The analyzer initially exposed three conservative backing-array dereference
paths in resource branch simulation; the simulator was hardened with explicit
array checks and the final analyzer run is clean.

## Deliberately not claimed yet

- Lambda-body effect protocols: lambda bodies are latent code and require a
  closure-local execution boundary rather than borrowing enclosing authority.
- Effect authority implied only by call summaries/contracts is not yet expanded
  into executable call-boundary effect tokens.
- The one-shot scope token proves non-duplication/non-escape of resumption
  authority; Core currently has no explicit `resume` operation, so it does not
  prove a dynamic invocation count.
- Multi-shot continuation/frame protocols remain unsupported until QTT exposes
  a runtime policy that can be represented and verified faithfully.
- Destructor/drop-mask evidence is canonical proof data but has not yet been
  merged into the executable resource topology as partial-destruction state.
- No transactional rewrite framework, canonical binary decoder, semantic
  alpha/Merkle region identity, or backend-as-sole-Glyph-authority migration yet.
- Differential testing against large real Monad resource/ANF/drop corpora is
  still a next-cycle target.

See `QTT_GLYPH_CYCLE_04.org` for the proof boundary and migration plan.
