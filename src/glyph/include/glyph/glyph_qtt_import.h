#ifndef GLYPH_QTT_IMPORT_H
#define GLYPH_QTT_IMPORT_H

#include "glyph/glyph.h"

#ifdef __cplusplus
extern "C" {
#endif

/*
 * QTT -> Glyph migration boundary.
 *
 * The real Monad QTT structs deliberately do not leak into the Glyph kernel.
 * A compiler-side adapter projects one QttSemanticFunction into this immutable,
 * read-only semantic view.  The importer remains untrusted; the sealed result is
 * accepted only after glyph_verify() succeeds.
 *
 * The adapter MUST account for every relevant QTT evidence object.  If it
 * encounters evidence that cannot be represented explicitly, it records an
 * unsupported item and the importer fails closed with UNSUPPORTED_IMPORT.
 */

typedef uint64_t GlyphQttId;
#define GLYPH_QTT_ID_INVALID UINT64_MAX

enum GlyphQttViewFlags {
    GLYPH_QTT_VIEW_COMPLETE = 1u << 0
};

typedef enum GlyphQttEndpointKind {
    GLYPH_QTT_ENDPOINT_NODE_PORT = 0,
    GLYPH_QTT_ENDPOINT_REGION_IMPORT,
    GLYPH_QTT_ENDPOINT_EXIT_PORT
} GlyphQttEndpointKind;

typedef struct GlyphQttEndpoint {
    GlyphQttEndpointKind kind;
    GlyphQttId object;
    /* Required only for NODE_PORT. Resolved against the frozen schema. */
    const char *port_name;
} GlyphQttEndpoint;

typedef struct GlyphQttRegionRecord {
    GlyphQttId id;
    uint32_t kind;
    GlyphQttId parent_region;
    GlyphQttId owner_node;
    GlyphRoleId owner_role;
} GlyphQttRegionRecord;

typedef struct GlyphQttNodeRecord {
    GlyphQttId id;
    GlyphQttId region;
    const char *schema_name;
    bool has_source_identity;
    GlyphSourceIdentity source_identity;
} GlyphQttNodeRecord;

typedef struct GlyphQttRegionImportRecord {
    GlyphQttId id;
    GlyphQttId region;
    GlyphPortType type;
} GlyphQttRegionImportRecord;

typedef struct GlyphQttExitRecord {
    GlyphQttId id;
    GlyphQttId region;
    GlyphRoleId role;
} GlyphQttExitRecord;

typedef struct GlyphQttExitPortRecord {
    GlyphQttId id;
    GlyphQttId exit_id;
    GlyphPortType type;
} GlyphQttExitPortRecord;

typedef struct GlyphQttEdgeRecord {
    GlyphQttId id;
    GlyphQttId region;
    GlyphQttEndpoint source;
    const GlyphQttEndpoint *targets;
    size_t target_count;
    GlyphRoleId role;
} GlyphQttEdgeRecord;

typedef struct GlyphQttBindingRecord {
    GlyphQttId id;
    GlyphBindingKind kind;
    GlyphQttId parent_node;
    GlyphQttId child_region;
    GlyphRoleId child_role;
    GlyphQttEndpoint parent_port;
    GlyphQttEndpoint child_port;
} GlyphQttBindingRecord;

typedef struct GlyphQttFacetRecord {
    GlyphQttId id;
    GlyphQttId node;
    uint64_t key;
    const void *data;
    size_t size;
} GlyphQttFacetRecord;

typedef struct GlyphQttProofRecord {
    GlyphQttId id;
    uint64_t kind;
    const void *data;
    size_t size;
    /* Optional attachment as a proof-facet reference on a node. */
    GlyphQttId subject_node;
    uint64_t facet_key;
} GlyphQttProofRecord;

typedef struct GlyphQttUnsupportedRecord {
    GlyphQttId id;
    uint64_t kind;
} GlyphQttUnsupportedRecord;

typedef struct GlyphQttFunctionView {
    GlyphQttId function_id;
    uint32_t flags;

    const GlyphQttRegionRecord *regions;
    size_t region_count;
    const GlyphQttNodeRecord *nodes;
    size_t node_count;
    const GlyphQttRegionImportRecord *region_imports;
    size_t region_import_count;
    const GlyphQttExitRecord *exits;
    size_t exit_count;
    const GlyphQttExitPortRecord *exit_ports;
    size_t exit_port_count;
    const GlyphQttEdgeRecord *edges;
    size_t edge_count;
    const GlyphQttBindingRecord *bindings;
    size_t binding_count;
    const GlyphQttFacetRecord *facets;
    size_t facet_count;
    const GlyphQttProofRecord *proofs;
    size_t proof_count;

    const GlyphQttUnsupportedRecord *unsupported;
    size_t unsupported_count;
} GlyphQttFunctionView;

typedef enum GlyphQttSourceKind {
    GLYPH_QTT_SOURCE_FUNCTION = 0,
    GLYPH_QTT_SOURCE_REGION,
    GLYPH_QTT_SOURCE_NODE,
    GLYPH_QTT_SOURCE_REGION_IMPORT,
    GLYPH_QTT_SOURCE_EXIT,
    GLYPH_QTT_SOURCE_EXIT_PORT,
    GLYPH_QTT_SOURCE_EDGE,
    GLYPH_QTT_SOURCE_BINDING,
    GLYPH_QTT_SOURCE_FACET,
    GLYPH_QTT_SOURCE_PROOF,
    GLYPH_QTT_SOURCE_UNSUPPORTED
} GlyphQttSourceKind;

typedef enum GlyphQttImportCode {
    GLYPH_QTT_IMPORT_OK = 0,
    GLYPH_QTT_IMPORT_INVALID_ARGUMENT,
    GLYPH_QTT_IMPORT_INCOMPLETE_VIEW,
    GLYPH_QTT_IMPORT_UNSUPPORTED_IMPORT,
    GLYPH_QTT_IMPORT_DUPLICATE_SOURCE_ID,
    GLYPH_QTT_IMPORT_MISSING_SOURCE_REFERENCE,
    GLYPH_QTT_IMPORT_DEPENDENCY_CYCLE,
    GLYPH_QTT_IMPORT_UNKNOWN_SCHEMA,
    GLYPH_QTT_IMPORT_UNKNOWN_SCHEMA_PORT,
    GLYPH_QTT_IMPORT_ALLOCATION_FAILURE,
    GLYPH_QTT_IMPORT_BUILDER_FAILURE,
    GLYPH_QTT_IMPORT_VERIFY_FAILURE
} GlyphQttImportCode;

typedef struct GlyphQttImportError {
    GlyphQttImportCode code;
    GlyphQttSourceKind source_kind;
    GlyphQttId source_id;
    GlyphStatus glyph_status;
    GlyphVerifyError verify_error;
} GlyphQttImportError;

typedef struct GlyphQttCorrespondence GlyphQttCorrespondence;

/*
 * Import, seal, and verify one semantic function.  On success ownership of the
 * graph and correspondence table is transferred to the caller.  On failure no
 * partially accepted graph escapes.
 */
bool glyph_qtt_import_function(const GlyphSchemaRegistry *registry,
                               const GlyphQttFunctionView *view,
                               GlyphGraph **out_graph,
                               GlyphQttCorrespondence **out_correspondence,
                               GlyphQttImportError *error);

void glyph_qtt_correspondence_destroy(GlyphQttCorrespondence *correspondence);
size_t glyph_qtt_correspondence_count(const GlyphQttCorrespondence *correspondence);

bool glyph_qtt_correspondence_lookup(const GlyphQttCorrespondence *correspondence,
                                     GlyphQttSourceKind source_kind,
                                     GlyphQttId source_id,
                                     GlyphObjectKind *out_kind,
                                     uint32_t *out_id);

const char *glyph_qtt_import_code_name(GlyphQttImportCode code);
size_t glyph_format_qtt_import_error(const GlyphQttImportError *error,
                                     char *buffer,
                                     size_t buffer_size);

#ifdef __cplusplus
}
#endif

#endif /* GLYPH_QTT_IMPORT_H */
