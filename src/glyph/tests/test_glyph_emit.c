/// test_glyph_emit.c — QTT-shaped Glyph to verified Emit IR and MIR
//// Integration regression
/*
 * End-to-end test for the Glyph IR -> emitter IR bridge
 * (integration/glyph_emit.c).
 *
 * Builds a QTT-function-shaped sealed graph by hand (mirroring the topology
 * integration/monad_qtt.c produces), seals + verifies it, lowers it through
 * the bridge into emitter IR, verifies the emitter IR, executes it on the
 * emitter debug VM, and checks the result.
 *
 * The bridge reads schema *names*, so the dialect registered here matches the
 * qtt.function/qtt.literal/... declarations used by the real native bridge.
 * Literal payloads follow the mock convention: the value lives in the type
 * payload, which is exactly what the empty constant resolver falls back to.
 */

#include <inttypes.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "glyph/glyph.h"
#include "glyph/glyph_emit.h"
#include "glyph/glyph_qtt_native.h"
#include "ir.h"
#include "machine.h"

#define CHECK(cond, ...)                                                     \
    do {                                                                     \
        if (!(cond)) {                                                       \
            fprintf(stderr, "FAIL %s:%d: ", __FILE__, __LINE__);             \
            fprintf(stderr, __VA_ARGS__);                                    \
            fprintf(stderr, "\n");                                           \
            goto fail;                                                       \
        }                                                                    \
    } while (0)

#define CHECK_OK(st, ...) CHECK((st) == GLYPH_STATUS_OK, __VA_ARGS__)

/* ------------------------------------------------------------------ */
/* Dialect catalog: the schemas the bridge understands                 */
/* ------------------------------------------------------------------ */

typedef struct {
    GlyphSchemaId function;
    GlyphSchemaId literal;
    GlyphSchemaId global;
    GlyphSchemaId var;
    GlyphSchemaId lambda;
    GlyphSchemaId apply;
    GlyphSchemaId let;
    GlyphSchemaId if_node;
    GlyphSchemaId sequence;
    GlyphSchemaId place;
    GlyphSchemaId write;
    GlyphSchemaId borrow;
    GlyphSchemaId effect_perform;
} Catalog;

#define GLYPH_ROLE_BODY ((GlyphRoleId)GLYPH_QTT_ROLE_BODY)
#define GLYPH_ROLE_THEN ((GlyphRoleId)GLYPH_QTT_ROLE_THEN)
#define GLYPH_ROLE_ELSE ((GlyphRoleId)GLYPH_QTT_ROLE_ELSE)
#define GLYPH_ROLE_NORMAL_EXIT ((GlyphRoleId)GLYPH_QTT_ROLE_NORMAL_EXIT)
#define GLYPH_ROLE_VALUE_EDGE ((GlyphRoleId)GLYPH_QTT_ROLE_VALUE_EDGE)

static GlyphPortType value_type(void) {
    return (GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                           GLYPH_PHASE_RUNTIME};
}

static GlyphPortType int_value_type(GlyphTypeId payload) {
    return (GlyphPortType){GLYPH_PORT_VALUE, payload, GLYPH_MULT_UNRESTRICTED,
                           GLYPH_PHASE_RUNTIME};
}

#define GROUP1(n, pol)                                                        \
    {{(n), (pol), {GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,            \
                   GLYPH_PHASE_RUNTIME}},                                     \
     GLYPH_SCHEMA_PORT_DYNAMIC_PAYLOAD, 0u, 0u}
#define GROUP_VAR(n, pol)                                                     \
    {{(n), (pol), {GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,            \
                   GLYPH_PHASE_RUNTIME}},                                     \
     GLYPH_SCHEMA_PORT_DYNAMIC_PAYLOAD | GLYPH_SCHEMA_PORT_VARIADIC, 0u,      \
     GLYPH_SCHEMA_PORT_UNBOUNDED}

static bool make_instance_schema(GlyphSchemaRegistry *registry,
                                 const char *name, uint32_t flags,
                                 const GlyphSchemaPortGroupDecl *ports,
                                 size_t port_count,
                                 const GlyphSchemaChildRoleDecl *roles,
                                 size_t role_count, GlyphSchemaId *out) {
    GlyphSchemaInstanceDesc desc = {
        .name = name,
        .flags = flags,
        .ports = ports,
        .port_count = port_count,
        .child_roles = roles,
        .child_role_count = role_count,
    };
    return glyph_schema_registry_add_instance_schema(registry, &desc, out) ==
           GLYPH_STATUS_OK;
}

