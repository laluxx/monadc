#ifndef GLYPH_GLYPH_H
#define GLYPH_GLYPH_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/*
 * Glyph IR v0.7 — strict C11 typed hierarchical graph kernel public API.
 *
 * Handles, not pointers, are semantic identity. Builder objects are mutable;
 * sealed graphs and frozen schema registries are immutable by API contract.
 */

typedef uint32_t GlyphRegionId;
typedef uint32_t GlyphNodeId;
typedef uint32_t GlyphPortId;
typedef uint32_t GlyphEdgeId;
typedef uint32_t GlyphBoundaryBindingId;
typedef uint32_t GlyphExitId;
typedef uint32_t GlyphSchemaId;
typedef uint32_t GlyphProofId;
typedef uint32_t GlyphAttributeId;
typedef uint64_t GlyphTypeId;
typedef uint64_t GlyphRoleId;

#define GLYPH_INVALID_ID UINT32_MAX
#define GLYPH_TYPE_INVALID UINT64_MAX
#define GLYPH_SCHEMA_PORT_UNBOUNDED UINT32_MAX

#define GLYPH_REGION_INVALID ((GlyphRegionId)GLYPH_INVALID_ID)
#define GLYPH_NODE_INVALID ((GlyphNodeId)GLYPH_INVALID_ID)
#define GLYPH_PORT_INVALID ((GlyphPortId)GLYPH_INVALID_ID)
#define GLYPH_EDGE_INVALID ((GlyphEdgeId)GLYPH_INVALID_ID)
#define GLYPH_SCHEMA_INVALID ((GlyphSchemaId)GLYPH_INVALID_ID)
#define GLYPH_EXIT_INVALID ((GlyphExitId)GLYPH_INVALID_ID)

#define GLYPH_SHA256_SIZE 32u

typedef enum GlyphStatus {
    GLYPH_STATUS_OK = 0,
    GLYPH_STATUS_INVALID_ARGUMENT,
    GLYPH_STATUS_OUT_OF_MEMORY,
    GLYPH_STATUS_OVERFLOW,
    GLYPH_STATUS_FROZEN,
    GLYPH_STATUS_NOT_FROZEN,
    GLYPH_STATUS_NOT_FOUND,
    GLYPH_STATUS_RANGE,
    GLYPH_STATUS_SCHEMA_MISMATCH,
    GLYPH_STATUS_UNSUPPORTED,
    GLYPH_STATUS_VERIFY_FAILED
} GlyphStatus;

typedef enum GlyphPortSort {
    GLYPH_PORT_VALUE = 0,
    GLYPH_PORT_STATE,
    GLYPH_PORT_CAPABILITY,
    GLYPH_PORT_LOAN,
    GLYPH_PORT_EFFECT,
    GLYPH_PORT_RESUMPTION,
    GLYPH_PORT_PROOF
} GlyphPortSort;

typedef enum GlyphPolarity {
    GLYPH_PORT_IN = 0,
    GLYPH_PORT_OUT
} GlyphPolarity;

typedef enum GlyphMultiplicity {
    GLYPH_MULT_UNRESTRICTED = 0,
    GLYPH_MULT_AFFINE,
    GLYPH_MULT_LINEAR
} GlyphMultiplicity;

typedef enum GlyphPhase {
    GLYPH_PHASE_RUNTIME = 0,
    GLYPH_PHASE_ERASED
} GlyphPhase;

typedef enum GlyphOwnerKind {
    GLYPH_OWNER_NODE = 0,
    GLYPH_OWNER_REGION
} GlyphOwnerKind;

typedef enum GlyphBoundaryKind {
    GLYPH_BOUNDARY_NONE = 0,
    GLYPH_BOUNDARY_IMPORT,
    GLYPH_BOUNDARY_EXIT
} GlyphBoundaryKind;

typedef enum GlyphBindingKind {
    GLYPH_BIND_IMPORT = 0,
    GLYPH_BIND_EXPORT
} GlyphBindingKind;

typedef enum GlyphObjectKind {
    GLYPH_OBJECT_NONE = 0,
    GLYPH_OBJECT_GRAPH,
    GLYPH_OBJECT_REGION,
    GLYPH_OBJECT_NODE,
    GLYPH_OBJECT_PORT,
    GLYPH_OBJECT_EDGE,
    GLYPH_OBJECT_BOUNDARY_BINDING,
    GLYPH_OBJECT_EXIT,
    GLYPH_OBJECT_SCHEMA,
    GLYPH_OBJECT_PROOF,
    GLYPH_OBJECT_ATTRIBUTE
} GlyphObjectKind;

