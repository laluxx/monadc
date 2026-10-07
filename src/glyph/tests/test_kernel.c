#include "glyph/glyph.h"
#include "glyph_internal.h"
#include "sha256.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define TYPE_VALUE UINT64_C(0x1001)
#define TYPE_CAP   UINT64_C(0x2001)
#define TYPE_PROOF UINT64_C(0x3001)
#define ROLE_BODY  UINT64_C(0xB0D1)
#define ROLE_NORMAL UINT64_C(0x4E4F524D)

#define CHECK(expr) do { \
    if (!(expr)) { \
        fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #expr); \
        exit(1); \
    } \
} while (0)

typedef struct Fixture {
    GlyphSchemaRegistry *registry;
    GlyphGraph *graph;
    GlyphSchemaId source_schema;
    GlyphSchemaId sink_schema;
    GlyphSchemaId structured_schema;
    GlyphSchemaId identity_schema;
    GlyphRegionId root;
    GlyphRegionId child;
    GlyphNodeId source;
    GlyphNodeId structured;
    GlyphNodeId sink;
    GlyphNodeId identity;
    GlyphPortId source_out;
    GlyphPortId structured_in;
    GlyphPortId structured_out;
    GlyphPortId sink_in;
    GlyphPortId child_import;
    GlyphPortId identity_in;
    GlyphPortId identity_out;
    GlyphPortId child_exit;
    GlyphEdgeId root_in_edge;
    GlyphEdgeId root_out_edge;
    GlyphEdgeId child_in_edge;
    GlyphEdgeId child_out_edge;
} Fixture;

static GlyphPortType value_type(void) {
    GlyphPortType t = {GLYPH_PORT_VALUE, TYPE_VALUE,
                       GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME};
    return t;
}



static GlyphSchemaId add_schema(GlyphSchemaRegistry *r,
                                const char *name,
                                uint32_t flags,
                                const GlyphSchemaPortDecl *ports,
                                size_t port_count,
                                const GlyphSchemaChildRoleDecl *roles,
                                size_t role_count) {
    GlyphSchemaDesc desc = {name, flags, ports, port_count, roles, role_count};
    GlyphSchemaId id = GLYPH_SCHEMA_INVALID;
    CHECK(glyph_schema_registry_add(r, &desc, &id) == GLYPH_STATUS_OK);
    return id;
}

