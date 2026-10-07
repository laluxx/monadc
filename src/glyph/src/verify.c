#include "glyph_internal.h"

static void clear_error(GlyphVerifyError *error) {
    if (!error)
        return;
    memset(error, 0, sizeof(*error));
    error->code = GLYPH_VERIFY_OK;
    error->object_kind = GLYPH_OBJECT_NONE;
    error->related_kind = GLYPH_OBJECT_NONE;
    error->object_id = GLYPH_INVALID_ID;
    error->related_id = GLYPH_INVALID_ID;
}

static bool fail(GlyphVerifyError *error,
                 GlyphVerifyCode code,
                 GlyphObjectKind object_kind,
                 uint32_t object_id,
                 GlyphObjectKind related_kind,
                 uint32_t related_id,
                 uint64_t expected,
                 uint64_t actual) {
    if (error) {
        error->code = code;
        error->object_kind = object_kind;
        error->object_id = object_id;
        error->related_kind = related_kind;
        error->related_id = related_id;
        error->expected = expected;
        error->actual = actual;
    }
    return false;
}

static bool child_role_declared(const GlyphSchemaOwned *schema, GlyphRoleId role) {
    if (!schema)
        return false;
    for (uint32_t i = 0; i < schema->child_role_count; ++i)
        if (schema->child_roles[i].role == role)
            return true;
    return false;
}

static bool verify_regions(const GlyphGraph *graph,
                           const GlyphSchemaRegistry *registry,
                           GlyphVerifyError *error) {
    uint32_t roots = 0u;

    for (uint32_t r = 0; r < graph->region_count; ++r) {
        const GlyphRegion *region = &graph->regions[r];
        bool no_parent = region->parent == GLYPH_REGION_INVALID;
        bool no_owner = region->owner_node == GLYPH_NODE_INVALID;

        if (no_parent && no_owner) {
            ++roots;
            continue;
        }
        if (no_parent)
            return fail(error, GLYPH_VERIFY_NONROOT_MISSING_PARENT,
                        GLYPH_OBJECT_REGION, r, GLYPH_OBJECT_NODE,
                        region->owner_node, 0u, 0u);
        if (no_owner)
            return fail(error, GLYPH_VERIFY_NONROOT_MISSING_OWNER,
                        GLYPH_OBJECT_REGION, r, GLYPH_OBJECT_REGION,
                        region->parent, 0u, 0u);
        if (region->parent >= graph->region_count ||
            region->owner_node >= graph->node_count)
            return fail(error, GLYPH_VERIFY_HANDLE_RANGE,
                        GLYPH_OBJECT_REGION, r, GLYPH_OBJECT_NONE,
                        GLYPH_INVALID_ID, 0u, 0u);

        {
            const GlyphNode *owner = &graph->nodes[region->owner_node];
            const GlyphSchemaOwned *schema = glyph_schema_lookup(registry, owner->schema);
            if (owner->region != region->parent)
                return fail(error, GLYPH_VERIFY_REGION_OWNER_MISMATCH,
                            GLYPH_OBJECT_REGION, r, GLYPH_OBJECT_NODE,
                            region->owner_node, region->parent, owner->region);
            if (!schema || !(schema->flags & GLYPH_SCHEMA_STRUCTURED) ||
                !child_role_declared(schema, region->owner_role))
                return fail(error, GLYPH_VERIFY_REGION_OWNER_MISMATCH,
                            GLYPH_OBJECT_REGION, r, GLYPH_OBJECT_SCHEMA,
                            owner->schema, 1u, 0u);
        }
    }

    if (roots != 1u)
        return fail(error, GLYPH_VERIFY_ROOT_REGION_COUNT,
                    GLYPH_OBJECT_GRAPH, 0u, GLYPH_OBJECT_REGION,
                    GLYPH_INVALID_ID, 1u, roots);

    /* Region roles are operation-interface cardinalities. With no flags a
     * declared role is exactly-one; OPTIONAL lowers the minimum to zero and
     * VARIADIC removes the upper bound. This makes structured control shape a
     * verifier fact rather than a builder convention. */
    for (uint32_t n = 0; n < graph->node_count; ++n) {
        const GlyphNode *node = &graph->nodes[n];
        const GlyphSchemaOwned *schema = glyph_schema_lookup(registry, node->schema);
        if (!schema)
            continue; /* node/schema range is diagnosed in the next phase */
        for (uint32_t sr = 0; sr < schema->child_role_count; ++sr) {
            const GlyphSchemaChildRoleOwned *role = &schema->child_roles[sr];
            uint32_t count = 0u;
            for (uint32_t r = 0; r < graph->region_count; ++r)
                if (graph->regions[r].owner_node == n &&
                    graph->regions[r].owner_role == role->role)
                    ++count;
            uint32_t min_count = (role->flags & GLYPH_CHILD_ROLE_OPTIONAL) ? 0u : 1u;
            uint32_t max_count = (role->flags & GLYPH_CHILD_ROLE_VARIADIC)
                ? UINT32_MAX : 1u;
            if (count < min_count)
                return fail(error, GLYPH_VERIFY_CHILD_ROLE_CARDINALITY,
                            GLYPH_OBJECT_NODE, n, GLYPH_OBJECT_SCHEMA,
                            node->schema, min_count, count);
            if (count > max_count)
                return fail(error, GLYPH_VERIFY_CHILD_ROLE_CARDINALITY,
                            GLYPH_OBJECT_NODE, n, GLYPH_OBJECT_SCHEMA,
                            node->schema, max_count, count);
        }
    }
    return true;
}

