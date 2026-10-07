#include "glyph/glyph_qtt_import.h"
#include "glyph_internal.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(x) do { if (!(x)) { \
    fprintf(stderr, "CHECK failed: %s (%s:%d)\n", #x, __FILE__, __LINE__); \
    exit(1); \
} } while (0)

#define TYPE_VALUE UINT64_C(100)
#define ROLE_BODY UINT64_C(77)
#define ROLE_NORMAL UINT64_C(88)
#define FACET_KEY UINT64_C(0x1001)
#define PROOF_KEY UINT64_C(0x1002)

static GlyphSchemaRegistry *make_registry(void) {
    GlyphSchemaRegistry *r = glyph_schema_registry_create();
    GlyphSchemaId ignored;
    GlyphSchemaPortDecl source_ports[] = {
        {"value", GLYPH_PORT_OUT,
         {GLYPH_PORT_VALUE, TYPE_VALUE, GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}}
    };
    GlyphSchemaPortDecl structured_ports[] = {
        {"input", GLYPH_PORT_IN,
         {GLYPH_PORT_VALUE, TYPE_VALUE, GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}},
        {"result", GLYPH_PORT_OUT,
         {GLYPH_PORT_VALUE, TYPE_VALUE, GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}}
    };
    GlyphSchemaChildRoleDecl body_role[] = {
        {"body", ROLE_BODY, 0u}
    };
    GlyphSchemaPortDecl identity_ports[] = {
        {"input", GLYPH_PORT_IN,
         {GLYPH_PORT_VALUE, TYPE_VALUE, GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}},
        {"result", GLYPH_PORT_OUT,
         {GLYPH_PORT_VALUE, TYPE_VALUE, GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}}
    };
    GlyphSchemaPortDecl sink_ports[] = {
        {"input", GLYPH_PORT_IN,
         {GLYPH_PORT_VALUE, TYPE_VALUE, GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}}
    };
    GlyphSchemaDesc d;
    CHECK(r);

    d = (GlyphSchemaDesc){"const.value", GLYPH_SCHEMA_PURE | GLYPH_SCHEMA_TOTAL,
                          source_ports, 1u, NULL, 0u};
    CHECK(glyph_schema_registry_add(r, &d, &ignored) == GLYPH_STATUS_OK);
    d = (GlyphSchemaDesc){"structured.identity", GLYPH_SCHEMA_STRUCTURED,
                          structured_ports, 2u, body_role, 1u};
    CHECK(glyph_schema_registry_add(r, &d, &ignored) == GLYPH_STATUS_OK);
    d = (GlyphSchemaDesc){"pure.identity", GLYPH_SCHEMA_PURE | GLYPH_SCHEMA_IDENTITY,
                          identity_ports, 2u, NULL, 0u};
    CHECK(glyph_schema_registry_add(r, &d, &ignored) == GLYPH_STATUS_OK);
    d = (GlyphSchemaDesc){"sink", 0u, sink_ports, 1u, NULL, 0u};
    CHECK(glyph_schema_registry_add(r, &d, &ignored) == GLYPH_STATUS_OK);
    CHECK(glyph_schema_registry_freeze(r) == GLYPH_STATUS_OK);
    return r;
}

typedef struct FixtureView {
    GlyphQttRegionRecord regions[2];
    GlyphQttNodeRecord nodes[4];
    GlyphQttRegionImportRecord imports[1];
    GlyphQttExitRecord exits[1];
    GlyphQttExitPortRecord exit_ports[1];
    GlyphQttEndpoint targets[4][1];
    GlyphQttEdgeRecord edges[4];
    GlyphQttBindingRecord bindings[2];
    GlyphQttFacetRecord facets[1];
    GlyphQttProofRecord proofs[1];
    uint64_t facet_payload;
    uint64_t proof_payload;
    GlyphQttFunctionView view;
} FixtureView;

static GlyphQttEndpoint node_port(GlyphQttId node, const char *name) {
    GlyphQttEndpoint ep;
    ep.kind = GLYPH_QTT_ENDPOINT_NODE_PORT;
    ep.object = node;
    ep.port_name = name;
    return ep;
}

static GlyphQttEndpoint region_import(GlyphQttId id) {
    GlyphQttEndpoint ep;
    ep.kind = GLYPH_QTT_ENDPOINT_REGION_IMPORT;
    ep.object = id;
    ep.port_name = NULL;
    return ep;
}

