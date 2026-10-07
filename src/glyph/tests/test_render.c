#include "glyph/glyph_render.h"
#include "glyph_internal.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr, "CHECK failed: %s (%s:%d)\n", #x, __FILE__, __LINE__); \
    exit(1); \
} } while (0)

#define TYPE_VALUE UINT64_C(9001)

typedef struct Buffer {
    char *data;
    size_t size;
    size_t capacity;
} Buffer;

static GlyphStatus buffer_write(void *context, const char *bytes, size_t size) {
    Buffer *b = (Buffer *)context;
    size_t needed;
    size_t cap;
    char *next;
    if (!b || (!bytes && size != 0u))
        return GLYPH_STATUS_INVALID_ARGUMENT;
    if (b->size > SIZE_MAX - size - 1u)
        return GLYPH_STATUS_OVERFLOW;
    needed = b->size + size + 1u;
    if (needed > b->capacity) {
        cap = b->capacity ? b->capacity : 128u;
        while (cap < needed) {
            if (cap > SIZE_MAX / 2u)
                return GLYPH_STATUS_OVERFLOW;
            cap *= 2u;
        }
        next = (char *)realloc(b->data, cap);
        if (!next)
            return GLYPH_STATUS_OUT_OF_MEMORY;
        b->data = next;
        b->capacity = cap;
    }
    if (size)
        memcpy(b->data + b->size, bytes, size);
    b->size += size;
    b->data[b->size] = '\0';
    return GLYPH_STATUS_OK;
}

static GlyphStatus failing_write(void *context, const char *bytes, size_t size) {
    (void)context;
    (void)bytes;
    (void)size;
    return GLYPH_STATUS_OUT_OF_MEMORY;
}

typedef struct RenderFixture {
    GlyphSchemaRegistry *registry;
    GlyphGraph *graph;
} RenderFixture;

static RenderFixture make_fixture(void) {
    RenderFixture f;
    GlyphSchemaPortDecl source_ports[] = {
        {"value", GLYPH_PORT_OUT,
         {GLYPH_PORT_VALUE, TYPE_VALUE, GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}}
    };
    GlyphSchemaPortDecl sink_ports[] = {
        {"input", GLYPH_PORT_IN,
         {GLYPH_PORT_VALUE, TYPE_VALUE, GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}}
    };
    GlyphSchemaDesc source_desc = {"const.value", GLYPH_SCHEMA_PURE,
                                    source_ports, 1u, NULL, 0u};
    GlyphSchemaDesc sink_desc = {"sink", 0u, sink_ports, 1u, NULL, 0u};
    GlyphSchemaId source_schema, sink_schema;
    GlyphBuilder *b;
    GlyphRegionDesc root_desc = {1u, GLYPH_REGION_INVALID, GLYPH_NODE_INVALID, 0u};
    GlyphRegionId root;
    GlyphNodeId source, sink;
    GlyphPortId source_port, sink_port;
    GlyphEdgeId edge;
    GlyphPortId targets[1];
    GlyphVerifyError err;

    memset(&f, 0, sizeof(f));
    f.registry = glyph_schema_registry_create();
    CHECK(f.registry);
    CHECK(glyph_schema_registry_add(f.registry, &source_desc, &source_schema) == GLYPH_STATUS_OK);
    CHECK(glyph_schema_registry_add(f.registry, &sink_desc, &sink_schema) == GLYPH_STATUS_OK);
    CHECK(glyph_schema_registry_freeze(f.registry) == GLYPH_STATUS_OK);
    b = glyph_builder_create(f.registry);
    CHECK(b);
    CHECK(glyph_builder_add_region(b, &root_desc, &root) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b, root, source_schema, &source) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b, root, sink_schema, &sink) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b, source, 0u, &source_port) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b, sink, 0u, &sink_port) == GLYPH_STATUS_OK);
    targets[0] = sink_port;
    CHECK(glyph_builder_add_edge(b, root, source_port, targets, 1u, 0u, &edge) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_seal(b, &f.graph) == GLYPH_STATUS_OK);
    glyph_builder_destroy(b);
    CHECK(glyph_verify(f.graph, f.registry, &err));
    return f;
}

static void destroy_fixture(RenderFixture *f) {
    glyph_graph_destroy(f->graph);
    glyph_schema_registry_destroy(f->registry);
    memset(f, 0, sizeof(*f));
}