static bool verify_nodes_and_ports(const GlyphGraph *graph,
                                   const GlyphSchemaRegistry *registry,
                                   GlyphVerifyError *error) {
    for (uint32_t n = 0; n < graph->node_count; ++n) {
        const GlyphNode *node = &graph->nodes[n];
        const GlyphSchemaOwned *schema;
        uint32_t cursor = 0u;

        if (node->region >= graph->region_count)
            return fail(error, GLYPH_VERIFY_NODE_REGION_MISMATCH,
                        GLYPH_OBJECT_NODE, n, GLYPH_OBJECT_REGION,
                        node->region, graph->region_count, node->region);
        schema = glyph_schema_lookup(registry, node->schema);
        if (!schema)
            return fail(error, GLYPH_VERIFY_NODE_SCHEMA_RANGE,
                        GLYPH_OBJECT_NODE, n, GLYPH_OBJECT_SCHEMA,
                        node->schema, registry->count, node->schema);
        if (node->first_port > graph->port_count ||
            node->port_count > graph->port_count - node->first_port)
            return fail(error, GLYPH_VERIFY_HANDLE_RANGE,
                        GLYPH_OBJECT_NODE, n, GLYPH_OBJECT_PORT,
                        node->first_port, graph->port_count, node->first_port);

        for (uint32_t g = 0; g < schema->port_count; ++g) {
            const GlyphSchemaPortOwned *decl = &schema->ports[g];
            uint32_t count = 0u;
            while (cursor + count < node->port_count) {
                GlyphPortId p_id = node->first_port + cursor + count;
                const GlyphPort *port = &graph->ports[p_id];
                if (port->schema_port_ordinal != g)
                    break;
                if (port->schema_port_instance != count)
                    return fail(error, GLYPH_VERIFY_NODE_PORT_SCHEMA_MISMATCH,
                                GLYPH_OBJECT_PORT, p_id, GLYPH_OBJECT_SCHEMA,
                                node->schema, count,
                                port->schema_port_instance);
                ++count;
            }
            if (count < glyph_schema_port_min_count(decl) ||
                count > glyph_schema_port_max_count(decl))
                return fail(error, GLYPH_VERIFY_NODE_PORT_COUNT,
                            GLYPH_OBJECT_NODE, n, GLYPH_OBJECT_SCHEMA,
                            node->schema, glyph_schema_port_min_count(decl), count);

            for (uint32_t i = 0; i < count; ++i) {
                GlyphPortId p_id = node->first_port + cursor + i;
                const GlyphPort *port = &graph->ports[p_id];
                uint32_t expected_ordinal = cursor + i;
                if (port->owner_kind != GLYPH_OWNER_NODE || port->owner != n ||
                    port->region != node->region || port->ordinal != expected_ordinal ||
                    port->boundary_kind != GLYPH_BOUNDARY_NONE ||
                    port->exit_id != GLYPH_EXIT_INVALID)
                    return fail(error, GLYPH_VERIFY_NODE_PORT_SCHEMA_MISMATCH,
                                GLYPH_OBJECT_PORT, p_id, GLYPH_OBJECT_NODE, n,
                                expected_ordinal, port->ordinal);
                if (port->polarity != decl->polarity ||
                    !glyph_schema_port_accepts(decl, &port->type))
                    return fail(error, GLYPH_VERIFY_NODE_PORT_SCHEMA_MISMATCH,
                                GLYPH_OBJECT_PORT, p_id, GLYPH_OBJECT_SCHEMA,
                                node->schema, g, port->schema_port_ordinal);
            }
            cursor += count;
        }
        if (cursor != node->port_count)
            return fail(error, GLYPH_VERIFY_NODE_PORT_COUNT,
                        GLYPH_OBJECT_NODE, n, GLYPH_OBJECT_SCHEMA,
                        node->schema, cursor, node->port_count);
    }

    for (uint32_t p = 0; p < graph->port_count; ++p) {
        const GlyphPort *port = &graph->ports[p];
        if (port->owner_kind == GLYPH_OWNER_NODE) {
            if (port->owner >= graph->node_count)
                return fail(error, GLYPH_VERIFY_PORT_OWNER_RANGE,
                            GLYPH_OBJECT_PORT, p, GLYPH_OBJECT_NODE,
                            port->owner, graph->node_count, port->owner);
            if (graph->nodes[port->owner].region != port->region)
                return fail(error, GLYPH_VERIFY_PORT_OWNER_REGION_MISMATCH,
                            GLYPH_OBJECT_PORT, p, GLYPH_OBJECT_NODE,
                            port->owner, graph->nodes[port->owner].region,
                            port->region);
        } else if (port->owner_kind == GLYPH_OWNER_REGION) {
            if (port->owner >= graph->region_count || port->owner != port->region)
                return fail(error, GLYPH_VERIFY_PORT_OWNER_RANGE,
                            GLYPH_OBJECT_PORT, p, GLYPH_OBJECT_REGION,
                            port->owner, graph->region_count, port->owner);
            if (port->schema_port_ordinal != GLYPH_INVALID_ID ||
                port->schema_port_instance != GLYPH_INVALID_ID)
                return fail(error, GLYPH_VERIFY_NODE_PORT_SCHEMA_MISMATCH,
                            GLYPH_OBJECT_PORT, p, GLYPH_OBJECT_REGION,
                            port->region, GLYPH_INVALID_ID,
                            port->schema_port_ordinal);
            if (port->boundary_kind == GLYPH_BOUNDARY_IMPORT &&
                port->polarity != GLYPH_PORT_OUT)
                return fail(error, GLYPH_VERIFY_REGION_IMPORT_POLARITY,
                            GLYPH_OBJECT_PORT, p, GLYPH_OBJECT_REGION,
                            port->region, GLYPH_PORT_OUT, port->polarity);
            if (port->boundary_kind == GLYPH_BOUNDARY_EXIT &&
                port->polarity != GLYPH_PORT_IN)
                return fail(error, GLYPH_VERIFY_REGION_EXIT_POLARITY,
                            GLYPH_OBJECT_PORT, p, GLYPH_OBJECT_REGION,
                            port->region, GLYPH_PORT_IN, port->polarity);
            if (port->boundary_kind == GLYPH_BOUNDARY_NONE)
                return fail(error, GLYPH_VERIFY_PORT_OWNER_RANGE,
                            GLYPH_OBJECT_PORT, p, GLYPH_OBJECT_REGION,
                            port->region, GLYPH_BOUNDARY_IMPORT,
                            GLYPH_BOUNDARY_NONE);
        } else {
            return fail(error, GLYPH_VERIFY_PORT_OWNER_RANGE,
                        GLYPH_OBJECT_PORT, p, GLYPH_OBJECT_NONE,
                        GLYPH_INVALID_ID, 0u, port->owner_kind);
        }
    }
    return true;
}