static GlyphQttEndpoint exit_port(GlyphQttId id) {
    GlyphQttEndpoint ep;
    ep.kind = GLYPH_QTT_ENDPOINT_EXIT_PORT;
    ep.object = id;
    ep.port_name = NULL;
    return ep;
}

static void make_view(FixtureView *fp) {
    FixtureView *f = fp;
    GlyphPortType value_type = {
        GLYPH_PORT_VALUE, TYPE_VALUE, GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME
    };
    memset(f, 0, sizeof(*f));

    /* Deliberately child-first to ensure source ordering is not semantic. */
    f->regions[0] = (GlyphQttRegionRecord){11u, 2u, 10u, 101u, ROLE_BODY};
    f->regions[1] = (GlyphQttRegionRecord){10u, 1u,
                                         GLYPH_QTT_ID_INVALID,
                                         GLYPH_QTT_ID_INVALID, 0u};

    f->nodes[0] = (GlyphQttNodeRecord){102u, 11u, "pure.identity", true,
                                     {1u, 102u, 20u, 30u}};
    f->nodes[1] = (GlyphQttNodeRecord){101u, 10u, "structured.identity", true,
                                     {1u, 101u, 10u, 20u}};
    f->nodes[2] = (GlyphQttNodeRecord){100u, 10u, "const.value", true,
                                     {1u, 100u, 0u, 10u}};
    f->nodes[3] = (GlyphQttNodeRecord){103u, 10u, "sink", true,
                                     {1u, 103u, 30u, 40u}};

    f->imports[0] = (GlyphQttRegionImportRecord){200u, 11u, value_type};
    f->exits[0] = (GlyphQttExitRecord){300u, 11u, ROLE_NORMAL};
    f->exit_ports[0] = (GlyphQttExitPortRecord){301u, 300u, value_type};

    f->targets[0][0] = node_port(101u, "input");
    f->edges[0] = (GlyphQttEdgeRecord){400u, 10u,
                                     node_port(100u, "value"),
                                     f->targets[0], 1u, 0u};
    f->targets[1][0] = node_port(102u, "input");
    f->edges[1] = (GlyphQttEdgeRecord){401u, 11u,
                                     region_import(200u),
                                     f->targets[1], 1u, 0u};
    f->targets[2][0] = exit_port(301u);
    f->edges[2] = (GlyphQttEdgeRecord){402u, 11u,
                                     node_port(102u, "result"),
                                     f->targets[2], 1u, 0u};
    f->targets[3][0] = node_port(103u, "input");
    f->edges[3] = (GlyphQttEdgeRecord){403u, 10u,
                                     node_port(101u, "result"),
                                     f->targets[3], 1u, 0u};

    f->bindings[0] = (GlyphQttBindingRecord){500u, GLYPH_BIND_IMPORT,
                                            101u, 11u, ROLE_BODY,
                                            {GLYPH_QTT_ENDPOINT_NODE_PORT, 101u, "input"},
                                            {GLYPH_QTT_ENDPOINT_REGION_IMPORT, 200u, NULL}};
    f->bindings[1] = (GlyphQttBindingRecord){501u, GLYPH_BIND_EXPORT,
                                            101u, 11u, ROLE_BODY,
                                            {GLYPH_QTT_ENDPOINT_NODE_PORT, 101u, "result"},
                                            {GLYPH_QTT_ENDPOINT_EXIT_PORT, 301u, NULL}};

    f->facet_payload = UINT64_C(0xfeedface);
    f->facets[0] = (GlyphQttFacetRecord){600u, 101u, FACET_KEY,
                                       &f->facet_payload, sizeof(f->facet_payload)};
    f->proof_payload = UINT64_C(0x0123456789abcdef);
    f->proofs[0] = (GlyphQttProofRecord){700u, 42u,
                                       &f->proof_payload, sizeof(f->proof_payload),
                                       101u, PROOF_KEY};

    f->view.function_id = 1u;
    f->view.flags = GLYPH_QTT_VIEW_COMPLETE;
    f->view.regions = f->regions;
    f->view.region_count = 2u;
    f->view.nodes = f->nodes;
    f->view.node_count = 4u;
    f->view.region_imports = f->imports;
    f->view.region_import_count = 1u;
    f->view.exits = f->exits;
    f->view.exit_count = 1u;
    f->view.exit_ports = f->exit_ports;
    f->view.exit_port_count = 1u;
    f->view.edges = f->edges;
    f->view.edge_count = 4u;
    f->view.bindings = f->bindings;
    f->view.binding_count = 2u;
    f->view.facets = f->facets;
    f->view.facet_count = 1u;
    f->view.proofs = f->proofs;
    f->view.proof_count = 1u;
    return;
}