static void test_text_is_deterministic(void) {
    RenderFixture f = make_fixture();
    Buffer a = {0}, b = {0};
    GlyphRenderWriter wa = {&a, buffer_write};
    GlyphRenderWriter wb = {&b, buffer_write};
    GlyphVerifyError err;
    CHECK(glyph_render_text(f.graph, f.registry, &wa, &err) == GLYPH_STATUS_OK);
    CHECK(glyph_render_text(f.graph, f.registry, &wb, &err) == GLYPH_STATUS_OK);
    CHECK(a.size == b.size);
    CHECK(memcmp(a.data, b.data, a.size) == 0);
    CHECK(strstr(a.data, "glyph-v0.5 exact=") != NULL);
    CHECK(strstr(a.data, "node n0 schema=const.value") != NULL);
    CHECK(strstr(a.data, "edge e0") != NULL);
    free(a.data);
    free(b.data);
    destroy_fixture(&f);
}

static void test_dot_is_topology_derived(void) {
    RenderFixture f = make_fixture();
    Buffer b = {0};
    GlyphRenderWriter w = {&b, buffer_write};
    GlyphVerifyError err;
    CHECK(glyph_render_dot(f.graph, f.registry, &w, &err) == GLYPH_STATUS_OK);
    CHECK(strstr(b.data, "digraph Glyph") != NULL);
    CHECK(strstr(b.data, "const.value") != NULL);
    CHECK(strstr(b.data, "n0 -> n1") != NULL);
    CHECK(strstr(b.data, "value -> input") != NULL);
    free(b.data);
    destroy_fixture(&f);
}

static void test_invalid_graph_is_not_rendered(void) {
    RenderFixture f = make_fixture();
    Buffer b = {0};
    GlyphRenderWriter w = {&b, buffer_write};
    GlyphVerifyError err;
    f.graph->edges[0].region = 999u;
    CHECK(glyph_render_text(f.graph, f.registry, &w, &err) == GLYPH_STATUS_VERIFY_FAILED);
    CHECK(err.code == GLYPH_VERIFY_EDGE_REGION_RANGE);
    CHECK(b.size == 0u);
    free(b.data);
    destroy_fixture(&f);
}

static void test_writer_failure_propagates(void) {
    RenderFixture f = make_fixture();
    GlyphRenderWriter w = {NULL, failing_write};
    GlyphVerifyError err;
    CHECK(glyph_render_text(f.graph, f.registry, &w, &err) == GLYPH_STATUS_OUT_OF_MEMORY);
    destroy_fixture(&f);
}


static void test_cache_corruption_does_not_change_text(void) {
    RenderFixture f = make_fixture();
    Buffer before = {0}, after = {0};
    GlyphRenderWriter wb = {&before, buffer_write};
    GlyphRenderWriter wa = {&after, buffer_write};
    GlyphVerifyError err;
    CHECK(glyph_render_text(f.graph, f.registry, &wb, &err) == GLYPH_STATUS_OK);
    if (f.graph->port_count) {
        for (uint32_t i = 0; i < f.graph->port_count; ++i) {
            f.graph->port_producer_count[i] = UINT32_MAX;
            f.graph->port_consumer_count[i] = UINT32_MAX;
        }
    }
    if (f.graph->region_count) {
        for (uint32_t i = 0; i <= f.graph->region_count; ++i) {
            f.graph->region_node_offsets[i] = 0u;
            f.graph->region_port_offsets[i] = 0u;
            f.graph->region_edge_offsets[i] = 0u;
        }
    }
    CHECK(glyph_render_text(f.graph, f.registry, &wa, &err) == GLYPH_STATUS_OK);
    CHECK(before.size == after.size);
    CHECK(memcmp(before.data, after.data, before.size) == 0);
    free(before.data);
    free(after.data);
    destroy_fixture(&f);
}
int main(void) {
    puts("test_text_is_deterministic"); test_text_is_deterministic();
    puts("test_dot_is_topology_derived"); test_dot_is_topology_derived();
    puts("test_invalid_graph_is_not_rendered"); test_invalid_graph_is_not_rendered();
    puts("test_writer_failure_propagates"); test_writer_failure_propagates();
    puts("test_cache_corruption_does_not_change_text");
    test_cache_corruption_does_not_change_text();
    puts("Glyph v0.7 renderer: all tests passed");
    return 0;
}