static Fixture make_structured_fixture(void) {
    Fixture f;
    GlyphBuilder *b;
    GlyphPortType vt = value_type();
    GlyphSchemaPortDecl source_ports[] = {
        {"value", GLYPH_PORT_OUT, {GLYPH_PORT_VALUE, TYPE_VALUE,
                                    GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}}
    };
    GlyphSchemaPortDecl sink_ports[] = {
        {"value", GLYPH_PORT_IN, {GLYPH_PORT_VALUE, TYPE_VALUE,
                                   GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}}
    };
    GlyphSchemaPortDecl structured_ports[] = {
        {"input", GLYPH_PORT_IN, {GLYPH_PORT_VALUE, TYPE_VALUE,
                                   GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}},
        {"output", GLYPH_PORT_OUT, {GLYPH_PORT_VALUE, TYPE_VALUE,
                                     GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}}
    };
    GlyphSchemaPortDecl identity_ports[] = {
        {"input", GLYPH_PORT_IN, {GLYPH_PORT_VALUE, TYPE_VALUE,
                                   GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}},
        {"output", GLYPH_PORT_OUT, {GLYPH_PORT_VALUE, TYPE_VALUE,
                                     GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}}
    };
    GlyphSchemaChildRoleDecl roles[] = {{"body", ROLE_BODY, 0u}};
    GlyphRegionDesc root_desc = {1u, GLYPH_REGION_INVALID, GLYPH_NODE_INVALID, 0u};
    GlyphRegionDesc child_desc;
    GlyphExitId exit_id;
    GlyphPortId target;
    GlyphBoundaryBindingId binding;

    memset(&f, 0, sizeof(f));
    f.registry = glyph_schema_registry_create();
    CHECK(f.registry != NULL);
    f.source_schema = add_schema(f.registry, "test.source", GLYPH_SCHEMA_PURE,
                                 source_ports, 1u, NULL, 0u);
    f.sink_schema = add_schema(f.registry, "test.sink", GLYPH_SCHEMA_PURE,
                               sink_ports, 1u, NULL, 0u);
    f.structured_schema = add_schema(f.registry, "test.structured",
                                     GLYPH_SCHEMA_STRUCTURED,
                                     structured_ports, 2u, roles, 1u);
    f.identity_schema = add_schema(f.registry, "pure.identity",
                                   GLYPH_SCHEMA_PURE | GLYPH_SCHEMA_TOTAL |
                                   GLYPH_SCHEMA_IDENTITY,
                                   identity_ports, 2u, NULL, 0u);
    CHECK(glyph_schema_registry_freeze(f.registry) == GLYPH_STATUS_OK);

    b = glyph_builder_create(f.registry);
    CHECK(b != NULL);
    CHECK(glyph_builder_add_region(b, &root_desc, &f.root) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b, f.root, f.source_schema, &f.source) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b, f.root, f.structured_schema, &f.structured) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b, f.root, f.sink_schema, &f.sink) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b, f.source, 0u, &f.source_out) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b, f.structured, 0u, &f.structured_in) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b, f.structured, 1u, &f.structured_out) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b, f.sink, 0u, &f.sink_in) == GLYPH_STATUS_OK);

    child_desc.kind = 2u;
    child_desc.parent = f.root;
    child_desc.owner_node = f.structured;
    child_desc.owner_role = ROLE_BODY;
    CHECK(glyph_builder_add_region(b, &child_desc, &f.child) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_region_import(b, f.child, &vt, &f.child_import) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b, f.child, f.identity_schema, &f.identity) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b, f.identity, 0u, &f.identity_in) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b, f.identity, 1u, &f.identity_out) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_exit(b, f.child, ROLE_NORMAL, &exit_id) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_exit_port(b, exit_id, &vt, &f.child_exit) == GLYPH_STATUS_OK);

    target = f.structured_in;
    CHECK(glyph_builder_add_edge(b, f.root, f.source_out, &target, 1u, 0u,
                                 &f.root_in_edge) == GLYPH_STATUS_OK);
    target = f.sink_in;
    CHECK(glyph_builder_add_edge(b, f.root, f.structured_out, &target, 1u, 0u,
                                 &f.root_out_edge) == GLYPH_STATUS_OK);
    target = f.identity_in;
    CHECK(glyph_builder_add_edge(b, f.child, f.child_import, &target, 1u, 0u,
                                 &f.child_in_edge) == GLYPH_STATUS_OK);
    target = f.child_exit;
    CHECK(glyph_builder_add_edge(b, f.child, f.identity_out, &target, 1u, 0u,
                                 &f.child_out_edge) == GLYPH_STATUS_OK);

    CHECK(glyph_builder_add_boundary_binding(b, GLYPH_BIND_IMPORT,
                                             f.structured, f.child, ROLE_BODY,
                                             f.structured_in, f.child_import,
                                             &binding) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_boundary_binding(b, GLYPH_BIND_EXPORT,
                                             f.structured, f.child, ROLE_BODY,
                                             f.structured_out, f.child_exit,
                                             &binding) == GLYPH_STATUS_OK);

    CHECK(glyph_builder_seal(b, &f.graph) == GLYPH_STATUS_OK);
    glyph_builder_destroy(b);
    return f;
}

static void destroy_fixture(Fixture *f) {
    glyph_graph_destroy(f->graph);
    glyph_schema_registry_destroy(f->registry);
    memset(f, 0, sizeof(*f));
}

static void expect_verify(Fixture *f, bool expected, GlyphVerifyCode code) {
    GlyphVerifyError err;
    bool ok = glyph_verify(f->graph, f->registry, &err);
    char buf[256];
    if (ok != expected || (!expected && err.code != code)) {
        glyph_format_verify_error(&err, buf, sizeof(buf));
        fprintf(stderr, "unexpected verifier result: %s\n", buf);
        exit(1);
    }
}

static void test_sha256(void) {
    GlyphSha256 h;
    uint8_t out[32];
    static const uint8_t expected[32] = {
        0xba,0x78,0x16,0xbf,0x8f,0x01,0xcf,0xea,
        0x41,0x41,0x40,0xde,0x5d,0xae,0x22,0x23,
        0xb0,0x03,0x61,0xa3,0x96,0x17,0x7a,0x9c,
        0xb4,0x10,0xff,0x61,0xf2,0x00,0x15,0xad
    };
    glyph_sha256_init(&h);
    glyph_sha256_update(&h, "abc", 3u);
    glyph_sha256_final(&h, out);
    CHECK(memcmp(out, expected, sizeof(out)) == 0);
}