static void test_valid_import(void) {
    GlyphSchemaRegistry *r = make_registry();
    FixtureView f; make_view(&f);
    GlyphGraph *g = NULL;
    GlyphQttCorrespondence *corr = NULL;
    GlyphQttImportError err;
    GlyphObjectKind kind;
    uint32_t id;
    GlyphVerifyError verr;

    if (!glyph_qtt_import_function(r, &f.view, &g, &corr, &err)) {
        fprintf(stderr, "import failed: %s kind=%d id=%llu glyph=%d verify=%s\n",
                glyph_qtt_import_code_name(err.code), (int)err.source_kind,
                (unsigned long long)err.source_id, (int)err.glyph_status,
                glyph_verify_code_name(err.verify_error.code));
        exit(1);
    }
    CHECK(g != NULL && corr != NULL);
    CHECK(glyph_verify(g, r, &verr));
    CHECK(glyph_graph_region_count(g) == 2u);
    CHECK(glyph_graph_node_count(g) == 4u);
    CHECK(glyph_graph_edge_count(g) == 4u);
    CHECK(glyph_graph_binding_count(g) == 2u);
    CHECK(glyph_qtt_correspondence_count(corr) == 18u);
    CHECK(glyph_qtt_correspondence_lookup(corr, GLYPH_QTT_SOURCE_NODE, 101u,
                                          &kind, &id));
    CHECK(kind == GLYPH_OBJECT_NODE);
    CHECK(id < g->node_count);
    CHECK(g->sources[id].present);
    CHECK(g->sources[id].value.typed_core_fingerprint == 101u);
    CHECK(g->attribute_count == 2u); /* explicit facet + proof-facet reference */
    CHECK(g->proof_count == 1u);

    glyph_qtt_correspondence_destroy(corr);
    glyph_graph_destroy(g);
    glyph_schema_registry_destroy(r);
}

static void test_incomplete_fails_closed(void) {
    GlyphSchemaRegistry *r = make_registry();
    FixtureView f; make_view(&f);
    GlyphGraph *g = NULL;
    GlyphQttCorrespondence *corr = NULL;
    GlyphQttImportError err;
    f.view.flags = 0u;
    CHECK(!glyph_qtt_import_function(r, &f.view, &g, &corr, &err));
    CHECK(err.code == GLYPH_QTT_IMPORT_INCOMPLETE_VIEW);
    CHECK(g == NULL && corr == NULL);
    glyph_schema_registry_destroy(r);
}

static void test_unsupported_fails_closed(void) {
    GlyphSchemaRegistry *r = make_registry();
    FixtureView f; make_view(&f);
    GlyphQttUnsupportedRecord unsupported = {900u, 55u};
    GlyphGraph *g = NULL;
    GlyphQttCorrespondence *corr = NULL;
    GlyphQttImportError err;
    f.view.unsupported = &unsupported;
    f.view.unsupported_count = 1u;
    CHECK(!glyph_qtt_import_function(r, &f.view, &g, &corr, &err));
    CHECK(err.code == GLYPH_QTT_IMPORT_UNSUPPORTED_IMPORT);
    CHECK(err.source_id == 900u);
    glyph_schema_registry_destroy(r);
}

static void test_duplicate_source_id_rejected(void) {
    GlyphSchemaRegistry *r = make_registry();
    FixtureView f; make_view(&f);
    GlyphGraph *g = NULL;
    GlyphQttCorrespondence *corr = NULL;
    GlyphQttImportError err;
    f.nodes[3].id = f.nodes[2].id;
    CHECK(!glyph_qtt_import_function(r, &f.view, &g, &corr, &err));
    CHECK(err.code == GLYPH_QTT_IMPORT_DUPLICATE_SOURCE_ID);
    CHECK(err.source_kind == GLYPH_QTT_SOURCE_NODE);
    glyph_schema_registry_destroy(r);
}