static bool register_dialect(GlyphSchemaRegistry *registry, Catalog *out) {
    static const GlyphSchemaPortGroupDecl one_result[] = {
        GROUP1("result", GLYPH_PORT_OUT),
    };
    static const GlyphSchemaPortGroupDecl var_ports[] = {
        GROUP1("source", GLYPH_PORT_IN),
        GROUP1("result", GLYPH_PORT_OUT),
    };
    static const GlyphSchemaPortGroupDecl lambda_ports[] = {
        GROUP_VAR("capture", GLYPH_PORT_IN),
        GROUP1("result", GLYPH_PORT_OUT),
    };
    static const GlyphSchemaPortGroupDecl apply_ports[] = {
        GROUP_VAR("operand", GLYPH_PORT_IN),
        GROUP1("result", GLYPH_PORT_OUT),
    };
    static const GlyphSchemaPortGroupDecl let_ports[] = {
        GROUP1("value", GLYPH_PORT_IN),
        GROUP_VAR("capture", GLYPH_PORT_IN),
        GROUP1("result", GLYPH_PORT_OUT),
    };
    static const GlyphSchemaPortGroupDecl if_ports[] = {
        GROUP1("condition", GLYPH_PORT_IN),
        GROUP_VAR("capture", GLYPH_PORT_IN),
        GROUP1("result", GLYPH_PORT_OUT),
    };
    static const GlyphSchemaPortGroupDecl sequence_ports[] = {
        GROUP_VAR("item", GLYPH_PORT_IN),
        GROUP1("result", GLYPH_PORT_OUT),
    };
    static const GlyphSchemaPortGroupDecl place_ports[] = {
        GROUP1("base", GLYPH_PORT_IN),
        GROUP1("result", GLYPH_PORT_OUT),
    };
    static const GlyphSchemaPortGroupDecl write_ports[] = {
        GROUP1("base", GLYPH_PORT_IN),
        GROUP1("value", GLYPH_PORT_IN),
        GROUP1("result", GLYPH_PORT_OUT),
    };
    static const GlyphSchemaChildRoleDecl body_role[] = {
        {"body", GLYPH_ROLE_BODY, 0u},
    };
    static const GlyphSchemaChildRoleDecl branch_roles[] = {
        {"then", GLYPH_ROLE_THEN, 0u},
        {"else", GLYPH_ROLE_ELSE, 0u},
    };
    static const GlyphSchemaChildRoleDecl function_roles[] = {
        {"resource", (GlyphRoleId)GLYPH_QTT_ROLE_RESOURCE,
         GLYPH_CHILD_ROLE_OPTIONAL},
        {"effect", (GlyphRoleId)GLYPH_QTT_ROLE_EFFECT,
         GLYPH_CHILD_ROLE_OPTIONAL},
    };

    return make_instance_schema(registry, "qtt.function",
                                GLYPH_SCHEMA_PURE | GLYPH_SCHEMA_STRUCTURED,
                                NULL, 0u, function_roles, 2u, &out->function) &&
           make_instance_schema(registry, "qtt.literal",
                                GLYPH_SCHEMA_PURE | GLYPH_SCHEMA_TOTAL,
                                one_result, 1u, NULL, 0u, &out->literal) &&
           make_instance_schema(registry, "qtt.global",
                                GLYPH_SCHEMA_PURE | GLYPH_SCHEMA_TOTAL,
                                one_result, 1u, NULL, 0u, &out->global) &&
           make_instance_schema(registry, "qtt.var",
                                GLYPH_SCHEMA_PURE | GLYPH_SCHEMA_TOTAL |
                                    GLYPH_SCHEMA_IDENTITY,
                                var_ports, 2u, NULL, 0u, &out->var) &&
           make_instance_schema(registry, "qtt.lambda",
                                GLYPH_SCHEMA_STRUCTURED, lambda_ports, 2u,
                                body_role, 1u, &out->lambda) &&
           make_instance_schema(registry, "qtt.apply", GLYPH_SCHEMA_NONE,
                                apply_ports, 2u, NULL, 0u, &out->apply) &&
           make_instance_schema(registry, "qtt.let", GLYPH_SCHEMA_STRUCTURED,
                                let_ports, 3u, body_role, 1u, &out->let) &&
           make_instance_schema(registry, "qtt.if",
                                GLYPH_SCHEMA_STRUCTURED | GLYPH_SCHEMA_BRANCH,
                                if_ports, 3u, branch_roles, 2u,
                                &out->if_node) &&
           make_instance_schema(registry, "qtt.sequence", GLYPH_SCHEMA_NONE,
                                sequence_ports, 2u, NULL, 0u, &out->sequence) &&
           make_instance_schema(registry, "qtt.place", GLYPH_SCHEMA_PURE,
                                place_ports, 2u, NULL, 0u, &out->place) &&
           make_instance_schema(registry, "qtt.write", GLYPH_SCHEMA_NONE,
                                write_ports, 3u, NULL, 0u, &out->write) &&
           make_instance_schema(registry, "qtt.borrow",
                                GLYPH_SCHEMA_STRUCTURED, place_ports, 2u,
                                body_role, 1u, &out->borrow) &&
           make_instance_schema(registry, "qtt.effect.perform",
                                GLYPH_SCHEMA_NONE, NULL, 0u, NULL, 0u,
                                &out->effect_perform);
}

/* ------------------------------------------------------------------ */
/* Builder plumbing                                                    */
/* ------------------------------------------------------------------ */

static GlyphStatus add_node_instance(GlyphBuilder *builder, GlyphRegionId region,
                                     GlyphSchemaId schema,
                                     const GlyphNodePortGroup *groups,
                                     size_t group_count, GlyphNodeId *out) {
    return glyph_builder_add_node_instance(builder, region, schema, groups,
                                           group_count, out);
}

static GlyphStatus node_port(GlyphBuilder *builder, GlyphNodeId node,
                             uint32_t ordinal, uint32_t instance,
                             GlyphPortId *out_port) {
    return glyph_builder_node_port_instance(builder, node, ordinal, instance,
                                            out_port);
}

static bool add_edge(GlyphBuilder *builder, GlyphRegionId region,
                     GlyphPortId source, GlyphPortId target) {
    GlyphEdgeId edge;
    return glyph_builder_add_edge(builder, region, source, &target, 1u,
                                  GLYPH_ROLE_VALUE_EDGE, &edge) ==
           GLYPH_STATUS_OK;
}

static bool add_import(GlyphBuilder *builder, GlyphRegionId region,
                       const GlyphPortType *type, GlyphPortId *out) {
    return glyph_builder_add_region_import(builder, region, type, out) ==
           GLYPH_STATUS_OK;
}