static void test_valid_structured_graph(void) {
    Fixture f = make_structured_fixture();
    expect_verify(&f, true, GLYPH_VERIFY_OK);
    CHECK(glyph_graph_region_count(f.graph) == 2u);
    CHECK(glyph_graph_node_count(f.graph) == 4u);
    CHECK(glyph_graph_binding_count(f.graph) == 2u);
    CHECK(glyph_graph_exact_hash(f.graph) != NULL);
    destroy_fixture(&f);
}

static void test_exact_hash_deterministic(void) {
    Fixture a = make_structured_fixture();
    Fixture b = make_structured_fixture();
    CHECK(memcmp(glyph_graph_exact_hash(a.graph), glyph_graph_exact_hash(b.graph),
                 GLYPH_SHA256_SIZE) == 0);
    CHECK(memcmp(glyph_schema_registry_digest(a.registry),
                 glyph_schema_registry_digest(b.registry), GLYPH_SHA256_SIZE) == 0);
    destroy_fixture(&a);
    destroy_fixture(&b);
}

static void test_cross_region_rejected(void) {
    Fixture f = make_structured_fixture();
    f.graph->edge_targets[f.graph->edges[f.root_in_edge].first_target] = f.identity_in;
    expect_verify(&f, false, GLYPH_VERIFY_EDGE_CROSSES_REGION);
    destroy_fixture(&f);
}

static void test_type_mismatch_rejected(void) {
    Fixture f = make_structured_fixture();
    f.graph->ports[f.structured_in].type.payload = TYPE_VALUE + 1u;
    expect_verify(&f, false, GLYPH_VERIFY_NODE_PORT_SCHEMA_MISMATCH);
    destroy_fixture(&f);
}

static void test_direction_rejected(void) {
    Fixture f = make_structured_fixture();
    f.graph->ports[f.source_out].polarity = GLYPH_PORT_IN;
    expect_verify(&f, false, GLYPH_VERIFY_NODE_PORT_SCHEMA_MISMATCH);
    destroy_fixture(&f);
}

static void test_input_without_producer_rejected(void) {
    Fixture f = make_structured_fixture();
    f.graph->edge_targets[f.graph->edges[f.root_in_edge].first_target] = f.sink_in;
    /* structured_in now has no producer; sink_in has two. The missing producer
       appears first in port order and must be rejected independently of caches. */
    expect_verify(&f, false, GLYPH_VERIFY_INPUT_PRODUCER_COUNT);
    destroy_fixture(&f);
}

typedef struct LinearFixture {
    GlyphSchemaRegistry *registry;
    GlyphGraph *graph;
    GlyphPortId src0, src1, in0, in1;
    GlyphEdgeId e0, e1;
} LinearFixture;

static LinearFixture make_linear_fixture(void) {
    LinearFixture f;
    GlyphBuilder *b;
    GlyphSchemaPortDecl source_ports[] = {{"cap", GLYPH_PORT_OUT,
        {GLYPH_PORT_CAPABILITY, TYPE_CAP, GLYPH_MULT_LINEAR, GLYPH_PHASE_RUNTIME}}};
    GlyphSchemaPortDecl sink_ports[] = {{"cap", GLYPH_PORT_IN,
        {GLYPH_PORT_CAPABILITY, TYPE_CAP, GLYPH_MULT_LINEAR, GLYPH_PHASE_RUNTIME}}};
    GlyphSchemaId ss, ks;
    GlyphRegionId root;
    GlyphNodeId s0,s1,k0,k1;
    GlyphRegionDesc rd = {1u, GLYPH_REGION_INVALID, GLYPH_NODE_INVALID, 0u};
    GlyphPortId target;

    memset(&f,0,sizeof(f));
    f.registry = glyph_schema_registry_create();
    CHECK(f.registry);
    ss = add_schema(f.registry,"linear.source",0u,source_ports,1u,NULL,0u);
    ks = add_schema(f.registry,"linear.sink",0u,sink_ports,1u,NULL,0u);
    CHECK(glyph_schema_registry_freeze(f.registry)==GLYPH_STATUS_OK);
    b = glyph_builder_create(f.registry); CHECK(b);
    CHECK(glyph_builder_add_region(b,&rd,&root)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b,root,ss,&s0)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b,root,ss,&s1)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b,root,ks,&k0)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b,root,ks,&k1)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b,s0,0,&f.src0)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b,s1,0,&f.src1)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b,k0,0,&f.in0)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b,k1,0,&f.in1)==GLYPH_STATUS_OK);
    target=f.in0; CHECK(glyph_builder_add_edge(b,root,f.src0,&target,1,0,&f.e0)==GLYPH_STATUS_OK);
    target=f.in1; CHECK(glyph_builder_add_edge(b,root,f.src1,&target,1,0,&f.e1)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_seal(b,&f.graph)==GLYPH_STATUS_OK);
    glyph_builder_destroy(b);
    return f;
}