static void test_unknown_schema_rejected(void) {
    GlyphSchemaRegistry *r = make_registry();
    FixtureView f; make_view(&f);
    GlyphGraph *g = NULL;
    GlyphQttCorrespondence *corr = NULL;
    GlyphQttImportError err;
    f.nodes[0].schema_name = "does.not.exist";
    CHECK(!glyph_qtt_import_function(r, &f.view, &g, &corr, &err));
    CHECK(err.code == GLYPH_QTT_IMPORT_UNKNOWN_SCHEMA);
    CHECK(err.source_id == 102u);
    glyph_schema_registry_destroy(r);
}

static void test_unknown_port_rejected(void) {
    GlyphSchemaRegistry *r = make_registry();
    FixtureView f; make_view(&f);
    GlyphGraph *g = NULL;
    GlyphQttCorrespondence *corr = NULL;
    GlyphQttImportError err;
    f.edges[0].source.port_name = "missing";
    CHECK(!glyph_qtt_import_function(r, &f.view, &g, &corr, &err));
    CHECK(err.code == GLYPH_QTT_IMPORT_UNKNOWN_SCHEMA_PORT);
    CHECK(err.source_id == 400u);
    glyph_schema_registry_destroy(r);
}

static void test_missing_reference_rejected(void) {
    GlyphSchemaRegistry *r = make_registry();
    FixtureView f; make_view(&f);
    GlyphGraph *g = NULL;
    GlyphQttCorrespondence *corr = NULL;
    GlyphQttImportError err;
    f.nodes[3].region = 99999u;
    CHECK(!glyph_qtt_import_function(r, &f.view, &g, &corr, &err));
    CHECK(err.code == GLYPH_QTT_IMPORT_MISSING_SOURCE_REFERENCE);
    CHECK(err.source_kind == GLYPH_QTT_SOURCE_NODE);
    glyph_schema_registry_destroy(r);
}

static void test_dependency_cycle_rejected(void) {
    GlyphSchemaRegistry *r = make_registry();
    FixtureView f; make_view(&f);
    GlyphGraph *g = NULL;
    GlyphQttCorrespondence *corr = NULL;
    GlyphQttImportError err;
    /* Make the root depend on the child; child already depends on the root. */
    f.regions[1].parent_region = 11u;
    f.regions[1].owner_node = 102u;
    f.regions[1].owner_role = ROLE_BODY;
    CHECK(!glyph_qtt_import_function(r, &f.view, &g, &corr, &err));
    CHECK(err.code == GLYPH_QTT_IMPORT_DEPENDENCY_CYCLE);
    glyph_schema_registry_destroy(r);
}

static void test_verifier_rejection_does_not_escape_graph(void) {
    GlyphSchemaRegistry *r = make_registry();
    FixtureView f; make_view(&f);
    GlyphGraph *g = NULL;
    GlyphQttCorrespondence *corr = NULL;
    GlyphQttImportError err;
    /* Legal builder input, semantically wrong region for this edge. */
    f.edges[0].region = 11u;
    CHECK(!glyph_qtt_import_function(r, &f.view, &g, &corr, &err));
    CHECK(err.code == GLYPH_QTT_IMPORT_VERIFY_FAILURE);
    CHECK(err.verify_error.code == GLYPH_VERIFY_EDGE_CROSSES_REGION);
    CHECK(g == NULL && corr == NULL);
    glyph_schema_registry_destroy(r);
}

int main(void) {
    puts("test_valid_import"); test_valid_import();
    puts("test_incomplete_fails_closed"); test_incomplete_fails_closed();
    puts("test_unsupported_fails_closed"); test_unsupported_fails_closed();
    puts("test_duplicate_source_id_rejected"); test_duplicate_source_id_rejected();
    puts("test_unknown_schema_rejected"); test_unknown_schema_rejected();
    puts("test_unknown_port_rejected"); test_unknown_port_rejected();
    puts("test_missing_reference_rejected"); test_missing_reference_rejected();
    puts("test_dependency_cycle_rejected"); test_dependency_cycle_rejected();
    puts("test_verifier_rejection_does_not_escape_graph");
    test_verifier_rejection_does_not_escape_graph();
    puts("Glyph v0.7 QTT importer: all tests passed");
    return 0;
}