static bool verify_exits(const GlyphGraph *graph, GlyphVerifyError *error) {
    for (uint32_t x = 0; x < graph->exit_count; ++x) {
        const GlyphExit *exit = &graph->exits[x];
        if (exit->region >= graph->region_count)
            return fail(error, GLYPH_VERIFY_EXIT_REGION_RANGE,
                        GLYPH_OBJECT_EXIT, x, GLYPH_OBJECT_REGION,
                        exit->region, graph->region_count, exit->region);
        if (exit->port_count == 0u)
            continue;
        if (exit->first_port > graph->port_count ||
            exit->port_count > graph->port_count - exit->first_port)
            return fail(error, GLYPH_VERIFY_HANDLE_RANGE,
                        GLYPH_OBJECT_EXIT, x, GLYPH_OBJECT_PORT,
                        exit->first_port, graph->port_count, exit->first_port);
        for (uint32_t i = 0; i < exit->port_count; ++i) {
            GlyphPortId p_id = exit->first_port + i;
            const GlyphPort *p = &graph->ports[p_id];
            if (p->owner_kind != GLYPH_OWNER_REGION ||
                p->owner != exit->region || p->region != exit->region ||
                p->boundary_kind != GLYPH_BOUNDARY_EXIT ||
                p->exit_id != x || p->ordinal != i)
                return fail(error, GLYPH_VERIFY_EXIT_PORT_MISMATCH,
                            GLYPH_OBJECT_EXIT, x, GLYPH_OBJECT_PORT, p_id,
                            i, p->ordinal);
        }
    }
    return true;
}

