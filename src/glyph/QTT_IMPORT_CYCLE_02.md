# Glyph v0.5 — QTT import cycle 2

## Purpose

This cycle turns the migration map into executable C without widening the trusted
kernel or inventing unavailable Monad structure layouts.

The concrete compiler integration is intentionally split into two pieces:

```text
QttSemanticFunction
        |
        | thin Monad adapter (untrusted)
        v
GlyphQttFunctionView
        |
        | generic importer (untrusted)
        v
GlyphBuilder
        |
        v
sealed GlyphGraph
        |
        | trusted
        v
glyph_verify
```

Only the final verified graph is returned.

## Why a semantic view exists

The v0.5 documents were written after inspection of a QTT subsystem, but this
standalone archive does not contain those concrete C declarations. Reconstructing
`QttSemanticFunction` or `QttSemanticNode` from prose would create a fake ABI and
silently encode guesses as compiler authority.

`GlyphQttFunctionView` therefore expresses only the facts the import map says
must cross the boundary:

- lexical/control regions;
- operation schema identity;
- explicit typed ports/wires;
- capability/effect/value topology;
- child-region ownership and boundary bindings;
- certified facets;
- replayable proof objects;
- source correspondence.

The Monad-side adapter may be small, versioned with the actual QTT structs, and
removed after migration. Glyph itself does not depend on QTT headers.

## Fail-closed completeness

A view is accepted only when `GLYPH_QTT_VIEW_COMPLETE` is set. An adapter that
finds an evidence object it cannot map records it in `unsupported[]`.

The generic importer then returns:

```text
GLYPH_QTT_IMPORT_UNSUPPORTED_IMPORT
```

It does not attach an opaque annotation and continue.

## Ordering is not authority

Input arrays may be in arbitrary order. The importer indexes stable source IDs
and recursively resolves region/node dependencies. A child region is emitted
only after its parent region and structured owner node exist. Cycles are rejected
with `GLYPH_QTT_IMPORT_DEPENDENCY_CYCLE`.

This prevents array position from accidentally becoming a semantic rule.

## Correspondence

Every successfully imported source object obtains a correspondence record:

```text
(source-kind, source-id) -> (GlyphObjectKind, Glyph handle)
```

The table is canonicalized by `(source-kind, source-id)` before it is exposed.
It supports source diagnostics and, in the next cycle, differential comparison
against legacy QTT projections.

## Verification gate

The importer never treats successful construction as proof of validity.

```text
build -> seal -> glyph_verify -> publish
```

If verification fails, the sealed graph and correspondence table are destroyed
and no partial artifact escapes.

## Visual projection

The deterministic text/DOT renderers are deliberately untrusted. They first ask
the trusted verifier to accept the graph. They then derive wires from the sealed
edge arena, not cached producer/consumer counts or region adjacency indexes.

This makes the visual view useful for the next implementation step: render
imported real Monad functions and compare them with existing QTT diagnostics and
oracles.
