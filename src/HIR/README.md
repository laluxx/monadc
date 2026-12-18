# Monad HIR graph

`src/HIR` implements Monad's typed hierarchical graph intermediate
representation. Its public C API uses `HIR*` types, `hir_*` functions, and
`HIR_GRAPH_*` constants from `include/HIR/`.

The graph is a standalone C11 kernel: mutable `HIRBuilder` values seal into
immutable `HIRGraph` values, then `hir_verify` checks graph and schema
invariants. QTT import, native QTT adaptation, and rendering are explicit HIR
boundary modules; the trusted graph kernel does not depend on QTT or
machine-code generation.

Registry and graph digests use HIR-specific v0.7 domain tags. This rename
changes digest values from Glyph-tagged builds; these hashes identify the exact
representation and are not cross-version cache keys.

This graph HIR is distinct from the operational SSA HIR in `src/emit`.
Emit owns the graph-to-operational lowering in
`src/emit/integration/hir_graph_emit.c`; both adapters are built into Emit's
normal static library. Emit keeps the graph kernel as a separate link
dependency.

The standalone HIR build does not depend on Emit. The main compiler does not
yet publish this graph from its QTT compilation pipeline; the Emit subsystem
build and acceptance tests exercise the graph-to-native-object path directly.

## Build and tests

From the repository root:

```sh
make -C src/HIR
make -C src/HIR test
```

The standalone suite covers the graph kernel, dynamic schema instances, QTT
import, rendering, and native QTT adaptation against the test QTT interface.
Emit's default `check` also covers graph lowering through module verification,
optimization, native object generation, and execution:

```sh
make -C src/emit hir-graph-acceptance
```

CMake is also supported:

```sh
cmake -S src/HIR -B build/hir-graph -DBUILD_TESTING=ON
cmake --build build/hir-graph
ctest --test-dir build/hir-graph --output-on-failure
```

Configure `HIR_MONAD_ROOT` to build the production QTT adapter against Monad's
QTT headers. The Emit static library includes the graph adapters and requires
the separately built `libmonad_hir_graph.a` at link time. Consumers of
`hir_emit_lower_artifact` must also link the production QTT adapter before the
graph archive, for example:

```text
libmonad_emit.a libmonad_hir_qtt_bridge.a libmonad_hir_graph.a
```
