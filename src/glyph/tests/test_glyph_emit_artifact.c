/// test_glyph_emit_artifact.c — rejecting unverified QTT-to-Emit publication
//// Dialect-gate regression
#include "glyph/glyph_emit.h"
#include "glyph/glyph_qtt_native.h"

#include <stdint.h>
#include <stdio.h>

int main(void) {
    /* Forged metadata is never a usable authorization token. The dialect
     * checker must reject it before the generic projection reads the graph. */
    GlyphQttNativeArtifact forged = {0};
    forged.function_node = GLYPH_NODE_INVALID;
    GlyphEmitFunction *published = (GlyphEmitFunction *)(uintptr_t)1u;
    GlyphEmitError error = {0};
    if (glyph_emit_lower_artifact(&forged, NULL, NULL, NULL, NULL,
                                   &published, &error) ||
        published != NULL ||
        error.code != GLYPH_EMIT_VERIFICATION_FAILED) {
        fprintf(stderr, "FAIL: unverified QTT artifact was published\n");
        return 1;
    }
    published = (GlyphEmitFunction *)(uintptr_t)1u;
    if (glyph_emit_lower_artifact(NULL, NULL, NULL, NULL, NULL,
                                  &published, &error) ||
        published != NULL || error.code != GLYPH_EMIT_INVALID_ARGUMENT) {
        fprintf(stderr, "FAIL: absent QTT artifact was published\n");
        return 1;
    }
    puts("Glyph QTT artifact gate: PASS");
    return 0;
}
