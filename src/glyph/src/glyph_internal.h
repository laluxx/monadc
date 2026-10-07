#ifndef GLYPH_INTERNAL_H
#define GLYPH_INTERNAL_H

#include "glyph/glyph.h"

#include <limits.h>
#include <stdlib.h>
#include <string.h>

#define GLYPH_ARRAY_LEN(a) (sizeof(a) / sizeof((a)[0]))

/* Internal ownership records are POD so they can be hashed deterministically. */
typedef struct GlyphSchemaPortOwned {
    char *name;
    GlyphPolarity polarity;
    GlyphPortType type;
    uint32_t flags;
    uint32_t min_count;
    uint32_t max_count;
} GlyphSchemaPortOwned;

typedef struct GlyphSchemaChildRoleOwned {
    char *name;
    GlyphRoleId role;
    uint32_t flags;
} GlyphSchemaChildRoleOwned;

typedef struct GlyphSchemaOwned {
    char *name;
    uint32_t flags;
    GlyphSchemaPortOwned *ports;
    uint32_t port_count;
    GlyphSchemaChildRoleOwned *child_roles;
    uint32_t child_role_count;
} GlyphSchemaOwned;

struct GlyphSchemaRegistry {
    GlyphSchemaOwned *schemas;
    uint32_t count;
    uint32_t capacity;
    bool frozen;
    uint8_t digest[GLYPH_SHA256_SIZE];
};

typedef struct GlyphRegion {
    uint32_t kind;
    GlyphRegionId parent;
    GlyphNodeId owner_node;
    GlyphRoleId owner_role;
} GlyphRegion;

typedef struct GlyphNode {
    GlyphRegionId region;
    GlyphSchemaId schema;
    uint32_t first_port;
    uint32_t port_count;
} GlyphNode;

typedef struct GlyphPort {
    GlyphOwnerKind owner_kind;
    uint32_t owner;
    GlyphRegionId region;
    GlyphPolarity polarity;
    GlyphPortType type;
    GlyphBoundaryKind boundary_kind;
    GlyphExitId exit_id;
    uint32_t ordinal;
    uint32_t schema_port_ordinal;
    uint32_t schema_port_instance;
} GlyphPort;

typedef struct GlyphEdge {
    GlyphRegionId region;
    GlyphPortId source;
    uint32_t first_target;
    uint32_t target_count;
    GlyphRoleId role;
} GlyphEdge;

typedef struct GlyphBoundaryBinding {
    GlyphBindingKind kind;
    GlyphNodeId parent_node;
    GlyphRegionId child_region;
    GlyphRoleId child_role;
    GlyphPortId parent_port;
    GlyphPortId child_port;
} GlyphBoundaryBinding;

typedef struct GlyphExit {
    GlyphRegionId region;
    GlyphRoleId role;
    uint32_t first_port;
    uint32_t port_count;
} GlyphExit;

typedef struct GlyphAttribute {
    GlyphNodeId node;
    uint64_t key;
    uint32_t data_offset;
    uint32_t data_size;
} GlyphAttribute;

typedef struct GlyphProofObject {
    uint64_t kind;
    uint32_t data_offset;
    uint32_t data_size;
} GlyphProofObject;

typedef struct GlyphSourceIdentitySlot {
    bool present;
    GlyphSourceIdentity value;
} GlyphSourceIdentitySlot;

struct GlyphBuilder {
    const GlyphSchemaRegistry *registry;

    GlyphRegion *regions;
    uint32_t region_count;
    uint32_t region_capacity;

    GlyphNode *nodes;
    uint32_t node_count;
    uint32_t node_capacity;

    GlyphPort *ports;
    uint32_t port_count;
    uint32_t port_capacity;

    GlyphEdge *edges;
    uint32_t edge_count;
    uint32_t edge_capacity;

    GlyphPortId *edge_targets;
    uint32_t edge_target_count;
    uint32_t edge_target_capacity;

    GlyphBoundaryBinding *bindings;
    uint32_t binding_count;
    uint32_t binding_capacity;

    GlyphExit *exits;
    uint32_t exit_count;
    uint32_t exit_capacity;

    GlyphAttribute *attributes;
    uint32_t attribute_count;
    uint32_t attribute_capacity;

    GlyphProofObject *proofs;
    uint32_t proof_count;
    uint32_t proof_capacity;

    uint8_t *blob;
    uint32_t blob_size;
    uint32_t blob_capacity;

    GlyphSourceIdentitySlot *sources;
    uint32_t source_capacity;
};

struct GlyphGraph {
    GlyphRegion *regions;
    uint32_t region_count;

    GlyphNode *nodes;
    uint32_t node_count;

    GlyphPort *ports;
    uint32_t port_count;

    GlyphEdge *edges;
    uint32_t edge_count;

    GlyphPortId *edge_targets;
    uint32_t edge_target_count;

    GlyphBoundaryBinding *bindings;
    uint32_t binding_count;

    GlyphExit *exits;
    uint32_t exit_count;

    GlyphAttribute *attributes;
    uint32_t attribute_count;

    GlyphProofObject *proofs;
    uint32_t proof_count;

    uint8_t *blob;
    uint32_t blob_size;

    GlyphSourceIdentitySlot *sources;

    /* Cached adjacency / ownership indexes produced at seal time. */
    uint32_t *port_producer_count;
    uint32_t *port_consumer_count;

    uint32_t *region_node_offsets;
    GlyphNodeId *region_node_ids;
    uint32_t *region_port_offsets;
    GlyphPortId *region_port_ids;
    uint32_t *region_edge_offsets;
    GlyphEdgeId *region_edge_ids;

    uint8_t schema_digest[GLYPH_SHA256_SIZE];
    uint8_t exact_hash[GLYPH_SHA256_SIZE];
};

bool glyph_checked_add_size(size_t a, size_t b, size_t *out);
bool glyph_checked_mul_size(size_t a, size_t b, size_t *out);
GlyphStatus glyph_grow_array(void **ptr,
                             uint32_t *capacity,
                             uint32_t needed,
                             size_t elem_size);
char *glyph_strdup_owned(const char *s);

bool glyph_port_type_equal(const GlyphPortType *a, const GlyphPortType *b);
bool glyph_schema_port_accepts(const GlyphSchemaPortOwned *decl,
                               const GlyphPortType *actual);
uint32_t glyph_schema_port_min_count(const GlyphSchemaPortOwned *decl);
uint32_t glyph_schema_port_max_count(const GlyphSchemaPortOwned *decl);

const GlyphSchemaOwned *glyph_schema_lookup(const GlyphSchemaRegistry *registry,
                                            GlyphSchemaId id);

GlyphStatus glyph_build_indexes(GlyphGraph *graph);
void glyph_compute_exact_hash(GlyphGraph *graph);
void glyph_compute_registry_digest(GlyphSchemaRegistry *registry);

#endif /* GLYPH_INTERNAL_H */
