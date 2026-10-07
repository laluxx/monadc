#include "glyph/glyph_render.h"
#include "glyph_internal.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static GlyphStatus render_write(const GlyphRenderWriter *writer,
                                const char *bytes,
                                size_t size) {
    if (!writer || !writer->write || (!bytes && size != 0u))
        return GLYPH_STATUS_INVALID_ARGUMENT;
    return writer->write(writer->context, bytes, size);
}

static GlyphStatus render_printf(const GlyphRenderWriter *writer,
                                 const char *fmt, ...) {
    char stack[256];
    va_list ap;
    va_list copy;
    int n;
    char *heap = NULL;
    GlyphStatus st;

    va_start(ap, fmt);
    va_copy(copy, ap);
    n = vsnprintf(stack, sizeof(stack), fmt, ap);
    va_end(ap);
    if (n < 0) {
        va_end(copy);
        return GLYPH_STATUS_INVALID_ARGUMENT;
    }
    if ((size_t)n < sizeof(stack)) {
        va_end(copy);
        return render_write(writer, stack, (size_t)n);
    }
    if ((size_t)n == SIZE_MAX) {
        va_end(copy);
        return GLYPH_STATUS_OVERFLOW;
    }
    heap = (char *)malloc((size_t)n + 1u);
    if (!heap) {
        va_end(copy);
        return GLYPH_STATUS_OUT_OF_MEMORY;
    }
    if (vsnprintf(heap, (size_t)n + 1u, fmt, copy) != n) {
        va_end(copy);
        free(heap);
        return GLYPH_STATUS_INVALID_ARGUMENT;
    }
    va_end(copy);
    st = render_write(writer, heap, (size_t)n);
    free(heap);
    return st;
}

static const char *sort_name(GlyphPortSort sort) {
    switch (sort) {
    case GLYPH_PORT_VALUE: return "val";
    case GLYPH_PORT_STATE: return "state";
    case GLYPH_PORT_CAPABILITY: return "cap";
    case GLYPH_PORT_LOAN: return "loan";
    case GLYPH_PORT_EFFECT: return "fx";
    case GLYPH_PORT_RESUMPTION: return "resume";
    case GLYPH_PORT_PROOF: return "proof";
    }
    return "?";
}

static const char *polarity_name(GlyphPolarity polarity) {
    return polarity == GLYPH_PORT_IN ? "in" : "out";
}

static const char *multiplicity_name(GlyphMultiplicity multiplicity) {
    switch (multiplicity) {
    case GLYPH_MULT_UNRESTRICTED: return "unrestricted";
    case GLYPH_MULT_AFFINE: return "affine";
    case GLYPH_MULT_LINEAR: return "linear";
    }
    return "?";
}

static const char *phase_name(GlyphPhase phase) {
    return phase == GLYPH_PHASE_RUNTIME ? "runtime" : "erased";
}

static const char *port_name(const GlyphGraph *graph,
                             const GlyphSchemaRegistry *registry,
                             GlyphPortId port,
                             char *scratch,
                             size_t scratch_size) {
    const GlyphPort *p;
    if (!graph || port >= graph->port_count || !scratch || scratch_size == 0u)
        return "?";
    p = &graph->ports[port];
    if (p->owner_kind == GLYPH_OWNER_NODE && p->owner < graph->node_count) {
        const GlyphNode *node = &graph->nodes[p->owner];
        const GlyphSchemaOwned *schema = glyph_schema_lookup(registry, node->schema);
        if (schema && p->ordinal < schema->port_count)
            return schema->ports[p->ordinal].name;
    }
    if (p->boundary_kind == GLYPH_BOUNDARY_IMPORT) {
        (void)snprintf(scratch, scratch_size, "import%u", p->ordinal);
        return scratch;
    }
    if (p->boundary_kind == GLYPH_BOUNDARY_EXIT) {
        (void)snprintf(scratch, scratch_size, "exit%u", p->ordinal);
        return scratch;
    }
    (void)snprintf(scratch, scratch_size, "port%u", p->ordinal);
    return scratch;
}