static bool verify_blob_objects(const GlyphGraph *graph, GlyphVerifyError *error) {
    for (uint32_t i = 0; i < graph->attribute_count; ++i) {
        const GlyphAttribute *a = &graph->attributes[i];
        if (a->node >= graph->node_count || a->data_offset > graph->blob_size ||
            a->data_size > graph->blob_size - a->data_offset)
            return fail(error, GLYPH_VERIFY_HANDLE_RANGE,
                        GLYPH_OBJECT_ATTRIBUTE, i, GLYPH_OBJECT_NODE,
                        a->node, graph->blob_size,
                        (uint64_t)a->data_offset + a->data_size);
    }
    for (uint32_t i = 0; i < graph->proof_count; ++i) {
        const GlyphProofObject *p = &graph->proofs[i];
        if (p->data_offset > graph->blob_size ||
            p->data_size > graph->blob_size - p->data_offset)
            return fail(error, GLYPH_VERIFY_HANDLE_RANGE,
                        GLYPH_OBJECT_PROOF, i, GLYPH_OBJECT_NONE,
                        GLYPH_INVALID_ID, graph->blob_size,
                        (uint64_t)p->data_offset + p->data_size);
    }
    return true;
}

static bool verify_edges_and_multiplicity(const GlyphGraph *graph,
                                          GlyphVerifyError *error) {
    uint32_t *producer = NULL;
    uint32_t *consumer = NULL;
    bool ok = false;

    if (graph->port_count) {
        producer = (uint32_t *)calloc(graph->port_count, sizeof(uint32_t));
        consumer = (uint32_t *)calloc(graph->port_count, sizeof(uint32_t));
        if (!producer || !consumer) {
            fail(error, GLYPH_VERIFY_ALLOCATION_FAILURE,
                 GLYPH_OBJECT_GRAPH, 0u, GLYPH_OBJECT_NONE,
                 GLYPH_INVALID_ID, 0u, 0u);
            goto done;
        }
    }

    for (uint32_t e = 0; e < graph->edge_count; ++e) {
        const GlyphEdge *edge = &graph->edges[e];
        const GlyphPort *source;

        if (edge->region >= graph->region_count) {
            fail(error, GLYPH_VERIFY_EDGE_REGION_RANGE,
                 GLYPH_OBJECT_EDGE, e, GLYPH_OBJECT_REGION, edge->region,
                 graph->region_count, edge->region);
            goto done;
        }
        if (edge->source >= graph->port_count) {
            fail(error, GLYPH_VERIFY_EDGE_SOURCE_RANGE,
                 GLYPH_OBJECT_EDGE, e, GLYPH_OBJECT_PORT, edge->source,
                 graph->port_count, edge->source);
            goto done;
        }
        if (edge->target_count == 0u || edge->first_target > graph->edge_target_count ||
            edge->target_count > graph->edge_target_count - edge->first_target) {
            fail(error, GLYPH_VERIFY_EDGE_TARGET_RANGE,
                 GLYPH_OBJECT_EDGE, e, GLYPH_OBJECT_PORT, edge->first_target,
                 graph->edge_target_count, edge->target_count);
            goto done;
        }

        source = &graph->ports[edge->source];
        if (source->polarity != GLYPH_PORT_OUT) {
            fail(error, GLYPH_VERIFY_EDGE_SOURCE_POLARITY,
                 GLYPH_OBJECT_EDGE, e, GLYPH_OBJECT_PORT, edge->source,
                 GLYPH_PORT_OUT, source->polarity);
            goto done;
        }
        if (source->region != edge->region) {
            fail(error, GLYPH_VERIFY_EDGE_CROSSES_REGION,
                 GLYPH_OBJECT_EDGE, e, GLYPH_OBJECT_PORT, edge->source,
                 edge->region, source->region);
            goto done;
        }
        if (consumer[edge->source] > UINT32_MAX - edge->target_count) {
            fail(error, GLYPH_VERIFY_INTERNAL_INCONSISTENCY,
                 GLYPH_OBJECT_EDGE, e, GLYPH_OBJECT_PORT, edge->source,
                 UINT32_MAX, (uint64_t)consumer[edge->source] + edge->target_count);
            goto done;
        }
        consumer[edge->source] += edge->target_count;

        for (uint32_t i = 0; i < edge->target_count; ++i) {
            GlyphPortId target_id = graph->edge_targets[edge->first_target + i];
            const GlyphPort *target;
            if (target_id >= graph->port_count) {
                fail(error, GLYPH_VERIFY_EDGE_TARGET_RANGE,
                     GLYPH_OBJECT_EDGE, e, GLYPH_OBJECT_PORT, target_id,
                     graph->port_count, target_id);
                goto done;
            }
            target = &graph->ports[target_id];
            if (target->polarity != GLYPH_PORT_IN) {
                fail(error, GLYPH_VERIFY_EDGE_TARGET_POLARITY,
                     GLYPH_OBJECT_EDGE, e, GLYPH_OBJECT_PORT, target_id,
                     GLYPH_PORT_IN, target->polarity);
                goto done;
            }
            if (target->region != edge->region) {
                fail(error, GLYPH_VERIFY_EDGE_CROSSES_REGION,
                     GLYPH_OBJECT_EDGE, e, GLYPH_OBJECT_PORT, target_id,
                     edge->region, target->region);
                goto done;
            }
            if (source->type.phase == GLYPH_PHASE_ERASED &&
                source->type.sort == GLYPH_PORT_PROOF &&
                (target->type.phase != GLYPH_PHASE_ERASED ||
                 target->type.sort != GLYPH_PORT_PROOF)) {
                fail(error, GLYPH_VERIFY_ERASURE_ESCAPE,
                     GLYPH_OBJECT_EDGE, e, GLYPH_OBJECT_PORT, target_id,
                     GLYPH_PHASE_ERASED, target->type.phase);
                goto done;
            }
            if (!glyph_port_type_equal(&source->type, &target->type)) {
                fail(error, GLYPH_VERIFY_EDGE_TYPE_MISMATCH,
                     GLYPH_OBJECT_EDGE, e, GLYPH_OBJECT_PORT, target_id,
                     edge->source, target_id);
                goto done;
            }
            if (producer[target_id] == UINT32_MAX) {
                fail(error, GLYPH_VERIFY_INTERNAL_INCONSISTENCY,
                     GLYPH_OBJECT_PORT, target_id, GLYPH_OBJECT_EDGE, e,
                     UINT32_MAX, UINT32_MAX);
                goto done;
            }
            ++producer[target_id];
        }
    }

    for (uint32_t p = 0; p < graph->port_count; ++p) {
        const GlyphPort *port = &graph->ports[p];
        if (port->polarity == GLYPH_PORT_IN && producer[p] != 1u) {
            fail(error, GLYPH_VERIFY_INPUT_PRODUCER_COUNT,
                 GLYPH_OBJECT_PORT, p, GLYPH_OBJECT_NONE, GLYPH_INVALID_ID,
                 1u, producer[p]);
            goto done;
        }
        if (port->polarity == GLYPH_PORT_OUT) {
            if (port->type.multiplicity == GLYPH_MULT_LINEAR && consumer[p] != 1u) {
                fail(error, GLYPH_VERIFY_LINEAR_CONSUMER_COUNT,
                     GLYPH_OBJECT_PORT, p, GLYPH_OBJECT_NONE, GLYPH_INVALID_ID,
                     1u, consumer[p]);
                goto done;
            }
            if (port->type.multiplicity == GLYPH_MULT_AFFINE && consumer[p] > 1u) {
                fail(error, GLYPH_VERIFY_AFFINE_CONSUMER_COUNT,
                     GLYPH_OBJECT_PORT, p, GLYPH_OBJECT_NONE, GLYPH_INVALID_ID,
                     1u, consumer[p]);
                goto done;
            }
        }
    }

    ok = true;
done:
    free(producer);
    free(consumer);
    return ok;
}