static void destroy_linear(LinearFixture *f) {
    glyph_graph_destroy(f->graph);
    glyph_schema_registry_destroy(f->registry);
}

static void test_linear_duplication_rejected(void) {
    LinearFixture f=make_linear_fixture();
    GlyphVerifyError err;
    f.graph->edges[f.e1].source=f.src0;
    CHECK(!glyph_verify(f.graph,f.registry,&err));
    CHECK(err.code==GLYPH_VERIFY_LINEAR_CONSUMER_COUNT);
    CHECK(err.object_id==f.src0);
    destroy_linear(&f);
}

static void test_linear_missing_consumer_rejected(void) {
    LinearFixture f=make_linear_fixture();
    GlyphVerifyError err;
    f.graph->edges[f.e0].source=f.src1;
    CHECK(!glyph_verify(f.graph,f.registry,&err));
    CHECK(err.code==GLYPH_VERIFY_LINEAR_CONSUMER_COUNT);
    CHECK(err.object_id==f.src0);
    destroy_linear(&f);
}

static void test_erasure_escape_rejected(void) {
    GlyphSchemaRegistry *r=glyph_schema_registry_create();
    GlyphBuilder *b;
    GlyphSchemaPortDecl s_ports[]={{"proof",GLYPH_PORT_OUT,
        {GLYPH_PORT_PROOF,TYPE_PROOF,GLYPH_MULT_UNRESTRICTED,GLYPH_PHASE_ERASED}}};
    GlyphSchemaPortDecl k_ports[]={{"proof",GLYPH_PORT_IN,
        {GLYPH_PORT_PROOF,TYPE_PROOF,GLYPH_MULT_UNRESTRICTED,GLYPH_PHASE_RUNTIME}}};
    GlyphSchemaId ss,ks; GlyphRegionId root; GlyphNodeId s,k; GlyphPortId so,ki,target;
    GlyphEdgeId edge; GlyphGraph *g; GlyphVerifyError err;
    GlyphRegionDesc rd={1u,GLYPH_REGION_INVALID,GLYPH_NODE_INVALID,0u};
    CHECK(r);
    ss=add_schema(r,"proof.source",GLYPH_SCHEMA_PURE,s_ports,1,NULL,0);
    ks=add_schema(r,"proof.runtime-sink",GLYPH_SCHEMA_PURE,k_ports,1,NULL,0);
    CHECK(glyph_schema_registry_freeze(r)==GLYPH_STATUS_OK);
    b=glyph_builder_create(r); CHECK(b);
    CHECK(glyph_builder_add_region(b,&rd,&root)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b,root,ss,&s)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b,root,ks,&k)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b,s,0,&so)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b,k,0,&ki)==GLYPH_STATUS_OK);
    target=ki; CHECK(glyph_builder_add_edge(b,root,so,&target,1,0,&edge)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_seal(b,&g)==GLYPH_STATUS_OK); glyph_builder_destroy(b);
    CHECK(!glyph_verify(g,r,&err));
    CHECK(err.code==GLYPH_VERIFY_ERASURE_ESCAPE);
    glyph_graph_destroy(g); glyph_schema_registry_destroy(r);
}

static void test_schema_registry_immutable(void) {
    GlyphSchemaRegistry *r=glyph_schema_registry_create();
    GlyphSchemaId id;
    GlyphSchemaDesc d={"empty",0u,NULL,0u,NULL,0u};
    CHECK(r);
    CHECK(glyph_schema_registry_add(r,&d,&id)==GLYPH_STATUS_OK);
    CHECK(glyph_schema_registry_freeze(r)==GLYPH_STATUS_OK);
    CHECK(glyph_schema_registry_add(r,&d,&id)==GLYPH_STATUS_FROZEN);
    glyph_schema_registry_destroy(r);
}


