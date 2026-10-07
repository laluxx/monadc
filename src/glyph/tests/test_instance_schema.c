#include "glyph/glyph.h"
#include "glyph_internal.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(e) do { if (!(e)) { fprintf(stderr,"FAIL %s:%d: %s\n",__FILE__,__LINE__,#e); exit(1); } } while (0)

static GlyphPortType value(uint64_t type) {
    return (GlyphPortType){GLYPH_PORT_VALUE, type, GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME};
}

static void test_polymorphic_variadic_instance(void) {
    GlyphSchemaRegistry *r = glyph_schema_registry_create();
    CHECK(r);
    GlyphSchemaPortGroupDecl ports[] = {
        { .port = {"operand", GLYPH_PORT_IN, {GLYPH_PORT_VALUE, GLYPH_TYPE_INVALID, GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}},
          .flags = GLYPH_SCHEMA_PORT_DYNAMIC_PAYLOAD | GLYPH_SCHEMA_PORT_VARIADIC,
          .min_count = 1, .max_count = GLYPH_SCHEMA_PORT_UNBOUNDED },
        { .port = {"result", GLYPH_PORT_OUT, {GLYPH_PORT_VALUE, GLYPH_TYPE_INVALID, GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}},
          .flags = GLYPH_SCHEMA_PORT_DYNAMIC_PAYLOAD },
    };
    GlyphSchemaInstanceDesc sd = {"test.poly", GLYPH_SCHEMA_PURE, ports, 2, NULL, 0};
    GlyphSchemaId schema;
    CHECK(glyph_schema_registry_add_instance_schema(r, &sd, &schema) == GLYPH_STATUS_OK);
    CHECK(glyph_schema_registry_freeze(r) == GLYPH_STATUS_OK);
    CHECK(glyph_schema_registry_port_group_count(r, schema) == 2);
    GlyphSchemaPortGroupDecl query;
    CHECK(glyph_schema_registry_port_group(r, schema, 0, &query) == GLYPH_STATUS_OK);
    CHECK((query.flags & GLYPH_SCHEMA_PORT_VARIADIC) != 0);
    CHECK(query.min_count == 1 && query.max_count == GLYPH_SCHEMA_PORT_UNBOUNDED);

    GlyphBuilder *b = glyph_builder_create(r); CHECK(b);
    GlyphRegionId root;
    GlyphRegionDesc rd = {1, GLYPH_REGION_INVALID, GLYPH_NODE_INVALID, 0};
    CHECK(glyph_builder_add_region(b, &rd, &root) == GLYPH_STATUS_OK);
    GlyphPortType operands[] = {value(10), value(20), value(30)};
    GlyphPortType result = value(40);
    GlyphNodePortGroup groups[] = {{operands, 3}, {&result, 1}};
    GlyphNodeId node;
    CHECK(glyph_builder_add_node_instance(b, root, schema, groups, 2, &node) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b, root, schema, &node) == GLYPH_STATUS_UNSUPPORTED);
    GlyphPortId p0, p2, pr;
    CHECK(glyph_builder_node_port_instance(b, 0, 0, 0, &p0) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port_instance(b, 0, 0, 2, &p2) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port_instance(b, 0, 1, 0, &pr) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b, 0, 0, &p0) == GLYPH_STATUS_UNSUPPORTED);

    /* Inputs still need producers. Create exact-typed source schemas dynamically. */
    GlyphGraph *g = NULL;
    /* We intentionally cannot seal a valid isolated input node; this checks the
       materialized shape through the immutable read API after sealing, while
       verifier failure confirms producer completeness remains independent. */
    CHECK(glyph_builder_seal(b, &g) == GLYPH_STATUS_OK);
    GlyphNodeDesc nd;
    CHECK(glyph_graph_node(g, 0, &nd) == GLYPH_STATUS_OK);
    CHECK(nd.port_count == 4);
    GlyphPortDesc pd;
    CHECK(glyph_graph_port(g, p2, &pd) == GLYPH_STATUS_OK);
    CHECK(pd.schema_port_ordinal == 0 && pd.schema_port_instance == 2);
    CHECK(pd.type.payload == 30);
    CHECK(glyph_graph_port(g, pr, &pd) == GLYPH_STATUS_OK);
    CHECK(pd.schema_port_ordinal == 1 && pd.schema_port_instance == 0);
    CHECK(pd.type.payload == 40);
    GlyphVerifyError err;
    CHECK(!glyph_verify(g, r, &err));
    CHECK(err.code == GLYPH_VERIFY_INPUT_PRODUCER_COUNT);
    glyph_graph_destroy(g);
    glyph_builder_destroy(b);
    glyph_schema_registry_destroy(r);
}

static void test_verifier_rechecks_group_shape(void) {
    GlyphSchemaRegistry *r = glyph_schema_registry_create(); CHECK(r);
    GlyphSchemaPortGroupDecl port = {
        .port = {"result", GLYPH_PORT_OUT, {GLYPH_PORT_VALUE, GLYPH_TYPE_INVALID, GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}},
        .flags = GLYPH_SCHEMA_PORT_DYNAMIC_PAYLOAD | GLYPH_SCHEMA_PORT_VARIADIC,
        .min_count = 2, .max_count = 3,
    };
    GlyphSchemaInstanceDesc sd = {"test.outputs", GLYPH_SCHEMA_PURE, &port, 1, NULL, 0};
    GlyphSchemaId schema;
    CHECK(glyph_schema_registry_add_instance_schema(r, &sd, &schema) == GLYPH_STATUS_OK);
    CHECK(glyph_schema_registry_freeze(r) == GLYPH_STATUS_OK);
    GlyphBuilder *b = glyph_builder_create(r); CHECK(b);
    GlyphRegionDesc rd = {1, GLYPH_REGION_INVALID, GLYPH_NODE_INVALID, 0};
    GlyphRegionId root; CHECK(glyph_builder_add_region(b,&rd,&root)==GLYPH_STATUS_OK);
    GlyphPortType outs[] = {value(1), value(2)};
    GlyphNodePortGroup group = {outs, 2};
    GlyphNodeId n; CHECK(glyph_builder_add_node_instance(b,root,schema,&group,1,&n)==GLYPH_STATUS_OK);
    GlyphGraph *g; CHECK(glyph_builder_seal(b,&g)==GLYPH_STATUS_OK);
    GlyphVerifyError err; CHECK(glyph_verify(g,r,&err));
    g->ports[g->nodes[n].first_port + 1].schema_port_instance = 7;
    CHECK(!glyph_verify(g,r,&err));
    CHECK(err.code == GLYPH_VERIFY_NODE_PORT_SCHEMA_MISMATCH);
    glyph_graph_destroy(g); glyph_builder_destroy(b); glyph_schema_registry_destroy(r);
}

int main(void) {
    test_polymorphic_variadic_instance();
    test_verifier_rechecks_group_shape();
    puts("test_instance_schema: ok");
    return 0;
}