static GlyphStatus render_hash(const GlyphRenderWriter *writer,
                               const uint8_t hash[GLYPH_SHA256_SIZE]) {
    static const char hex[] = "0123456789abcdef";
    char out[GLYPH_SHA256_SIZE * 2u];
    for (size_t i = 0; i < GLYPH_SHA256_SIZE; ++i) {
        out[i * 2u] = hex[hash[i] >> 4];
        out[i * 2u + 1u] = hex[hash[i] & 15u];
    }
    return render_write(writer, out, sizeof(out));
}

static GlyphStatus verify_for_render(const GlyphGraph *graph,
                                     const GlyphSchemaRegistry *registry,
                                     GlyphVerifyError *verify_error) {
    GlyphVerifyError local;
    if (!verify_error)
        verify_error = &local;
    memset(verify_error, 0, sizeof(*verify_error));
    return glyph_verify(graph, registry, verify_error)
               ? GLYPH_STATUS_OK
               : GLYPH_STATUS_VERIFY_FAILED;
}

GlyphStatus glyph_render_text(const GlyphGraph *graph,
                              const GlyphSchemaRegistry *registry,
                              const GlyphRenderWriter *writer,
                              GlyphVerifyError *verify_error) {
    GlyphStatus st;
    if (!graph || !registry || !writer || !writer->write)
        return GLYPH_STATUS_INVALID_ARGUMENT;
    st = verify_for_render(graph, registry, verify_error);
    if (st != GLYPH_STATUS_OK)
        return st;

    st = render_write(writer, "glyph-v0.5 exact=", sizeof("glyph-v0.5 exact=") - 1u);
    if (st != GLYPH_STATUS_OK)
        return st;
    st = render_hash(writer, graph->exact_hash);
    if (st != GLYPH_STATUS_OK)
        return st;
    st = render_printf(writer, " regions=%u nodes=%u ports=%u edges=%u\n",
                       graph->region_count, graph->node_count,
                       graph->port_count, graph->edge_count);
    if (st != GLYPH_STATUS_OK)
        return st;

    for (uint32_t r = 0; r < graph->region_count; ++r) {
        const GlyphRegion *region = &graph->regions[r];
        st = render_printf(writer,
                           "region r%u kind=%u parent=%s owner=%s role=%llu\n",
                           r, region->kind,
                           region->parent == GLYPH_REGION_INVALID ? "-" : "set",
                           region->owner_node == GLYPH_NODE_INVALID ? "-" : "set",
                           (unsigned long long)region->owner_role);
        if (st != GLYPH_STATUS_OK)
            return st;
        if (region->parent != GLYPH_REGION_INVALID) {
            st = render_printf(writer, "  parent-id=r%u owner-id=n%u\n",
                               region->parent, region->owner_node);
            if (st != GLYPH_STATUS_OK)
                return st;
        }

        /* Caches are explicitly outside the TCB; render from arenas directly. */
        for (uint32_t nid = 0; nid < graph->node_count; ++nid) {
            const GlyphNode *node = &graph->nodes[nid];
            const GlyphSchemaOwned *schema;
            if (node->region != r)
                continue;
            schema = glyph_schema_lookup(registry, node->schema);
            st = render_printf(writer, "  node n%u schema=%s\n", nid,
                               schema ? schema->name : "<invalid>");
            if (st != GLYPH_STATUS_OK)
                return st;
            if (graph->sources && graph->sources[nid].present) {
                const GlyphSourceIdentity *source = &graph->sources[nid].value;
                st = render_printf(writer,
                                   "    source module=%llu typed=%llu range=%u..%u\n",
                                   (unsigned long long)source->module_fingerprint,
                                   (unsigned long long)source->typed_core_fingerprint,
                                   source->source_begin, source->source_end);
                if (st != GLYPH_STATUS_OK)
                    return st;
            }
            for (uint32_t p = 0; p < node->port_count; ++p) {
                GlyphPortId pid = node->first_port + p;
                const GlyphPort *port = &graph->ports[pid];
                char scratch[32];
                const char *name = port_name(graph, registry, pid, scratch,
                                             sizeof(scratch));
                st = render_printf(writer,
                                   "    port p%u %s %s.%s payload=%llu mult=%s phase=%s\n",
                                   pid, polarity_name(port->polarity),
                                   sort_name(port->type.sort), name,
                                   (unsigned long long)port->type.payload,
                                   multiplicity_name(port->type.multiplicity),
                                   phase_name(port->type.phase));
                if (st != GLYPH_STATUS_OK)
                    return st;
            }
        }

        for (uint32_t pid = 0; pid < graph->port_count; ++pid) {
            const GlyphPort *port = &graph->ports[pid];
            char scratch[32];
            const char *name;
            if (port->owner_kind != GLYPH_OWNER_REGION || port->region != r)
                continue;
            name = port_name(graph, registry, pid, scratch, sizeof(scratch));
            st = render_printf(writer,
                               "  boundary p%u %s %s.%s payload=%llu mult=%s phase=%s\n",
                               pid, polarity_name(port->polarity),
                               sort_name(port->type.sort), name,
                               (unsigned long long)port->type.payload,
                               multiplicity_name(port->type.multiplicity),
                               phase_name(port->type.phase));
            if (st != GLYPH_STATUS_OK)
                return st;
        }

        for (uint32_t xid = 0; xid < graph->exit_count; ++xid) {
            const GlyphExit *exit = &graph->exits[xid];
            if (exit->region != r)
                continue;
            st = render_printf(writer, "  exit x%u role=%llu ports=%u..%u\n",
                               xid, (unsigned long long)exit->role,
                               exit->first_port, exit->first_port + exit->port_count);
            if (st != GLYPH_STATUS_OK)
                return st;
        }

        for (uint32_t eid = 0; eid < graph->edge_count; ++eid) {
            const GlyphEdge *edge = &graph->edges[eid];
            if (edge->region != r)
                continue;
            st = render_printf(writer, "  edge e%u p%u ->", eid, edge->source);
            if (st != GLYPH_STATUS_OK)
                return st;
            for (uint32_t t = 0; t < edge->target_count; ++t) {
                st = render_printf(writer, "%s p%u", t ? "," : "",
                                   graph->edge_targets[edge->first_target + t]);
                if (st != GLYPH_STATUS_OK)
                    return st;
            }
            st = render_printf(writer, " role=%llu\n",
                               (unsigned long long)edge->role);
            if (st != GLYPH_STATUS_OK)
                return st;
        }
    }

    for (uint32_t i = 0; i < graph->binding_count; ++i) {
        const GlyphBoundaryBinding *b = &graph->bindings[i];
        st = render_printf(writer,
                           "binding b%u %s n%u:p%u <-> r%u:p%u role=%llu\n",
                           i, b->kind == GLYPH_BIND_IMPORT ? "import" : "export",
                           b->parent_node, b->parent_port,
                           b->child_region, b->child_port,
                           (unsigned long long)b->child_role);
        if (st != GLYPH_STATUS_OK)
            return st;
    }
    return GLYPH_STATUS_OK;
}

