#ifndef GLYPH_SHA256_H
#define GLYPH_SHA256_H

#include <stddef.h>
#include <stdint.h>

typedef struct GlyphSha256 {
    uint32_t state[8];
    uint64_t bit_count;
    uint8_t block[64];
    size_t block_len;
} GlyphSha256;

void glyph_sha256_init(GlyphSha256 *ctx);
void glyph_sha256_update(GlyphSha256 *ctx, const void *data, size_t size);
void glyph_sha256_final(GlyphSha256 *ctx, uint8_t out[32]);

#endif
