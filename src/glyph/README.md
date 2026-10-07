# Glyph IR v0.7

Glyph is Monad's typed hierarchical proof-carrying IR kernel. **Cycle 04** moves
QTT resource/effect authority from opaque evidence into executable Glyph
protocol topology while keeping the trusted kernel QTT-independent.

v0.7 adds verifier-enforced uniform child interfaces, linear `CAPABILITY`,
`LOAN`, `EFFECT`, and scoped `RESUMPTION` protocols, independent replay of QTT
resource transitions and branch certificates, exact authority-identity
correspondence, and a sealed-artifact QTT dialect verifier layered on top of
the generic `glyph_verify` kernel.

The native publication path is now:

```text
QttSemanticFunction
  -> qtt_semantic_ir_verify
  -> untrusted native lowering
  -> sealed Glyph graph
  -> glyph_verify
  -> glyph_qtt_native_verify_artifact
  -> published GlyphQttNativeArtifact
```

The complete theory/engineering record is **`QTT_GLYPH_CYCLE_04.org`**. The
architecture reference is **`Glyph_IR_v0.7.md`**.

```sh
make clean
make test
make qtt-native-check QTT_ROOT=/path/to/monad/src
```

CMake can build the production adapter directly with
`-DGLYPH_MONAD_ROOT=/path/to/monad/src`.

Current deliberate boundaries: lambda-body effects remain latent rather than
borrowed into the enclosing invocation; call-summary effects are still
proof/call-contract evidence; and QTT's current multi-shot/unrestricted handler
runtime policy is unsupported, so Glyph fails closed instead of inventing a
frame protocol.