enum GlyphSchemaFlags {
    GLYPH_SCHEMA_NONE = 0u,
    GLYPH_SCHEMA_PURE = 1u << 0,
    GLYPH_SCHEMA_TOTAL = 1u << 1,
    GLYPH_SCHEMA_STRUCTURED = 1u << 2,
    GLYPH_SCHEMA_BRANCH = 1u << 3,
    GLYPH_SCHEMA_IDENTITY = 1u << 4,
    /* Every realized child region presents the same parent-port interface.
     * This is stronger than structural cardinality: for each child, the set
     * of (import/export, parent-port) bindings must be identical. It is the
     * generic kernel primitive used for branch joins and protocol alternatives. */
    GLYPH_SCHEMA_UNIFORM_CHILD_INTERFACE = 1u << 5
};

/*
 * Schema ports are constraints on operation instances, not concrete SSA values.
 * By default one declaration materializes exactly one port with an exact type.
 * Dynamic payload keeps sort/multiplicity/phase fixed while letting each node
 * instance choose its canonical type/authority identity. Variadic declarations
 * materialize an ordered port group with explicit cardinality bounds.
 */
enum GlyphSchemaChildRoleFlags {
    /* Default (zero flags): exactly one child region must realize the role. */
    GLYPH_CHILD_ROLE_NONE = 0u,
    GLYPH_CHILD_ROLE_OPTIONAL = 1u << 0,
    GLYPH_CHILD_ROLE_VARIADIC = 1u << 1
};

enum GlyphSchemaPortFlags {
    GLYPH_SCHEMA_PORT_NONE = 0u,
    GLYPH_SCHEMA_PORT_DYNAMIC_PAYLOAD = 1u << 0,
    GLYPH_SCHEMA_PORT_VARIADIC = 1u << 1
};

typedef struct GlyphPortType {
    GlyphPortSort sort;
    GlyphTypeId payload;
    GlyphMultiplicity multiplicity;
    GlyphPhase phase;
} GlyphPortType;

typedef struct GlyphSchemaPortDecl {
    const char *name;
    GlyphPolarity polarity;
    GlyphPortType type;
} GlyphSchemaPortDecl;

typedef struct GlyphSchemaPortGroupDecl {
    GlyphSchemaPortDecl port;
    uint32_t flags;
    /* Used only when GLYPH_SCHEMA_PORT_VARIADIC is set. */
    uint32_t min_count;
    uint32_t max_count;
} GlyphSchemaPortGroupDecl;

typedef struct GlyphNodePortGroup {
    const GlyphPortType *types;
    size_t count;
} GlyphNodePortGroup;

typedef struct GlyphSchemaChildRoleDecl {
    const char *name;
    GlyphRoleId role;
    uint32_t flags;
} GlyphSchemaChildRoleDecl;

typedef struct GlyphSchemaDesc {
    const char *name;
    uint32_t flags;
    const GlyphSchemaPortDecl *ports;
    size_t port_count;
    const GlyphSchemaChildRoleDecl *child_roles;
    size_t child_role_count;
} GlyphSchemaDesc;

typedef struct GlyphSchemaInstanceDesc {
    const char *name;
    uint32_t flags;
    const GlyphSchemaPortGroupDecl *ports;
    size_t port_count;
    const GlyphSchemaChildRoleDecl *child_roles;
    size_t child_role_count;
} GlyphSchemaInstanceDesc;

typedef struct GlyphPortDesc {
    GlyphOwnerKind owner_kind;
    uint32_t owner;
    GlyphRegionId region;
    GlyphPolarity polarity;
    GlyphPortType type;
    GlyphBoundaryKind boundary_kind;
    GlyphExitId exit_id;
    uint32_t ordinal;
    /* GLYPH_INVALID_ID for region-owned boundary ports. */
    uint32_t schema_port_ordinal;
    uint32_t schema_port_instance;
} GlyphPortDesc;

typedef struct GlyphNodeDesc {
    GlyphRegionId region;
    GlyphSchemaId schema;
    uint32_t first_port;
    uint32_t port_count;
} GlyphNodeDesc;

typedef struct GlyphEdgeDesc {
    GlyphRegionId region;
    GlyphPortId source;
    uint32_t target_count;
    GlyphRoleId role;
} GlyphEdgeDesc;

typedef struct GlyphBoundaryBindingDesc {
    GlyphBindingKind kind;
    GlyphNodeId parent_node;
    GlyphRegionId child_region;
    GlyphRoleId child_role;
    GlyphPortId parent_port;
    GlyphPortId child_port;
} GlyphBoundaryBindingDesc;