static bool verify_bindings(const GlyphGraph *graph,
                            const GlyphSchemaRegistry *registry,
                            GlyphVerifyError *error) {
    for (uint32_t i = 0; i < graph->binding_count; ++i) {
        const GlyphBoundaryBinding *b = &graph->bindings[i];
        const GlyphNode *owner;
        const GlyphRegion *child;
        const GlyphPort *parent_port;
        const GlyphPort *child_port;
        const GlyphSchemaOwned *schema;

        if ((unsigned)b->kind > (unsigned)GLYPH_BIND_EXPORT ||
            b->parent_node >= graph->node_count ||
            b->child_region >= graph->region_count ||
            b->parent_port >= graph->port_count || b->child_port >= graph->port_count)
            return fail(error, GLYPH_VERIFY_BINDING_RANGE,
                        GLYPH_OBJECT_BOUNDARY_BINDING, i, GLYPH_OBJECT_NONE,
                        GLYPH_INVALID_ID, 0u, 0u);

        owner = &graph->nodes[b->parent_node];
        child = &graph->regions[b->child_region];
        parent_port = &graph->ports[b->parent_port];
        child_port = &graph->ports[b->child_port];
        schema = glyph_schema_lookup(registry, owner->schema);

        if (child->owner_node != b->parent_node || child->parent != owner->region)
            return fail(error, GLYPH_VERIFY_BINDING_OWNER_MISMATCH,
                        GLYPH_OBJECT_BOUNDARY_BINDING, i, GLYPH_OBJECT_REGION,
                        b->child_region, b->parent_node, child->owner_node);
        if (child->owner_role != b->child_role ||
            !child_role_declared(schema, b->child_role))
            return fail(error, GLYPH_VERIFY_BINDING_ROLE_MISMATCH,
                        GLYPH_OBJECT_BOUNDARY_BINDING, i, GLYPH_OBJECT_REGION,
                        b->child_region, child->owner_role, b->child_role);
        if (parent_port->owner_kind != GLYPH_OWNER_NODE ||
            parent_port->owner != b->parent_node ||
            child_port->owner_kind != GLYPH_OWNER_REGION ||
            child_port->owner != b->child_region)
            return fail(error, GLYPH_VERIFY_BINDING_OWNER_MISMATCH,
                        GLYPH_OBJECT_BOUNDARY_BINDING, i, GLYPH_OBJECT_PORT,
                        b->child_port, b->child_region, child_port->owner);

        if (b->kind == GLYPH_BIND_IMPORT) {
            if (parent_port->polarity != GLYPH_PORT_IN ||
                child_port->polarity != GLYPH_PORT_OUT ||
                child_port->boundary_kind != GLYPH_BOUNDARY_IMPORT)
                return fail(error, GLYPH_VERIFY_BINDING_DIRECTION,
                            GLYPH_OBJECT_BOUNDARY_BINDING, i,
                            GLYPH_OBJECT_PORT, b->child_port,
                            GLYPH_BOUNDARY_IMPORT, child_port->boundary_kind);
        } else {
            if (parent_port->polarity != GLYPH_PORT_OUT ||
                child_port->polarity != GLYPH_PORT_IN ||
                child_port->boundary_kind != GLYPH_BOUNDARY_EXIT)
                return fail(error, GLYPH_VERIFY_BINDING_DIRECTION,
                            GLYPH_OBJECT_BOUNDARY_BINDING, i,
                            GLYPH_OBJECT_PORT, b->child_port,
                            GLYPH_BOUNDARY_EXIT, child_port->boundary_kind);
        }
        if (!glyph_port_type_equal(&parent_port->type, &child_port->type))
            return fail(error, GLYPH_VERIFY_BINDING_TYPE_MISMATCH,
                        GLYPH_OBJECT_BOUNDARY_BINDING, i,
                        GLYPH_OBJECT_PORT, b->child_port,
                        b->parent_port, b->child_port);
    }
    return true;
}