static void test_edge_type_mismatch_rejected(void) {
    GlyphSchemaRegistry *r=glyph_schema_registry_create();
    GlyphBuilder *b; GlyphGraph *g; GlyphVerifyError err;
    GlyphSchemaPortDecl sp[]={{"out",GLYPH_PORT_OUT,
        {GLYPH_PORT_VALUE,TYPE_VALUE,GLYPH_MULT_UNRESTRICTED,GLYPH_PHASE_RUNTIME}}};
    GlyphSchemaPortDecl kp[]={{"in",GLYPH_PORT_IN,
        {GLYPH_PORT_VALUE,TYPE_VALUE+1u,GLYPH_MULT_UNRESTRICTED,GLYPH_PHASE_RUNTIME}}};
    GlyphSchemaId ss,ks; GlyphRegionId root; GlyphNodeId sn,kn; GlyphPortId so,ki,target; GlyphEdgeId e;
    GlyphRegionDesc rd={1u,GLYPH_REGION_INVALID,GLYPH_NODE_INVALID,0u};
    CHECK(r);
    ss=add_schema(r,"mismatch.source",0u,sp,1,NULL,0);
    ks=add_schema(r,"mismatch.sink",0u,kp,1,NULL,0);
    CHECK(glyph_schema_registry_freeze(r)==GLYPH_STATUS_OK);
    b=glyph_builder_create(r); CHECK(b);
    CHECK(glyph_builder_add_region(b,&rd,&root)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b,root,ss,&sn)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b,root,ks,&kn)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b,sn,0,&so)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b,kn,0,&ki)==GLYPH_STATUS_OK);
    target=ki; CHECK(glyph_builder_add_edge(b,root,so,&target,1,0,&e)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_seal(b,&g)==GLYPH_STATUS_OK); glyph_builder_destroy(b);
    CHECK(!glyph_verify(g,r,&err));
    CHECK(err.code==GLYPH_VERIFY_EDGE_TYPE_MISMATCH);
    glyph_graph_destroy(g); glyph_schema_registry_destroy(r);
}

static void test_edge_source_polarity_rejected(void) {
    GlyphSchemaRegistry *r=glyph_schema_registry_create();
    GlyphBuilder *b; GlyphGraph *g; GlyphVerifyError err;
    GlyphSchemaPortDecl ip[]={{"in",GLYPH_PORT_IN,
        {GLYPH_PORT_VALUE,TYPE_VALUE,GLYPH_MULT_UNRESTRICTED,GLYPH_PHASE_RUNTIME}}};
    GlyphSchemaId a,bid; GlyphRegionId root; GlyphNodeId an,bn; GlyphPortId ap,bp,target; GlyphEdgeId e;
    GlyphRegionDesc rd={1u,GLYPH_REGION_INVALID,GLYPH_NODE_INVALID,0u};
    CHECK(r);
    a=add_schema(r,"polarity.a",0u,ip,1,NULL,0);
    bid=add_schema(r,"polarity.b",0u,ip,1,NULL,0);
    CHECK(glyph_schema_registry_freeze(r)==GLYPH_STATUS_OK);
    b=glyph_builder_create(r); CHECK(b);
    CHECK(glyph_builder_add_region(b,&rd,&root)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b,root,a,&an)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b,root,bid,&bn)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b,an,0,&ap)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b,bn,0,&bp)==GLYPH_STATUS_OK);
    target=bp; CHECK(glyph_builder_add_edge(b,root,ap,&target,1,0,&e)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_seal(b,&g)==GLYPH_STATUS_OK); glyph_builder_destroy(b);
    CHECK(!glyph_verify(g,r,&err));
    CHECK(err.code==GLYPH_VERIFY_EDGE_SOURCE_POLARITY);
    glyph_graph_destroy(g); glyph_schema_registry_destroy(r);
}

static void test_affine_fanout_rejected(void) {
    GlyphSchemaRegistry *r=glyph_schema_registry_create();
    GlyphBuilder *b; GlyphGraph *g; GlyphVerifyError err;
    GlyphSchemaPortDecl sp[]={{"out",GLYPH_PORT_OUT,
        {GLYPH_PORT_CAPABILITY,TYPE_CAP,GLYPH_MULT_AFFINE,GLYPH_PHASE_RUNTIME}}};
    GlyphSchemaPortDecl kp[]={{"in",GLYPH_PORT_IN,
        {GLYPH_PORT_CAPABILITY,TYPE_CAP,GLYPH_MULT_AFFINE,GLYPH_PHASE_RUNTIME}}};
    GlyphSchemaId ss,ks; GlyphRegionId root; GlyphNodeId sn,k0,k1; GlyphPortId so,p0,p1,targets[2]; GlyphEdgeId e;
    GlyphRegionDesc rd={1u,GLYPH_REGION_INVALID,GLYPH_NODE_INVALID,0u};
    CHECK(r);
    ss=add_schema(r,"affine.source",0u,sp,1,NULL,0);
    ks=add_schema(r,"affine.sink",0u,kp,1,NULL,0);
    CHECK(glyph_schema_registry_freeze(r)==GLYPH_STATUS_OK);
    b=glyph_builder_create(r); CHECK(b);
    CHECK(glyph_builder_add_region(b,&rd,&root)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b,root,ss,&sn)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b,root,ks,&k0)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b,root,ks,&k1)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b,sn,0,&so)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b,k0,0,&p0)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b,k1,0,&p1)==GLYPH_STATUS_OK);
    targets[0]=p0; targets[1]=p1;
    CHECK(glyph_builder_add_edge(b,root,so,targets,2,0,&e)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_seal(b,&g)==GLYPH_STATUS_OK); glyph_builder_destroy(b);
    CHECK(!glyph_verify(g,r,&err));
    CHECK(err.code==GLYPH_VERIFY_AFFINE_CONSUMER_COUNT);
    glyph_graph_destroy(g); glyph_schema_registry_destroy(r);
}