typedef struct GlyphExitDesc {
    GlyphRegionId region;
    GlyphRoleId role;
    uint32_t first_port;
    uint32_t port_count;
} GlyphExitDesc;

typedef struct GlyphAttributeDesc {
    GlyphNodeId node;
    uint64_t key;
    const void *data;
    size_t size;
} GlyphAttributeDesc;

typedef struct GlyphProofDesc {
    uint64_t kind;
    const void *data;
    size_t size;
} GlyphProofDesc;

typedef struct GlyphRegionDesc {
    uint32_t kind;
    GlyphRegionId parent;
    GlyphNodeId owner_node;
    GlyphRoleId owner_role;
} GlyphRegionDesc;

typedef struct GlyphSourceIdentity {
    uint64_t module_fingerprint;
    uint64_t typed_core_fingerprint;
    uint32_t source_begin;
    uint32_t source_end;
} GlyphSourceIdentity;

typedef struct GlyphSchemaRegistry GlyphSchemaRegistry;
typedef struct GlyphBuilder GlyphBuilder;
typedef struct GlyphGraph GlyphGraph;

/* -------------------------- Schema registry -------------------------- */

GlyphSchemaRegistry *glyph_schema_registry_create(void);
void glyph_schema_registry_destroy(GlyphSchemaRegistry *registry);

GlyphStatus glyph_schema_registry_add(GlyphSchemaRegistry *registry,
                                      const GlyphSchemaDesc *desc,
                                      GlyphSchemaId *out_schema);
GlyphStatus glyph_schema_registry_add_instance_schema(
    GlyphSchemaRegistry *registry,
    const GlyphSchemaInstanceDesc *desc,
    GlyphSchemaId *out_schema);
GlyphStatus glyph_schema_registry_freeze(GlyphSchemaRegistry *registry);
bool glyph_schema_registry_is_frozen(const GlyphSchemaRegistry *registry);
size_t glyph_schema_registry_count(const GlyphSchemaRegistry *registry);
const uint8_t *glyph_schema_registry_digest(const GlyphSchemaRegistry *registry);

GlyphStatus glyph_schema_registry_find(const GlyphSchemaRegistry *registry,
                                      const char *name,
                                      GlyphSchemaId *out_schema);
GlyphStatus glyph_schema_registry_find_port(const GlyphSchemaRegistry *registry,
                                           GlyphSchemaId schema,
                                           const char *port_name,
                                           uint32_t *out_ordinal);

const char *glyph_schema_registry_name(const GlyphSchemaRegistry *registry,
                                       GlyphSchemaId schema);
size_t glyph_schema_registry_port_group_count(const GlyphSchemaRegistry *registry,
                                              GlyphSchemaId schema);
GlyphStatus glyph_schema_registry_port_group(const GlyphSchemaRegistry *registry,
                                             GlyphSchemaId schema,
                                             uint32_t group_ordinal,
                                             GlyphSchemaPortGroupDecl *out_decl);

/* ----------------------------- Builder ------------------------------ */

GlyphBuilder *glyph_builder_create(const GlyphSchemaRegistry *registry);
void glyph_builder_destroy(GlyphBuilder *builder);

GlyphStatus glyph_builder_add_region(GlyphBuilder *builder,
                                     const GlyphRegionDesc *desc,
                                     GlyphRegionId *out_region);

GlyphStatus glyph_builder_add_node(GlyphBuilder *builder,
                                   GlyphRegionId region,
                                   GlyphSchemaId schema,
                                   GlyphNodeId *out_node);

/*
 * Materialize a schema instance with concrete per-port-group types. This is the
 * primary constructor for polymorphic/variadic operations. group_count must
 * equal the schema's declaration count; fixed groups contain exactly one type.
 */
GlyphStatus glyph_builder_add_node_instance(GlyphBuilder *builder,
                                            GlyphRegionId region,
                                            GlyphSchemaId schema,
                                            const GlyphNodePortGroup *groups,
                                            size_t group_count,
                                            GlyphNodeId *out_node);

GlyphStatus glyph_builder_node_port(const GlyphBuilder *builder,
                                    GlyphNodeId node,
                                    uint32_t schema_port_ordinal,
                                    GlyphPortId *out_port);

GlyphStatus glyph_builder_node_port_instance(const GlyphBuilder *builder,
                                             GlyphNodeId node,
                                             uint32_t schema_port_ordinal,
                                             uint32_t instance_index,
                                             GlyphPortId *out_port);

GlyphStatus glyph_builder_add_region_import(GlyphBuilder *builder,
                                            GlyphRegionId region,
                                            const GlyphPortType *type,
                                            GlyphPortId *out_port);

