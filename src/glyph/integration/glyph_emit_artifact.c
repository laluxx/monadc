/// glyph_emit_artifact.c — QTT dialect authorization before runtime projection
//// Verified artifact entry point
#include "glyph/glyph_emit.h"
#include "glyph/glyph_qtt_native.h"

#include <stdio.h>
#include <string.h>

/* This unit is deliberately separate from the generic lowering adapter.
 * Standalone Glyph lowering only links the generic kernel; lowering a QTT
 * artifact requires the native dialect verifier and must never substitute
 * generic graph validity for QTT resource/effect/protocol authority. */
bool glyph_emit_lower_artifact(const GlyphQttNativeArtifact *artifact,
                               GlyphEmitConstantResolver resolve_constant,
                               void *constant_ctx,
                               GlyphEmitSymbolResolver resolve_symbol,
                               void *symbol_ctx,
                               GlyphEmitFunction **out_function,
                               GlyphEmitError *error) {
    if (out_function)
        *out_function = NULL;
    if (!artifact || !out_function) {
        if (error) {
            *error = (GlyphEmitError){.code = GLYPH_EMIT_INVALID_ARGUMENT,
                                      .node = GLYPH_NODE_INVALID};
            snprintf(error->detail, sizeof(error->detail),
                     "missing QTT artifact or output pointer");
        }
        return false;
    }
    GlyphQttNativeError verify_error = {0};
    if (!glyph_qtt_native_verify_artifact(artifact, &verify_error)) {
        if (error) {
            *error = (GlyphEmitError){.code = GLYPH_EMIT_VERIFICATION_FAILED,
                                      .node = artifact->function_node};
            snprintf(error->detail, sizeof(error->detail),
                     "QTT dialect verifier rejected sealed artifact (code %u)",
                     (unsigned)verify_error.code);
        }
        return false;
    }
    return glyph_emit_lower(artifact->graph, artifact->registry,
                            artifact->function_node, resolve_constant,
                            constant_ctx, resolve_symbol, symbol_ctx,
                            out_function, error);
}