static void test_schema_digest_mismatch_rejected(void) {
    Fixture f=make_structured_fixture();
    GlyphSchemaRegistry *other=glyph_schema_registry_create();
    GlyphSchemaId id; GlyphSchemaDesc d={"different",0u,NULL,0u,NULL,0u};
    GlyphVerifyError err;
    CHECK(other);
    CHECK(glyph_schema_registry_add(other,&d,&id)==GLYPH_STATUS_OK);
    CHECK(glyph_schema_registry_freeze(other)==GLYPH_STATUS_OK);
    CHECK(!glyph_verify(f.graph,other,&err));
    CHECK(err.code==GLYPH_VERIFY_SCHEMA_DIGEST_MISMATCH);
    glyph_schema_registry_destroy(other);
    destroy_fixture(&f);
}

static void test_cache_corruption_is_not_trusted(void) {
    Fixture f=make_structured_fixture();
    GlyphVerifyError err;
    for (uint32_t i=0;i<f.graph->port_count;++i) {
        f.graph->port_producer_count[i]=UINT32_MAX;
        f.graph->port_consumer_count[i]=UINT32_MAX;
    }
    CHECK(glyph_verify(f.graph,f.registry,&err));
    destroy_fixture(&f);
}

static void test_zero_root_rejected(void) {
    GlyphSchemaRegistry *r=glyph_schema_registry_create();
    GlyphBuilder *b; GlyphGraph *g; GlyphVerifyError err;
    CHECK(r); CHECK(glyph_schema_registry_freeze(r)==GLYPH_STATUS_OK);
    b=glyph_builder_create(r); CHECK(b);
    CHECK(glyph_builder_seal(b,&g)==GLYPH_STATUS_OK); glyph_builder_destroy(b);
    CHECK(!glyph_verify(g,r,&err));
    CHECK(err.code==GLYPH_VERIFY_ROOT_REGION_COUNT);
    glyph_graph_destroy(g); glyph_schema_registry_destroy(r);
}


static void test_ssa_topology_queries(void) {
    Fixture f = make_structured_fixture();
    GlyphEdgeId edge;
    GlyphPortId source, target;
    size_t uses = 0;
    CHECK(glyph_graph_input_def(f.graph, f.structured_in, &edge, &source) == GLYPH_STATUS_OK);
    CHECK(edge == f.root_in_edge && source == f.source_out);
    CHECK(glyph_graph_output_use_count(f.graph, f.source_out, &uses) == GLYPH_STATUS_OK);
    CHECK(uses == 1u);
    CHECK(glyph_graph_output_use(f.graph, f.source_out, 0u, &edge, &target) == GLYPH_STATUS_OK);
    CHECK(edge == f.root_in_edge && target == f.structured_in);
    CHECK(glyph_graph_output_use(f.graph, f.source_out, 1u, &edge, &target) == GLYPH_STATUS_RANGE);
    destroy_fixture(&f);
}