static uint32_t child_interface_binding_count(const GlyphGraph *graph,
                                              GlyphRegionId child) {
    uint32_t count = 0u;
    for (uint32_t i = 0; i < graph->binding_count; ++i)
        if (graph->bindings[i].child_region == child)
            ++count;
    return count;
}

static bool child_interface_contains(const GlyphGraph *graph,
                                     GlyphRegionId child,
                                     GlyphBindingKind kind,
                                     GlyphPortId parent_port) {
    for (uint32_t i = 0; i < graph->binding_count; ++i) {
        const GlyphBoundaryBinding *b = &graph->bindings[i];
        if (b->child_region == child && b->kind == kind &&
            b->parent_port == parent_port)
            return true;
    }
    return false;
}

/*
 * Some structured operations describe mutually exclusive alternatives or
 * protocol arms.  Cardinality alone is not sufficient for them: every arm
 * must cross the same authority/value boundary.  The schema opts into this
 * stronger invariant with GLYPH_SCHEMA_UNIFORM_CHILD_INTERFACE.
 *
 * The comparison is deliberately expressed in parent-port identity rather
 * than child-port order.  Child regions remain free to order their imports and
 * exits independently, while the parent operation is the canonical join
 * interface.  Duplicate mappings are rejected so the relation is a set, not a
 * bag that can accidentally duplicate linear authority.
 */
