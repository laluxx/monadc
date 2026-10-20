#ifndef GLYPH_EMIT_H
#define GLYPH_EMIT_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "glyph/glyph.h"

#ifdef __cplusplus
extern "C" {
#endif

/*
 * Glyph IR -> emitter IR bridge.
 *
 * Lowers the value subgraph reachable from a sealed, verified QTT Core function
 * into the general emitter form (src/emit ir_func_t): a CFG of scalar
 * instructions over typed value ids.  Protocol ports (CAPABILITY/LOAN/EFFECT/
 * RESUMPTION/PROOF, all GLYPH_PHASE_ERASED) carry no runtime representation and
 * are never lowered; the resulting emitter function is the executable
 * interpretation of the certified Core topology.
 *
 * The emitter layer stays self-contained: this header only forward-declares
 * the emitter function object as an opaque GlyphEmitFunction.  The functions
 * produced are plain emitter IR (src/emit/ir.h ir_func_t) and flow through the
 * normal trusted pipeline (ir_verify -> optimization -> machine lowering).
 */

typedef struct GlyphEmitFunction GlyphEmitFunction;
/* Matches the GlyphQttNativeArtifact in glyph/glyph_qtt_native.h. */
typedef struct GlyphQttNativeArtifact GlyphQttNativeArtifact;

typedef enum GlyphEmitCode {
    GLYPH_EMIT_OK = 0,
    GLYPH_EMIT_INVALID_ARGUMENT,
    GLYPH_EMIT_UNSUPPORTED_CORE,
    GLYPH_EMIT_MISSING_OPERAND,
    GLYPH_EMIT_IR_ERROR,
    GLYPH_EMIT_ALLOCATION_FAILURE,
    GLYPH_EMIT_VERIFICATION_FAILED
} GlyphEmitCode;

typedef struct GlyphEmitError {
    GlyphEmitCode code;
    GlyphNodeId node;
    uint32_t port;
    char detail[192];
} GlyphEmitError;

/*
 * The sealed graph carries no literal payloads or global names; those live in
 * QTT/AST compiler-side state. These resolvers let the compiler recover them.
 * A constant resolver is REQUIRED when a lowered value depends on qtt.literal:
 * type identity is not constant data. The symbol resolver may be NULL; direct
 * globals then use the stable module/binder-derived symbol convention.
 */
typedef bool (*GlyphEmitConstantResolver)(void *ctx, GlyphNodeId node,
                                          uint32_t port,
                                          GlyphTypeId payload_type,
                                          int64_t *out_value);
typedef bool (*GlyphEmitSymbolResolver)(void *ctx, uint64_t module_id,
                                        uint64_t binder_id, char *symbol,
                                        size_t symbol_cap);

const char *glyph_emit_code_name(GlyphEmitCode code);
size_t glyph_format_emit_error(const GlyphEmitError *error, char *buffer,
                               size_t buffer_size);

/*
 * Lower `function_node` (a qtt.function in the graph root region) to emitter
 * IR.  On success *out_function is owned by the caller and released with
 * ir_func_free. Generic Glyph verification and output IR verification are
 * mandatory inside the call. On failure *out_function is set to NULL and
 * `error` is populated when non-NULL.
 */
bool glyph_emit_lower(const GlyphGraph *graph,
                      const GlyphSchemaRegistry *registry,
                      GlyphNodeId function_node,
                      GlyphEmitConstantResolver resolve_constant,
                      void *constant_ctx,
                      GlyphEmitSymbolResolver resolve_symbol,
                      void *symbol_ctx,
                      GlyphEmitFunction **out_function,
                      GlyphEmitError *error);

/* Convenience entry over a sealed QttNativeArtifact produced by the native
 * bridge (uses artifact->graph / registry / function_node). */
/* The artifact overload additionally replays the sealed QTT dialect verifier
 * before runtime erasure. Link integration/glyph_emit_artifact.c and the QTT
 * native adapter when using this entry point. */
bool glyph_emit_lower_artifact(const GlyphQttNativeArtifact *artifact,
                               GlyphEmitConstantResolver resolve_constant,
                               void *constant_ctx,
                               GlyphEmitSymbolResolver resolve_symbol,
                               void *symbol_ctx,
                               GlyphEmitFunction **out_function,
                               GlyphEmitError *error);

#ifdef __cplusplus
}
#endif

#endif /* GLYPH_EMIT_H */