static void test_child_role_cardinality_rejected(void) {
    Fixture f = make_structured_fixture();
    GlyphVerifyError err;
    /* Reassign the only body region to a different (undeclared) role first;
       owner-role validation fires. Then test a missing required role by
       converting the child into a second root-like ownerless region. */
    f.graph->regions[f.child].owner_node = GLYPH_NODE_INVALID;
    CHECK(!glyph_verify(f.graph, f.registry, &err));
    CHECK(err.code == GLYPH_VERIFY_NONROOT_MISSING_OWNER);
    destroy_fixture(&f);

    GlyphSchemaRegistry *r = glyph_schema_registry_create();
    GlyphSchemaChildRoleDecl role[] = {{"body", ROLE_BODY, 0u}};
    GlyphSchemaDesc d = {"needs.body", GLYPH_SCHEMA_STRUCTURED, NULL, 0u, role, 1u};
    GlyphSchemaId sid;
    CHECK(r && glyph_schema_registry_add(r,&d,&sid)==GLYPH_STATUS_OK);
    CHECK(glyph_schema_registry_freeze(r)==GLYPH_STATUS_OK);
    GlyphBuilder *b = glyph_builder_create(r); CHECK(b);
    GlyphRegionDesc rd={1u,GLYPH_REGION_INVALID,GLYPH_NODE_INVALID,0u};
    GlyphRegionId root; GlyphNodeId node; GlyphGraph *g;
    CHECK(glyph_builder_add_region(b,&rd,&root)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b,root,sid,&node)==GLYPH_STATUS_OK);
    CHECK(glyph_builder_seal(b,&g)==GLYPH_STATUS_OK);
    glyph_builder_destroy(b);
    CHECK(!glyph_verify(g,r,&err));
    CHECK(err.code==GLYPH_VERIFY_CHILD_ROLE_CARDINALITY);
    glyph_graph_destroy(g); glyph_schema_registry_destroy(r);
}


static void test_uniform_child_interface_rejected(void) {
    GlyphSchemaRegistry *r = glyph_schema_registry_create();
    CHECK(r != NULL);
    GlyphSchemaPortDecl source_ports[] = {
        {"out", GLYPH_PORT_OUT, {GLYPH_PORT_VALUE, TYPE_VALUE,
                                  GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}}
    };
    GlyphSchemaPortDecl sink_ports[] = {
        {"in", GLYPH_PORT_IN, {GLYPH_PORT_VALUE, TYPE_VALUE,
                                GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}}
    };
    GlyphSchemaPortDecl owner_ports[] = {
        {"in", GLYPH_PORT_IN, {GLYPH_PORT_VALUE, TYPE_VALUE,
                                GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}},
        {"out", GLYPH_PORT_OUT, {GLYPH_PORT_VALUE, TYPE_VALUE,
                                  GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}},
    };
    GlyphSchemaPortDecl identity_ports[] = {
        {"in", GLYPH_PORT_IN, {GLYPH_PORT_VALUE, TYPE_VALUE,
                                GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}},
        {"out", GLYPH_PORT_OUT, {GLYPH_PORT_VALUE, TYPE_VALUE,
                                  GLYPH_MULT_UNRESTRICTED, GLYPH_PHASE_RUNTIME}},
    };
    GlyphSchemaChildRoleDecl roles[] = {
        {"then", UINT64_C(0x111), 0u}, {"else", UINT64_C(0x222), 0u},
    };
    GlyphSchemaId source_schema = add_schema(r, "uniform.source", 0u,
                                              source_ports, 1u, NULL, 0u);
    GlyphSchemaId sink_schema = add_schema(r, "uniform.sink", 0u,
                                            sink_ports, 1u, NULL, 0u);
    GlyphSchemaId owner_schema = add_schema(
        r, "uniform.owner",
        GLYPH_SCHEMA_STRUCTURED | GLYPH_SCHEMA_BRANCH |
        GLYPH_SCHEMA_UNIFORM_CHILD_INTERFACE,
        owner_ports, 2u, roles, 2u);
    GlyphSchemaId identity_schema = add_schema(r, "uniform.identity", 0u,
                                                identity_ports, 2u, NULL, 0u);
    CHECK(glyph_schema_registry_freeze(r) == GLYPH_STATUS_OK);

    GlyphBuilder *b = glyph_builder_create(r); CHECK(b);
    GlyphRegionDesc root_desc = {1u, GLYPH_REGION_INVALID, GLYPH_NODE_INVALID, 0u};
    GlyphRegionId root; CHECK(glyph_builder_add_region(b, &root_desc, &root) == GLYPH_STATUS_OK);
    GlyphNodeId source, owner, sink;
    CHECK(glyph_builder_add_node(b, root, source_schema, &source) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b, root, owner_schema, &owner) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_add_node(b, root, sink_schema, &sink) == GLYPH_STATUS_OK);
    GlyphPortId source_out, owner_in, owner_out, sink_in, target;
    CHECK(glyph_builder_node_port(b, source, 0, &source_out) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b, owner, 0, &owner_in) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b, owner, 1, &owner_out) == GLYPH_STATUS_OK);
    CHECK(glyph_builder_node_port(b, sink, 0, &sink_in) == GLYPH_STATUS_OK);
    GlyphEdgeId edge;
    target = owner_in;
    CHECK(glyph_builder_add_edge(b, root, source_out, &target, 1u, 0u, &edge) == GLYPH_STATUS_OK);
    target = sink_in;
    CHECK(glyph_builder_add_edge(b, root, owner_out, &target, 1u, 0u, &edge) == GLYPH_STATUS_OK);

    GlyphPortType vt = value_type();
    for (unsigned arm = 0; arm < 2u; ++arm) {
        GlyphRoleId role = roles[arm].role;
        GlyphRegionDesc child_desc = {2u, root, owner, role};
        GlyphRegionId child;
        CHECK(glyph_builder_add_region(b, &child_desc, &child) == GLYPH_STATUS_OK);
        GlyphPortId imported, identity_in, identity_out, exit_port;
        GlyphNodeId identity;
        GlyphExitId exit_id;
        GlyphBoundaryBindingId binding;
        CHECK(glyph_builder_add_region_import(b, child, &vt, &imported) == GLYPH_STATUS_OK);
        CHECK(glyph_builder_add_node(b, child, identity_schema, &identity) == GLYPH_STATUS_OK);
        CHECK(glyph_builder_node_port(b, identity, 0, &identity_in) == GLYPH_STATUS_OK);
        CHECK(glyph_builder_node_port(b, identity, 1, &identity_out) == GLYPH_STATUS_OK);
        CHECK(glyph_builder_add_exit(b, child, ROLE_NORMAL, &exit_id) == GLYPH_STATUS_OK);
        CHECK(glyph_builder_add_exit_port(b, exit_id, &vt, &exit_port) == GLYPH_STATUS_OK);
        target = identity_in;
        CHECK(glyph_builder_add_edge(b, child, imported, &target, 1u, 0u, &edge) == GLYPH_STATUS_OK);
        target = exit_port;
        CHECK(glyph_builder_add_edge(b, child, identity_out, &target, 1u, 0u, &edge) == GLYPH_STATUS_OK);
        CHECK(glyph_builder_add_boundary_binding(b, GLYPH_BIND_IMPORT,
              owner, child, role, owner_in, imported, &binding) == GLYPH_STATUS_OK);
        if (arm == 0u)
            CHECK(glyph_builder_add_boundary_binding(b, GLYPH_BIND_EXPORT,
                  owner, child, role, owner_out, exit_port, &binding) == GLYPH_STATUS_OK);
    }
    GlyphGraph *g;
    CHECK(glyph_builder_seal(b, &g) == GLYPH_STATUS_OK);
    glyph_builder_destroy(b);
    GlyphVerifyError err;
    CHECK(!glyph_verify(g, r, &err));
    CHECK(err.code == GLYPH_VERIFY_CHILD_INTERFACE_MISMATCH);
    glyph_graph_destroy(g);
    glyph_schema_registry_destroy(r);
}