static bool add_bind(GlyphBuilder *builder, GlyphNodeId parent,
                     GlyphRegionId child, GlyphRoleId role,
                     GlyphPortId parent_port, GlyphPortId child_port) {
    GlyphBoundaryBindingId out;
    return glyph_builder_add_boundary_binding(
               builder, GLYPH_BIND_IMPORT, parent, child, role, parent_port,
               child_port, &out) == GLYPH_STATUS_OK;
}

static bool add_result_exit(GlyphBuilder *builder, GlyphRegionId region,
                            GlyphPortId result, GlyphPortId *exit_port) {
    GlyphExitId exit_id;
    GlyphPortId dummy;
    if (glyph_builder_add_exit(builder, region, GLYPH_ROLE_NORMAL_EXIT,
                               &exit_id) != GLYPH_STATUS_OK)
        return false;
    GlyphPortType type = value_type();
    if (glyph_builder_add_exit_port(builder, exit_id, &type, &dummy) !=
        GLYPH_STATUS_OK)
        return false;
    if (exit_port)
        *exit_port = dummy;
    return add_edge(builder, region, result, dummy);
}

static bool set_source_identity(GlyphBuilder *builder, GlyphNodeId node) {
    GlyphSourceIdentity identity = {
        .module_fingerprint = 0x1122334455667788ULL,
        .typed_core_fingerprint = 0x99aabbccddeeff00ULL,
        .source_begin = 1,
        .source_end = 80,
    };
    return glyph_builder_set_source_identity(builder, node, &identity) ==
           GLYPH_STATUS_OK;
}

static bool set_global_identity(GlyphBuilder *builder, GlyphNodeId node,
                                uint64_t module_id, uint64_t binder_id) {
    GlyphAttributeId attr;
    uint8_t bytes[8];
    uint64_t v = module_id;
    for (int i = 7; i >= 0; --i) {
        bytes[i] = (uint8_t)(v & 0xffu);
        v >>= 8;
    }
    if (glyph_builder_add_attribute(builder, node, GLYPH_QTT_ATTR_MODULE_ID,
                                    bytes, 8u, &attr) != GLYPH_STATUS_OK)
        return false;
    v = binder_id;
    for (int i = 7; i >= 0; --i) {
        bytes[i] = (uint8_t)(v & 0xffu);
        v >>= 8;
    }
    return glyph_builder_add_attribute(builder, node, GLYPH_QTT_ATTR_BINDER_ID,
                                       bytes, 8u, &attr) == GLYPH_STATUS_OK;
}

/* ------------------------------------------------------------------ */
/* VM symbol/constant resolvers                                        */
/* ------------------------------------------------------------------ */

/* Synthetic fixture only: type handles 0,1,3,4 denote matching test
 * constants. Production must look up actual source literals independently. */
static bool fixture_constant(void *ctx, GlyphNodeId node, uint32_t port,
                             GlyphTypeId payload, int64_t *out_value) {
    (void)ctx;
    (void)node;
    (void)port;
    if (!out_value)
        return false;
    *out_value = (int64_t)payload;
    return true;
}

static bool resolve_symbol(void *ctx, uint64_t module_id, uint64_t binder_id,
                           char *symbol, size_t symbol_cap) {
    (void)ctx;
    if (module_id == 0x4141u && binder_id == 1u) {
        snprintf(symbol, symbol_cap, "add");
        return true;
    }
    if (module_id == 0x4141u && binder_id == 2u) {
        snprintf(symbol, symbol_cap, "ge");
        return true;
    }
    return false;
}

static bool vm_call(void *ctx, const char *symbol, const int64_t *args,
                    size_t arg_count, int64_t *result, char *err,
                    size_t err_len) {
    (void)err;
    (void)err_len;
    if (arg_count != 2u)
        return false;
    if (strcmp(symbol, "add") == 0) {
        *result = args[0] + args[1];
        return true;
    }
    if (strcmp(symbol, "ge") == 0) {
        /* Independently execute both arms of the same lowered CFG. */
        *result = (ctx && *(const bool *)ctx) ? 0 :
                  (args[0] >= args[1] ? 1 : 0);
        return true;
    }
    return false;
}

/* Drag extern references into the test archive. */
static void keep_symbols(void) {
    (void)vm_call;
    (void)resolve_symbol;
}

/* Protocol nodes outside the value dependency graph must still prevent an
 * incomplete backend from publishing an artifact that silently erases them. */
static bool test_detached_effect_rejection(const GlyphSchemaRegistry *registry,
                                           const Catalog *catalog) {
    GlyphBuilder *builder = glyph_builder_create(registry);
    if (!builder)
        return false;
    GlyphRegionId root = GLYPH_REGION_INVALID;
    GlyphNodeId function = GLYPH_NODE_INVALID;
    GlyphNodeId literal = GLYPH_NODE_INVALID;
    GlyphNodeId perform = GLYPH_NODE_INVALID;
    GlyphGraph *graph = NULL;
    GlyphPortId result = GLYPH_PORT_INVALID;
    GlyphPortType value = value_type();
    GlyphNodePortGroup groups[] = {{&value, 1u}};
    bool ok = glyph_builder_add_region(builder, &(GlyphRegionDesc){
                  .kind = 0u, .parent = GLYPH_REGION_INVALID,
                  .owner_node = GLYPH_NODE_INVALID}, &root) == GLYPH_STATUS_OK &&
              glyph_builder_add_node(builder, root, catalog->function,
                                     &function) == GLYPH_STATUS_OK &&
              set_source_identity(builder, function) &&
              add_node_instance(builder, root, catalog->literal, groups, 1u,
                                &literal) == GLYPH_STATUS_OK &&
              node_port(builder, literal, 0u, 0u, &result) == GLYPH_STATUS_OK &&
              glyph_builder_add_node(builder, root, catalog->effect_perform,
                                     &perform) == GLYPH_STATUS_OK &&
              add_result_exit(builder, root, result, NULL) &&
              glyph_builder_seal(builder, &graph) == GLYPH_STATUS_OK;
    glyph_builder_destroy(builder);
    if (ok) {
        GlyphVerifyError diagnostic = {0};
        ok = glyph_verify(graph, registry, &diagnostic);
        if (ok) {
            GlyphEmitFunction *output = (GlyphEmitFunction *)(uintptr_t)1u;
            GlyphEmitError emit_error = {0};
            ok = !glyph_emit_lower(graph, registry, function, NULL, NULL,
                                   NULL, NULL, &output, &emit_error) &&
                 output == NULL &&
                 emit_error.code == GLYPH_EMIT_UNSUPPORTED_CORE &&
                 emit_error.node == perform;
        }
    }
    glyph_graph_destroy(graph);
    return ok;
}