static GlyphStatus dot_escaped(const GlyphRenderWriter *writer, const char *s) {
    if (!s)
        return render_write(writer, "?", sizeof("?") - 1u);
    for (const unsigned char *p = (const unsigned char *)s; *p; ++p) {
        char c = (char)*p;
        if (c == '"' || c == '\\') {
            GlyphStatus st = render_write(writer, "\\", sizeof("\\") - 1u);
            if (st != GLYPH_STATUS_OK)
                return st;
        }
        if (c == '\n' || c == '\r')
            c = ' ';
        {
            GlyphStatus st = render_write(writer, &c, 1u);
            if (st != GLYPH_STATUS_OK)
                return st;
        }
    }
    return GLYPH_STATUS_OK;
}

GlyphStatus glyph_render_dot(const GlyphGraph *graph,
                             const GlyphSchemaRegistry *registry,
                             const GlyphRenderWriter *writer,
                             GlyphVerifyError *verify_error) {
    GlyphStatus st;
    if (!graph || !registry || !writer || !writer->write)
        return GLYPH_STATUS_INVALID_ARGUMENT;
    st = verify_for_render(graph, registry, verify_error);
    if (st != GLYPH_STATUS_OK)
        return st;
    st = render_write(writer, "digraph Glyph {\n  rankdir=LR;\n", sizeof("digraph Glyph {\n  rankdir=LR;\n") - 1u);
    if (st != GLYPH_STATUS_OK)
        return st;

    for (uint32_t n = 0; n < graph->node_count; ++n) {
        const GlyphNode *node = &graph->nodes[n];
        const GlyphSchemaOwned *schema = glyph_schema_lookup(registry, node->schema);
        st = render_printf(writer, "  n%u [shape=box,label=\"n%u ", n, n);
        if (st != GLYPH_STATUS_OK)
            return st;
        st = dot_escaped(writer, schema ? schema->name : "<invalid>");
        if (st != GLYPH_STATUS_OK)
            return st;
        st = render_printf(writer, "\\nr%u\"];\n", node->region);
        if (st != GLYPH_STATUS_OK)
            return st;
    }

    for (uint32_t p = 0; p < graph->port_count; ++p) {
        const GlyphPort *port = &graph->ports[p];
        if (port->owner_kind == GLYPH_OWNER_REGION) {
            char scratch[32];
            const char *name = port_name(graph, registry, p, scratch, sizeof(scratch));
            st = render_printf(writer,
                               "  p%u [shape=ellipse,label=\"p%u ", p, p);
            if (st != GLYPH_STATUS_OK)
                return st;
            st = dot_escaped(writer, name);
            if (st != GLYPH_STATUS_OK)
                return st;
            st = render_printf(writer, "\\nr%u\"];\n", port->region);
            if (st != GLYPH_STATUS_OK)
                return st;
        }
    }

    for (uint32_t e = 0; e < graph->edge_count; ++e) {
        const GlyphEdge *edge = &graph->edges[e];
        const GlyphPort *source = &graph->ports[edge->source];
        for (uint32_t t = 0; t < edge->target_count; ++t) {
            GlyphPortId tid = graph->edge_targets[edge->first_target + t];
            const GlyphPort *target = &graph->ports[tid];
            const char *src_prefix = source->owner_kind == GLYPH_OWNER_NODE ? "n" : "p";
            const char *dst_prefix = target->owner_kind == GLYPH_OWNER_NODE ? "n" : "p";
            uint32_t src_id = source->owner_kind == GLYPH_OWNER_NODE ? source->owner : edge->source;
            uint32_t dst_id = target->owner_kind == GLYPH_OWNER_NODE ? target->owner : tid;
            char src_name_buf[32], dst_name_buf[32];
            const char *src_name = port_name(graph, registry, edge->source,
                                             src_name_buf, sizeof(src_name_buf));
            const char *dst_name = port_name(graph, registry, tid,
                                             dst_name_buf, sizeof(dst_name_buf));
            st = render_printf(writer, "  %s%u -> %s%u [label=\"e%u ",
                               src_prefix, src_id, dst_prefix, dst_id, e);
            if (st != GLYPH_STATUS_OK)
                return st;
            st = dot_escaped(writer, src_name);
            if (st != GLYPH_STATUS_OK)
                return st;
            st = render_write(writer, " -> ", sizeof(" -> ") - 1u);
            if (st != GLYPH_STATUS_OK)
                return st;
            st = dot_escaped(writer, dst_name);
            if (st != GLYPH_STATUS_OK)
                return st;
            st = render_write(writer, "\"];\n", sizeof("\"];\n") - 1u);
            if (st != GLYPH_STATUS_OK)
                return st;
        }
    }
    for (uint32_t b = 0; b < graph->binding_count; ++b) {
        const GlyphBoundaryBinding *binding = &graph->bindings[b];
        const GlyphPort *child = &graph->ports[binding->child_port];
        st = render_printf(writer,
                           "  n%u -> p%u [style=dashed,label=\"%s role=%llu\"];\n",
                           binding->parent_node, binding->child_port,
                           binding->kind == GLYPH_BIND_IMPORT ? "import" : "export",
                           (unsigned long long)binding->child_role);
        if (st != GLYPH_STATUS_OK)
            return st;
        (void)child;
    }
    return render_write(writer, "}\n", sizeof("}\n") - 1u);
}