GlyphStatus glyph_builder_add_exit(GlyphBuilder *builder,
                                   GlyphRegionId region,
                                   GlyphRoleId role,
                                   GlyphExitId *out_exit);

GlyphStatus glyph_builder_add_exit_port(GlyphBuilder *builder,
                                        GlyphExitId exit_id,
                                        const GlyphPortType *type,
                                        GlyphPortId *out_port);

GlyphStatus glyph_builder_add_edge(GlyphBuilder *builder,
                                   GlyphRegionId region,
                                   GlyphPortId source,
                                   const GlyphPortId *targets,
                                   size_t target_count,
                                   GlyphRoleId role,
                                   GlyphEdgeId *out_edge);

GlyphStatus glyph_builder_add_boundary_binding(GlyphBuilder *builder,
                                               GlyphBindingKind kind,
                                               GlyphNodeId parent_node,
                                               GlyphRegionId child_region,
                                               GlyphRoleId child_role,
                                               GlyphPortId parent_port,
                                               GlyphPortId child_port,
                                               GlyphBoundaryBindingId *out_binding);

GlyphStatus glyph_builder_add_attribute(GlyphBuilder *builder,
                                        GlyphNodeId node,
                                        uint64_t key,
                                        const void *data,
                                        size_t size,
                                        GlyphAttributeId *out_attribute);

GlyphStatus glyph_builder_add_proof_object(GlyphBuilder *builder,
                                           uint64_t kind,
                                           const void *data,
                                           size_t size,
                                           GlyphProofId *out_proof);

GlyphStatus glyph_builder_set_source_identity(GlyphBuilder *builder,
                                              GlyphNodeId node,
                                              const GlyphSourceIdentity *identity);

/*
 * Seal consumes no caller-owned objects. On success it returns an immutable
 * graph snapshot. The builder remains valid and may be destroyed immediately.
 * Sealing does not imply verification; the trusted kernel is a separate step.
 */
GlyphStatus glyph_builder_seal(const GlyphBuilder *builder,
                               GlyphGraph **out_graph);

/* --------------------------- Sealed graph --------------------------- */

void glyph_graph_destroy(GlyphGraph *graph);

size_t glyph_graph_region_count(const GlyphGraph *graph);
size_t glyph_graph_node_count(const GlyphGraph *graph);
size_t glyph_graph_port_count(const GlyphGraph *graph);
size_t glyph_graph_edge_count(const GlyphGraph *graph);
size_t glyph_graph_binding_count(const GlyphGraph *graph);
size_t glyph_graph_exit_count(const GlyphGraph *graph);
size_t glyph_graph_attribute_count(const GlyphGraph *graph);
size_t glyph_graph_proof_count(const GlyphGraph *graph);

GlyphStatus glyph_graph_region(const GlyphGraph *graph, GlyphRegionId region,
                               GlyphRegionDesc *out_desc);
GlyphStatus glyph_graph_node(const GlyphGraph *graph, GlyphNodeId node,
                             GlyphNodeDesc *out_desc);
GlyphStatus glyph_graph_port(const GlyphGraph *graph, GlyphPortId port,
                             GlyphPortDesc *out_desc);
GlyphStatus glyph_graph_edge(const GlyphGraph *graph, GlyphEdgeId edge,
                             GlyphEdgeDesc *out_desc);
GlyphStatus glyph_graph_edge_target(const GlyphGraph *graph, GlyphEdgeId edge,
                                    uint32_t target_index, GlyphPortId *out_port);
GlyphStatus glyph_graph_binding(const GlyphGraph *graph,
                                GlyphBoundaryBindingId binding,
                                GlyphBoundaryBindingDesc *out_desc);
GlyphStatus glyph_graph_exit(const GlyphGraph *graph, GlyphExitId exit_id,
                             GlyphExitDesc *out_desc);
GlyphStatus glyph_graph_attribute(const GlyphGraph *graph,
                                  GlyphAttributeId attribute,
                                  GlyphAttributeDesc *out_desc);
GlyphStatus glyph_graph_proof(const GlyphGraph *graph, GlyphProofId proof,
                              GlyphProofDesc *out_desc);
bool glyph_graph_source_identity(const GlyphGraph *graph, GlyphNodeId node,
                                 GlyphSourceIdentity *out_identity);

/* SSA-style topology queries. These are derived from explicit edges and do not
 * trust the seal-time producer/consumer caches. */
GlyphStatus glyph_graph_input_def(const GlyphGraph *graph, GlyphPortId input,
                                  GlyphEdgeId *out_edge,
                                  GlyphPortId *out_source);
