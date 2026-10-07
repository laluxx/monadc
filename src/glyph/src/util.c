#include "glyph_internal.h"

bool glyph_checked_add_size(size_t a, size_t b, size_t *out) {
    if (!out || a > SIZE_MAX - b)
        return false;
    *out = a + b;
    return true;
}

bool glyph_checked_mul_size(size_t a, size_t b, size_t *out) {
    if (!out || (a != 0 && b > SIZE_MAX / a))
        return false;
    *out = a * b;
    return true;
}

GlyphStatus glyph_grow_array(void **ptr,
                             uint32_t *capacity,
                             uint32_t needed,
                             size_t elem_size) {
    uint32_t cap;
    size_t bytes;
    void *next;

    if (!ptr || !capacity || elem_size == 0)
        return GLYPH_STATUS_INVALID_ARGUMENT;
    if (needed <= *capacity)
        return GLYPH_STATUS_OK;

    cap = *capacity ? *capacity : 8u;
    while (cap < needed) {
        if (cap > UINT32_MAX / 2u) {
            cap = UINT32_MAX;
            if (cap < needed)
                return GLYPH_STATUS_OVERFLOW;
            break;
        }
        cap *= 2u;
    }

    if (!glyph_checked_mul_size((size_t)cap, elem_size, &bytes))
        return GLYPH_STATUS_OVERFLOW;
    next = realloc(*ptr, bytes);
    if (!next)
        return GLYPH_STATUS_OUT_OF_MEMORY;

    *ptr = next;
    *capacity = cap;
    return GLYPH_STATUS_OK;
}

char *glyph_strdup_owned(const char *s) {
    size_t n;
    char *copy;

    if (!s)
        return NULL;
    n = strlen(s);
    if (n == SIZE_MAX)
        return NULL;
    copy = (char *)malloc(n + 1u);
    if (!copy)
        return NULL;
    memcpy(copy, s, n + 1u);
    return copy;
}

bool glyph_port_type_equal(const GlyphPortType *a, const GlyphPortType *b) {
    return a && b && a->sort == b->sort && a->payload == b->payload &&
           a->multiplicity == b->multiplicity && a->phase == b->phase;
}
