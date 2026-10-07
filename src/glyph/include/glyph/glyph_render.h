#ifndef GLYPH_RENDER_H
#define GLYPH_RENDER_H

#include "glyph/glyph.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef GlyphStatus (*GlyphRenderWriteFn)(void *context,
                                          const char *bytes,
                                          size_t size);

typedef struct GlyphRenderWriter {
    void *context;
    GlyphRenderWriteFn write;
} GlyphRenderWriter;

/*
 * Deterministic views derived only from explicit sealed topology.  Rendering is
 * deliberately outside the TCB; both functions first ask the trusted verifier
 * to accept the graph and reject invalid input.
 */
GlyphStatus glyph_render_text(const GlyphGraph *graph,
                              const GlyphSchemaRegistry *registry,
                              const GlyphRenderWriter *writer,
                              GlyphVerifyError *verify_error);

GlyphStatus glyph_render_dot(const GlyphGraph *graph,
                             const GlyphSchemaRegistry *registry,
                             const GlyphRenderWriter *writer,
                             GlyphVerifyError *verify_error);

#ifdef __cplusplus
}
#endif

#endif /* GLYPH_RENDER_H */