GlyphStatus glyph_graph_output_use_count(const GlyphGraph *graph,
                                         GlyphPortId output,
                                         size_t *out_count);
GlyphStatus glyph_graph_output_use(const GlyphGraph *graph,
                                   GlyphPortId output,
                                   size_t use_index,
                                   GlyphEdgeId *out_edge,
                                   GlyphPortId *out_target);

const uint8_t *glyph_graph_exact_hash(const GlyphGraph *graph);
const uint8_t *glyph_graph_schema_digest(const GlyphGraph *graph);

/* --------------------------- Trusted kernel ------------------------- */

typedef enum GlyphVerifyCode {
    GLYPH_VERIFY_OK = 0,
    GLYPH_VERIFY_ALLOCATION_FAILURE,
    GLYPH_VERIFY_SCHEMA_REGISTRY_NOT_FROZEN,
    GLYPH_VERIFY_SCHEMA_DIGEST_MISMATCH,
    GLYPH_VERIFY_HANDLE_RANGE,
    GLYPH_VERIFY_ROOT_REGION_COUNT,
    GLYPH_VERIFY_ROOT_HAS_PARENT,
    GLYPH_VERIFY_ROOT_HAS_OWNER,
    GLYPH_VERIFY_NONROOT_MISSING_PARENT,
    GLYPH_VERIFY_NONROOT_MISSING_OWNER,
    GLYPH_VERIFY_REGION_OWNER_MISMATCH,
    GLYPH_VERIFY_CHILD_ROLE_CARDINALITY,
    GLYPH_VERIFY_NODE_REGION_MISMATCH,
    GLYPH_VERIFY_NODE_SCHEMA_RANGE,
    GLYPH_VERIFY_NODE_PORT_COUNT,
    GLYPH_VERIFY_NODE_PORT_SCHEMA_MISMATCH,
    GLYPH_VERIFY_PORT_OWNER_RANGE,
    GLYPH_VERIFY_PORT_OWNER_REGION_MISMATCH,
    GLYPH_VERIFY_REGION_IMPORT_POLARITY,
    GLYPH_VERIFY_REGION_EXIT_POLARITY,
    GLYPH_VERIFY_EDGE_REGION_RANGE,
    GLYPH_VERIFY_EDGE_SOURCE_RANGE,
    GLYPH_VERIFY_EDGE_TARGET_RANGE,
    GLYPH_VERIFY_EDGE_SOURCE_POLARITY,
    GLYPH_VERIFY_EDGE_TARGET_POLARITY,
    GLYPH_VERIFY_EDGE_TYPE_MISMATCH,
    GLYPH_VERIFY_EDGE_CROSSES_REGION,
    GLYPH_VERIFY_INPUT_PRODUCER_COUNT,
    GLYPH_VERIFY_LINEAR_CONSUMER_COUNT,
    GLYPH_VERIFY_AFFINE_CONSUMER_COUNT,
    GLYPH_VERIFY_ERASURE_ESCAPE,
    GLYPH_VERIFY_EXIT_REGION_RANGE,
    GLYPH_VERIFY_EXIT_PORT_MISMATCH,
    GLYPH_VERIFY_BINDING_RANGE,
    GLYPH_VERIFY_BINDING_OWNER_MISMATCH,
    GLYPH_VERIFY_BINDING_ROLE_MISMATCH,
    GLYPH_VERIFY_BINDING_DIRECTION,
    GLYPH_VERIFY_BINDING_TYPE_MISMATCH,
    GLYPH_VERIFY_CHILD_INTERFACE_DUPLICATE,
    GLYPH_VERIFY_CHILD_INTERFACE_MISMATCH,
    GLYPH_VERIFY_INTERNAL_INCONSISTENCY
} GlyphVerifyCode;

typedef struct GlyphVerifyError {
    GlyphVerifyCode code;
    GlyphObjectKind object_kind;
    uint32_t object_id;
    GlyphObjectKind related_kind;
    uint32_t related_id;
    uint64_t expected;
    uint64_t actual;
} GlyphVerifyError;

bool glyph_verify(const GlyphGraph *graph,
                  const GlyphSchemaRegistry *registry,
                  GlyphVerifyError *error);

const char *glyph_verify_code_name(GlyphVerifyCode code);

/* Diagnostic formatting is intentionally outside the semantic decision path. */
size_t glyph_format_verify_error(const GlyphVerifyError *error,
                                 char *buffer,
                                 size_t buffer_size);

#ifdef __cplusplus
}
#endif

#endif /* GLYPH_GLYPH_H */