static bool verify_uniform_child_interfaces(
    const GlyphGraph *graph, const GlyphSchemaRegistry *registry,
    GlyphVerifyError *error) {
    for (uint32_t n = 0; n < graph->node_count; ++n) {
        const GlyphNode *node = &graph->nodes[n];
        const GlyphSchemaOwned *schema = glyph_schema_lookup(registry, node->schema);
        if (!schema || !(schema->flags & GLYPH_SCHEMA_UNIFORM_CHILD_INTERFACE))
            continue;

        GlyphRegionId baseline = GLYPH_REGION_INVALID;
        for (uint32_t r = 0; r < graph->region_count; ++r) {
            if (graph->regions[r].owner_node != n)
                continue;
            if (baseline == GLYPH_REGION_INVALID) {
                baseline = r;
                continue;
            }
        }
        if (baseline == GLYPH_REGION_INVALID)
            continue; /* role cardinality reports required missing children */

        /* First reject duplicate (kind,parent-port) mappings in every child. */
        for (uint32_t r = 0; r < graph->region_count; ++r) {
            if (graph->regions[r].owner_node != n)
                continue;
            for (uint32_t i = 0; i < graph->binding_count; ++i) {
                const GlyphBoundaryBinding *a = &graph->bindings[i];
                if (a->child_region != r)
                    continue;
                for (uint32_t j = i + 1u; j < graph->binding_count; ++j) {
                    const GlyphBoundaryBinding *b = &graph->bindings[j];
                    if (b->child_region == r && b->kind == a->kind &&
                        b->parent_port == a->parent_port)
                        return fail(error, GLYPH_VERIFY_CHILD_INTERFACE_DUPLICATE,
                                    GLYPH_OBJECT_REGION, r,
                                    GLYPH_OBJECT_PORT, a->parent_port,
                                    1u, 2u);
                }
            }
        }

        uint32_t baseline_count = child_interface_binding_count(graph, baseline);
        for (uint32_t r = 0; r < graph->region_count; ++r) {
            if (r == baseline || graph->regions[r].owner_node != n)
                continue;
            uint32_t count = child_interface_binding_count(graph, r);
            if (count != baseline_count)
                return fail(error, GLYPH_VERIFY_CHILD_INTERFACE_MISMATCH,
                            GLYPH_OBJECT_REGION, r,
                            GLYPH_OBJECT_REGION, baseline,
                            baseline_count, count);
            for (uint32_t i = 0; i < graph->binding_count; ++i) {
                const GlyphBoundaryBinding *b = &graph->bindings[i];
                if (b->child_region != baseline)
                    continue;
                if (!child_interface_contains(graph, r, b->kind, b->parent_port))
                    return fail(error, GLYPH_VERIFY_CHILD_INTERFACE_MISMATCH,
                                GLYPH_OBJECT_REGION, r,
                                GLYPH_OBJECT_PORT, b->parent_port,
                                (uint64_t)b->kind + 1u, 0u);
            }
        }
    }
    return true;
}