int main(void) {
    puts("test_sha256"); test_sha256();
    puts("test_schema_registry_immutable"); test_schema_registry_immutable();
    puts("test_valid_structured_graph"); test_valid_structured_graph();
    puts("test_exact_hash_deterministic"); test_exact_hash_deterministic();
    puts("test_cross_region_rejected"); test_cross_region_rejected();
    puts("test_type_mismatch_rejected"); test_type_mismatch_rejected();
    puts("test_direction_rejected"); test_direction_rejected();
    puts("test_input_without_producer_rejected"); test_input_without_producer_rejected();
    puts("test_linear_duplication_rejected"); test_linear_duplication_rejected();
    puts("test_linear_missing_consumer_rejected"); test_linear_missing_consumer_rejected();
    puts("test_erasure_escape_rejected"); test_erasure_escape_rejected();
    puts("test_edge_type_mismatch_rejected"); test_edge_type_mismatch_rejected();
    puts("test_edge_source_polarity_rejected"); test_edge_source_polarity_rejected();
    puts("test_affine_fanout_rejected"); test_affine_fanout_rejected();
    puts("test_schema_digest_mismatch_rejected"); test_schema_digest_mismatch_rejected();
    puts("test_cache_corruption_is_not_trusted"); test_cache_corruption_is_not_trusted();
    puts("test_zero_root_rejected"); test_zero_root_rejected();
    puts("test_ssa_topology_queries"); test_ssa_topology_queries();
    puts("test_child_role_cardinality_rejected"); test_child_role_cardinality_rejected();
    puts("test_uniform_child_interface_rejected"); test_uniform_child_interface_rejected();
    puts("Glyph v0.7 strict C11 kernel: all tests passed");
    return 0;
}