/* ------------------------------------------------------------------ */
/* Test                                                                */
/* ------------------------------------------------------------------ */

int main(void) {
    Catalog catalog;
    GlyphSchemaRegistry *registry = glyph_schema_registry_create();
    CHECK(registry, "registry alloc");
    CHECK(register_dialect(registry, &catalog), "dialect registration");
    CHECK(glyph_schema_registry_freeze(registry) == GLYPH_STATUS_OK,
          "dialect freeze");

    GlyphBuilder *builder = glyph_builder_create(registry);
    CHECK(builder, "builder alloc");

    GlyphRegionId root;
    CHECK(glyph_builder_add_region(
              builder,
              &(GlyphRegionDesc){.kind = 0,
                                 .parent = GLYPH_REGION_INVALID,
                                 .owner_node = GLYPH_NODE_INVALID,
                                 .owner_role = 0u},
              &root) == GLYPH_STATUS_OK,
          "root region");

    GlyphNodeId function_node;
    CHECK(glyph_builder_add_node(builder, root, catalog.function,
                                 &function_node) == GLYPH_STATUS_OK,
          "function node");
    CHECK(set_source_identity(builder, function_node), "function identity");

    /* fn(inbuf) -- inbuf is a place (caller frame slot). */
    GlyphPortId param_inbuf;
    CHECK(add_import(builder, root, &(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, &param_inbuf),
          "param import");

    /* global_add via call -> let t = add(4, 3) */
    GlyphNodeId g_add;
    GlyphPortId g_add_result;
    {
        GlyphNodePortGroup groups[] = {{&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u}};
        CHECK(add_node_instance(builder, root, catalog.global, groups, 1u,
                                &g_add) == GLYPH_STATUS_OK,
              "global add node");
        CHECK(node_port(builder, g_add, 0u, 0u, &g_add_result) ==
                  GLYPH_STATUS_OK,
              "global add result");
        CHECK(set_global_identity(builder, g_add, 0x4141u, 1u),
              "global add identity");
    }
    GlyphNodeId lit4;
    GlyphPortId lit4_result;
    GlyphNodeId lit3;
    GlyphPortId lit3_result;
    {
        GlyphPortType t4 = int_value_type(4u);
        GlyphNodePortGroup groups[] = {{&t4, 1u}};
        CHECK(add_node_instance(builder, root, catalog.literal, groups, 1u,
                                &lit4) == GLYPH_STATUS_OK,
              "literal 4");
        CHECK(node_port(builder, lit4, 0u, 0u, &lit4_result) ==
                  GLYPH_STATUS_OK,
              "literal 4 result");
        GlyphPortType t3 = int_value_type(3u);
        groups[0].types = &t3;
        CHECK(add_node_instance(builder, root, catalog.literal, groups, 1u,
                                &lit3) == GLYPH_STATUS_OK,
              "literal 3");
        CHECK(node_port(builder, lit3, 0u, 0u, &lit3_result) ==
                  GLYPH_STATUS_OK,
              "literal 3 result");
    }
    GlyphNodeId apply_add;
    GlyphPortId apply_add_result;
    {
        GlyphPortType operand_types[3] = {value_type(), int_value_type(4u),
                                          int_value_type(3u)};
        GlyphNodePortGroup groups[] = {{operand_types, 3u},
                                       {(GlyphPortType[]){value_type()}, 1u}};
        CHECK(add_node_instance(builder, root, catalog.apply, groups, 2u,
                                &apply_add) == GLYPH_STATUS_OK,
              "apply add");
        GlyphPortId operand0, operand1, operand2, result;
        CHECK(node_port(builder, apply_add, 0u, 0u, &operand0) ==
                  GLYPH_STATUS_OK,
              "apply add operand0");
        CHECK(node_port(builder, apply_add, 0u, 1u, &operand1) ==
                  GLYPH_STATUS_OK,
              "apply add operand1");
        CHECK(node_port(builder, apply_add, 0u, 2u, &operand2) ==
                  GLYPH_STATUS_OK,
              "apply add operand2");
        CHECK(node_port(builder, apply_add, 1u, 0u, &result) ==
                  GLYPH_STATUS_OK,
              "apply add result");
        CHECK(add_edge(builder, root, g_add_result, operand0) &&
                  add_edge(builder, root, lit4_result, operand1) &&
                  add_edge(builder, root, lit3_result, operand2),
              "apply add operands");
        apply_add_result = result;
    }

    GlyphNodeId let_node;
    GlyphPortId let_value_in, let_capture_in, let_result;
    {
        GlyphPortType capture_types[] = {value_type()};
        GlyphNodePortGroup groups[] = {{&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u},
                                       {capture_types, 1u},
                                       {&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u}};
        CHECK(add_node_instance(builder, root, catalog.let, groups, 3u,
                                &let_node) == GLYPH_STATUS_OK,
              "let node");
        CHECK(node_port(builder, let_node, 0u, 0u, &let_value_in) ==
                  GLYPH_STATUS_OK,
              "let value input");
        CHECK(node_port(builder, let_node, 1u, 0u, &let_capture_in) ==
                  GLYPH_STATUS_OK,
              "let capture input");
        CHECK(node_port(builder, let_node, 2u, 0u, &let_result) ==
                  GLYPH_STATUS_OK,
              "let result");
        CHECK(add_edge(builder, root, apply_add_result, let_value_in) &&
                  add_edge(builder, root, param_inbuf, let_capture_in),
              "let value + capture");
    }

    GlyphRegionId let_body;
    GlyphPortId body_inbuf, body_t;
    CHECK(glyph_builder_add_region(
              builder,
              &(GlyphRegionDesc){.kind = 1,
                                 .parent = root,
                                 .owner_node = let_node,
                                 .owner_role = GLYPH_ROLE_BODY},
              &let_body) == GLYPH_STATUS_OK,
          "let body region");
    CHECK(add_import(builder, let_body, &(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, &body_inbuf) &&
              add_bind(builder, let_node, let_body, GLYPH_ROLE_BODY,
                       let_capture_in, body_inbuf),
          "let body inbuf import + bind");
    CHECK(add_import(builder, let_body, &(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, &body_t) &&
              add_bind(builder, let_node, let_body, GLYPH_ROLE_BODY,
                       let_value_in, body_t),
          "let body binder import + bind");

    GlyphPortId ge_result;
    {
        GlyphNodeId g_ge;
        GlyphNodePortGroup groups[] = {{&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u}};
        CHECK(add_node_instance(builder, let_body, catalog.global, groups, 1u,
                                &g_ge) == GLYPH_STATUS_OK,
              "global ge node");
        CHECK(node_port(builder, g_ge, 0u, 0u, &ge_result) ==
                  GLYPH_STATUS_OK,
              "global ge result");
        CHECK(set_global_identity(builder, g_ge, 0x4141u, 2u),
              "global ge identity");
    }
    GlyphPortId lit0_result;
    {
        GlyphPortType t0 = int_value_type(0u);
        GlyphNodePortGroup groups[] = {{&t0, 1u}};
        GlyphNodeId lit0;
        CHECK(add_node_instance(builder, let_body, catalog.literal, groups, 1u,
                                &lit0) == GLYPH_STATUS_OK,
              "literal 0");
        CHECK(node_port(builder, lit0, 0u, 0u, &lit0_result) ==
                  GLYPH_STATUS_OK,
              "literal 0 result");
    }
    GlyphNodeId var_t1, var_t2;
    GlyphPortId var_t1_result, var_t2_result;
    {
        GlyphNodePortGroup groups[] = {{&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u},
                                       {&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u}};
        CHECK(add_node_instance(builder, let_body, catalog.var, groups, 2u,
                                &var_t1) == GLYPH_STATUS_OK,
              "var t1");
        GlyphPortId source, result;
        CHECK(node_port(builder, var_t1, 0u, 0u, &source) ==
                  GLYPH_STATUS_OK &&
                  node_port(builder, var_t1, 1u, 0u, &result) ==
                  GLYPH_STATUS_OK,
              "var t1 ports");
        CHECK(add_edge(builder, let_body, body_t, source), "var t1 source");
        var_t1_result = result;
    }
    GlyphNodeId apply_ge;
    GlyphPortId apply_ge_result;
    {
        GlyphPortType operand_types[3] = {value_type(), value_type(),
                                          int_value_type(0u)};
        GlyphNodePortGroup groups[] = {{operand_types, 3u},
                                       {(GlyphPortType[]){value_type()}, 1u}};
        CHECK(add_node_instance(builder, let_body, catalog.apply, groups, 2u,
                                &apply_ge) == GLYPH_STATUS_OK,
              "apply ge");
        GlyphPortId o0, o1, o2, result;
        CHECK(node_port(builder, apply_ge, 0u, 0u, &o0) == GLYPH_STATUS_OK &&
                  node_port(builder, apply_ge, 0u, 1u, &o1) ==
                  GLYPH_STATUS_OK &&
                  node_port(builder, apply_ge, 0u, 2u, &o2) ==
                  GLYPH_STATUS_OK &&
                  node_port(builder, apply_ge, 1u, 0u, &result) ==
                  GLYPH_STATUS_OK,
              "apply ge ports");
        CHECK(add_edge(builder, let_body, ge_result, o0) &&
                  add_edge(builder, let_body, var_t1_result, o1) &&
                  add_edge(builder, let_body, lit0_result, o2),
              "apply ge operands");
        apply_ge_result = result;
    }

    /* var t2 (the value stored by the write). */
    {
        GlyphNodePortGroup groups[] = {{&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u},
                                       {&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u}};
        CHECK(add_node_instance(builder, let_body, catalog.var, groups, 2u,
                                &var_t2) == GLYPH_STATUS_OK,
              "var t2 node");
        GlyphPortId s1, r1;
        CHECK(node_port(builder, var_t2, 0u, 0u, &s1) == GLYPH_STATUS_OK &&
                  node_port(builder, var_t2, 1u, 0u, &r1) == GLYPH_STATUS_OK,
              "var t2 ports");
        CHECK(add_edge(builder, let_body, body_t, s1), "var t2 source");
        var_t2_result = r1;
    }

    GlyphNodeId write_node;
    GlyphPortId write_result;
    {
        GlyphNodePortGroup groups[] = {{&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u},
                                       {&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u},
                                       {&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u}};
        CHECK(add_node_instance(builder, let_body, catalog.write, groups, 3u,
                                &write_node) == GLYPH_STATUS_OK,
              "write node");
        GlyphPortId base, value_in, result;
        CHECK(node_port(builder, write_node, 0u, 0u, &base) ==
                  GLYPH_STATUS_OK &&
                  node_port(builder, write_node, 1u, 0u, &value_in) ==
                  GLYPH_STATUS_OK &&
                  node_port(builder, write_node, 2u, 0u, &result) ==
                  GLYPH_STATUS_OK,
              "write ports");
        CHECK(add_edge(builder, let_body, body_inbuf, base) &&
                  add_edge(builder, let_body, var_t2_result, value_in),
              "write operands");
        write_result = result;
    }

    GlyphNodeId if_node;
    GlyphPortId if_capture0, if_capture1;
    {
        GlyphPortType capture_types[] = {value_type(), value_type()};
        GlyphNodePortGroup groups[] = {{&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u},
                                       {capture_types, 2u},
                                       {&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u}};
        CHECK(add_node_instance(builder, let_body, catalog.if_node, groups, 3u,
                                &if_node) == GLYPH_STATUS_OK,
              "if node");
        GlyphPortId condition, result;
        CHECK(node_port(builder, if_node, 0u, 0u, &condition) ==
                  GLYPH_STATUS_OK &&
                  node_port(builder, if_node, 1u, 0u, &if_capture0) ==
                  GLYPH_STATUS_OK &&
                  node_port(builder, if_node, 1u, 1u, &if_capture1) ==
                  GLYPH_STATUS_OK &&
                  node_port(builder, if_node, 2u, 0u, &result) ==
                  GLYPH_STATUS_OK,
              "if ports");
        CHECK(add_edge(builder, let_body, apply_ge_result, condition) &&
                  add_edge(builder, let_body, body_inbuf, if_capture0) &&
                  add_edge(builder, let_body, body_t, if_capture1),
              "if operands");
    }

    /* THEN branch: returns var inbuf (reload of the stored place). */
    GlyphRegionId then_region;
    GlyphPortId then_inbuf, then_t, then_exit;
    CHECK(glyph_builder_add_region(
              builder,
              &(GlyphRegionDesc){.kind = 2,
                                 .parent = let_body,
                                 .owner_node = if_node,
                                 .owner_role = GLYPH_ROLE_THEN},
              &then_region) == GLYPH_STATUS_OK,
          "then region");
    CHECK(add_import(builder, then_region, &(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, &then_inbuf) &&
              add_bind(builder, if_node, then_region, GLYPH_ROLE_THEN,
                       if_capture0, then_inbuf),
          "then inbuf import");
    CHECK(add_import(builder, then_region, &(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, &then_t) &&
              add_bind(builder, if_node, then_region, GLYPH_ROLE_THEN,
                       if_capture1, then_t),
          "then t import");
    {
        GlyphNodePortGroup groups[] = {{&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u},
                                       {&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u}};
        GlyphNodeId var;
        GlyphPortId source, result;
        CHECK(add_node_instance(builder, then_region, catalog.var, groups, 2u,
                                &var) == GLYPH_STATUS_OK,
              "then var node");
        CHECK(node_port(builder, var, 0u, 0u, &source) == GLYPH_STATUS_OK &&
                  node_port(builder, var, 1u, 0u, &result) == GLYPH_STATUS_OK,
              "then var ports");
        CHECK(add_edge(builder, then_region, then_inbuf, source),
              "then var source");
        CHECK(add_result_exit(builder, then_region, result, &then_exit),
              "then exit");
    }

    /* ELSE branch: inline lambda u -> add(u, 1), applied to t. The lambda has
     * no captures; its only body import is the parameter u. */
    GlyphRegionId else_region;
    GlyphPortId else_t, else_exit;
    CHECK(glyph_builder_add_region(
              builder,
              &(GlyphRegionDesc){.kind = 2,
                                 .parent = let_body,
                                 .owner_node = if_node,
                                 .owner_role = GLYPH_ROLE_ELSE},
              &else_region) == GLYPH_STATUS_OK,
          "else region");
    CHECK(add_import(builder, else_region, &(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, &else_t) &&
              add_bind(builder, if_node, else_region, GLYPH_ROLE_ELSE,
                       if_capture1, else_t),
          "else t import");

    GlyphNodeId lambda;
    GlyphPortId lambda_result;
    {
        GlyphNodePortGroup groups[] = {{NULL, 0u},
                                       {&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u}};
        CHECK(add_node_instance(builder, else_region, catalog.lambda,
                                groups, 2u, &lambda) == GLYPH_STATUS_OK,
              "lambda node");
        CHECK(node_port(builder, lambda, 1u, 0u, &lambda_result) ==
                  GLYPH_STATUS_OK,
              "lambda result port");
    }
    GlyphRegionId lambda_body;
    GlyphPortId param_import;
    CHECK(glyph_builder_add_region(
              builder,
              &(GlyphRegionDesc){.kind = 3,
                                 .parent = else_region,
                                 .owner_node = lambda,
                                 .owner_role = GLYPH_ROLE_BODY},
              &lambda_body) == GLYPH_STATUS_OK,
          "lambda body region");
    CHECK(add_import(builder, lambda_body, &(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, &param_import),
          "lambda param import (unbound)");
    GlyphNodeId g_add2;
    GlyphPortId g_add2_result;
    {
        GlyphNodePortGroup groups[] = {{&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u}};
        CHECK(add_node_instance(builder, lambda_body, catalog.global,
                                groups, 1u, &g_add2) == GLYPH_STATUS_OK,
              "lambda global add");
        CHECK(node_port(builder, g_add2, 0u, 0u, &g_add2_result) ==
                  GLYPH_STATUS_OK,
              "lambda global add result");
        CHECK(set_global_identity(builder, g_add2, 0x4141u, 1u),
              "lambda global add identity");
    }
    GlyphNodeId var_u;
    GlyphPortId var_u_result;
    {
        GlyphNodePortGroup groups[] = {{&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u},
                                       {&(GlyphPortType){GLYPH_PORT_VALUE, 42u, GLYPH_MULT_UNRESTRICTED,
                                           GLYPH_PHASE_RUNTIME}, 1u}};
        CHECK(add_node_instance(builder, lambda_body, catalog.var, groups,
                                2u, &var_u) == GLYPH_STATUS_OK,
              "lambda var u");
        GlyphPortId source, result;
        CHECK(node_port(builder, var_u, 0u, 0u, &source) ==
                  GLYPH_STATUS_OK &&
                  node_port(builder, var_u, 1u, 0u, &result) ==
                  GLYPH_STATUS_OK,
              "lambda var u ports");
        CHECK(add_edge(builder, lambda_body, param_import, source),
              "lambda var u source");
        var_u_result = result;
    }
    GlyphPortId lit1_result;
    {
        GlyphPortType t1 = int_value_type(1u);
        GlyphNodePortGroup groups[] = {{&t1, 1u}};
        GlyphNodeId lit1;
        CHECK(add_node_instance(builder, lambda_body, catalog.literal,
                                groups, 1u, &lit1) == GLYPH_STATUS_OK,
              "lambda literal 1");
        CHECK(node_port(builder, lit1, 0u, 0u, &lit1_result) ==
                  GLYPH_STATUS_OK,
              "lambda literal 1 result");
    }
    GlyphPortType add2_operand_types[3] = {value_type(), value_type(),
                                           int_value_type(1u)};
    GlyphNodePortGroup apply_groups[] = {{add2_operand_types, 3u},
                                         {(GlyphPortType[]){value_type()}, 1u}};
    GlyphNodeId apply_b;
    GlyphPortId apply_b_result;
    CHECK(add_node_instance(builder, lambda_body, catalog.apply,
                            apply_groups, 2u, &apply_b) ==
              GLYPH_STATUS_OK,
          "lambda apply add");
    GlyphPortId o0, o1, o2;
    CHECK(node_port(builder, apply_b, 0u, 0u, &o0) == GLYPH_STATUS_OK &&
              node_port(builder, apply_b, 0u, 1u, &o1) == GLYPH_STATUS_OK &&
              node_port(builder, apply_b, 0u, 2u, &o2) == GLYPH_STATUS_OK &&
              node_port(builder, apply_b, 1u, 0u, &apply_b_result) ==
              GLYPH_STATUS_OK,
          "lambda apply ports");
    CHECK(add_edge(builder, lambda_body, g_add2_result, o0) &&
              add_edge(builder, lambda_body, var_u_result, o1) &&
              add_edge(builder, lambda_body, lit1_result, o2),
          "lambda apply operands");
    CHECK(add_result_exit(builder, lambda_body, apply_b_result, NULL),
          "lambda exit");

    /* Apply the lambda: apply(lambda.result, t). */
    {
        GlyphPortType l_operand_types[2] = {value_type(), value_type()};
        GlyphNodePortGroup groups[] = {{l_operand_types, 2u},
                                       {(GlyphPortType[]){value_type()}, 1u}};
        GlyphNodeId apply_l;
        GlyphPortId o0, o1, result;
        CHECK(add_node_instance(builder, else_region, catalog.apply, groups, 2u,
                                &apply_l) == GLYPH_STATUS_OK,
              "else apply lambda");
        CHECK(node_port(builder, apply_l, 0u, 0u, &o0) == GLYPH_STATUS_OK &&
                  node_port(builder, apply_l, 0u, 1u, &o1) ==
                  GLYPH_STATUS_OK &&
                  node_port(builder, apply_l, 1u, 0u, &result) ==
                  GLYPH_STATUS_OK,
              "else apply ports");
        CHECK(add_edge(builder, else_region, lambda_result, o0) &&
                  add_edge(builder, else_region, else_t, o1),
              "else apply operands");
        CHECK(add_result_exit(builder, else_region, result, &else_exit),
              "else exit");
    }

    /* Sequence: write; if. */
    GlyphNodeId seq;
    {
        GlyphPortType item_types[2] = {value_type(), value_type()};
        GlyphNodePortGroup groups[] = {{item_types, 2u},
                                       {(GlyphPortType[]){value_type()}, 1u}};
        CHECK(add_node_instance(builder, let_body, catalog.sequence, groups, 2u,
                                &seq) == GLYPH_STATUS_OK,
              "sequence node");
        GlyphPortId i0, i1, result;
        CHECK(node_port(builder, seq, 0u, 0u, &i0) == GLYPH_STATUS_OK &&
                  node_port(builder, seq, 0u, 1u, &i1) == GLYPH_STATUS_OK &&
                  node_port(builder, seq, 1u, 0u, &result) == GLYPH_STATUS_OK,
              "sequence ports");
        GlyphPortId if_result;
        CHECK(node_port(builder, if_node, 2u, 0u, &if_result) ==
                  GLYPH_STATUS_OK,
              "if result port");
        CHECK(add_edge(builder, let_body, write_result, i0) &&
                  add_edge(builder, let_body, if_result, i1),
              "sequence operands");
        CHECK(add_result_exit(builder, let_body, result, NULL), "body exit");
    }

    /* Root exit: let.result. */
    {
        GlyphPortId root_exit_port;
        GlyphExitId exit_id;
        GlyphPortType type = value_type();
        CHECK(glyph_builder_add_exit(builder, root, GLYPH_ROLE_NORMAL_EXIT,
                                     &exit_id) == GLYPH_STATUS_OK,
              "root exit");
        CHECK(glyph_builder_add_exit_port(builder, exit_id, &type,
                                          &root_exit_port) == GLYPH_STATUS_OK,
              "root exit port");
        CHECK(add_edge(builder, root, let_result, root_exit_port),
              "root exit edge");
    }

    GlyphGraph *graph = NULL;
    GlyphStatus st = glyph_builder_seal(builder, &graph);
    CHECK_OK(st, "seal");
    glyph_builder_destroy(builder);

    GlyphVerifyError verify_error;
    CHECK(glyph_verify(graph, registry, &verify_error), "glyph verify: %s",
          glyph_verify_code_name(verify_error.code));

    /* Missing source literal authority is a hard semantic failure. */
    GlyphEmitFunction *emitted = (GlyphEmitFunction *)(uintptr_t)1u;
    GlyphEmitError emit_error = {0};
    CHECK(!glyph_emit_lower(graph, registry, function_node, NULL, NULL,
                            resolve_symbol, NULL, &emitted, &emit_error) &&
              emitted == NULL && emit_error.code == GLYPH_EMIT_UNSUPPORTED_CORE,
          "type identity was incorrectly used as a literal value");
    CHECK(glyph_emit_lower(graph, registry, function_node,
                           fixture_constant, NULL,
                           resolve_symbol, NULL, &emitted, &emit_error),
          "glyph_emit_lower: %s", emit_error.detail);
    CHECK(emitted != NULL, "no emitter function");

    ir_func_t *f = (ir_func_t *)emitted;
    char verify_buf[256];
    CHECK(ir_verify(f, verify_buf, sizeof(verify_buf)), "ir_verify: %s",
          verify_buf);

    /* The first real compiler boundary is verified IR -> verified MIR.
     * Testing only the debug VM cannot establish that the backend accepts
     * the produced control-flow and memory topology. */
    mach_func_t mir = {0};
    char machine_error[512] = {0};
    CHECK(mach_lower_ir(f, &mir, 0u, machine_error,
                        sizeof(machine_error)), "machine lowering: %s",
          machine_error);
    CHECK(mach_verify(&mir, 0u, machine_error, sizeof(machine_error)),
          "machine verifier: %s", machine_error);
    CHECK(mir.block_len >= 3u && mir.inst_len != 0u,
          "machine lowering discarded structured control flow");
    mach_func_free(&mir);

    ir_dump(stdout, f, "glyph_emit_fn");

    /* Execute on the emitter debug VM: locals[0] = &scratch (inbuf place). */
    int64_t scratch = 0;
    int64_t locals[4] = {0};
    locals[0] = (int64_t)(uintptr_t)&scratch;
    ir_eval_result_t result;
    char eval_buf[256];
    CHECK(ir_eval_with_calls(f, locals, 1u, 100000u, &result, vm_call, NULL,
                             eval_buf, sizeof(eval_buf)),
          "ir_eval: %s", eval_buf);
    CHECK(result.returned, "VM did not return");
    fprintf(stdout, "result=%" PRId64 " scratch=%" PRId64 "\n",
            (int64_t)result.result, scratch);
    CHECK((int64_t)result.result == 7, "unexpected result %" PRId64,
          (int64_t)result.result);
    CHECK(scratch == 7, "unexpected scratch store %" PRId64,
          (int64_t)scratch);

    ir_eval_result_free(&result);
    bool force_else = true;
    scratch = 0;
    CHECK(ir_eval_with_calls(f, locals, 1u, 100000u, &result, vm_call,
                             &force_else, eval_buf, sizeof(eval_buf)),
          "ir_eval else arm: %s", eval_buf);
    CHECK(result.returned && result.result == 8 && scratch == 7,
          "else arm was not preserved (result=%" PRId64 ", scratch=%" PRId64 ")",
          (int64_t)result.result, scratch);
    ir_eval_result_free(&result);

    /* Public entry points must reject invalid references and leave no
     * published output, including when the caller passes non-NULL garbage. */
    GlyphEmitFunction *invalid = (GlyphEmitFunction *)(uintptr_t)1u;
    CHECK(!glyph_emit_lower(graph, registry, GLYPH_NODE_INVALID,
                            NULL, NULL, NULL, NULL, &invalid, &emit_error) &&
              invalid == NULL && emit_error.code == GLYPH_EMIT_INVALID_ARGUMENT,
          "invalid entry node was published");
    invalid = (GlyphEmitFunction *)(uintptr_t)1u;
    CHECK(!glyph_emit_lower(graph, NULL, function_node,
                            NULL, NULL, NULL, NULL, &invalid, &emit_error) &&
              invalid == NULL && emit_error.code == GLYPH_EMIT_INVALID_ARGUMENT,
          "unverified registry was published");
    GlyphSchemaRegistry *wrong_registry = glyph_schema_registry_create();
    CHECK(wrong_registry != NULL &&
              glyph_schema_registry_freeze(wrong_registry) == GLYPH_STATUS_OK,
          "wrong registry fixture");
    invalid = (GlyphEmitFunction *)(uintptr_t)1u;
    CHECK(!glyph_emit_lower(graph, wrong_registry, function_node,
                            NULL, NULL, NULL, NULL, &invalid, &emit_error) &&
              invalid == NULL && emit_error.code == GLYPH_EMIT_VERIFICATION_FAILED,
          "mismatched schema digest was not rejected");
    glyph_schema_registry_destroy(wrong_registry);
    CHECK(test_detached_effect_rejection(registry, &catalog),
          "detached effect passed through value-only runtime projection");
    ir_func_free(f);
    glyph_graph_destroy(graph);
    glyph_schema_registry_destroy(registry);
    keep_symbols();
    printf("PASS\n");
    return 0;

fail:
    return 1;
}