bool glyph_verify(const GlyphGraph *graph,
                  const GlyphSchemaRegistry *registry,
                  GlyphVerifyError *error) {
    clear_error(error);
    if (!graph || !registry)
        return fail(error, GLYPH_VERIFY_HANDLE_RANGE, GLYPH_OBJECT_GRAPH, 0u,
                    GLYPH_OBJECT_NONE, GLYPH_INVALID_ID, 1u, 0u);
    if (!registry->frozen)
        return fail(error, GLYPH_VERIFY_SCHEMA_REGISTRY_NOT_FROZEN,
                    GLYPH_OBJECT_SCHEMA, 0u, GLYPH_OBJECT_NONE,
                    GLYPH_INVALID_ID, 1u, 0u);
    if (memcmp(graph->schema_digest, registry->digest, GLYPH_SHA256_SIZE) != 0)
        return fail(error, GLYPH_VERIFY_SCHEMA_DIGEST_MISMATCH,
                    GLYPH_OBJECT_GRAPH, 0u, GLYPH_OBJECT_SCHEMA, 0u, 0u, 0u);
    if (!verify_regions(graph, registry, error))
        return false;
    if (!verify_nodes_and_ports(graph, registry, error))
        return false;
    if (!verify_exits(graph, error))
        return false;
    if (!verify_blob_objects(graph, error))
        return false;
    if (!verify_edges_and_multiplicity(graph, error))
        return false;
    if (!verify_bindings(graph, registry, error))
        return false;
    if (!verify_uniform_child_interfaces(graph, registry, error))
        return false;
    return true;
}
