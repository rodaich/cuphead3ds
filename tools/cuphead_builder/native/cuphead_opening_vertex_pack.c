#include "cuphead_opening_vertex_pack.h"
#include <stddef.h>

static int span(uint32_t start, uint32_t count, uint32_t stride, uint32_t end) {
    return start <= end && count <= (end - start) / stride;
}

static int envelope(const CupOpeningVertexSpec *spec) {
    const uint32_t *w = spec->words;
    uint32_t n = spec->num_words;
    if (!w || ((uintptr_t)w & 3u) || n < 30 || n > 16384 ||
        w[0] != UINT32_C(0x424c5644) || w[1] != 1 ||
        w[3] != UINT32_C(0x504c5644) ||
        (w[2] | w[5] | w[7]) & 3u)
        return 0;
    const uint32_t e = w[2] / 4u, code = w[5] / 4u, desc = w[7] / 4u;
    if (e < 10 || !span(e, 16, 1, n) || code < 7 ||
        !w[6] || w[6] > 512 || !w[8] || w[8] > 128 ||
        !span(code, w[6], 1, e - 3u) || desc < code + w[6] ||
        !span(desc, w[8], 2, e - 3u))
        return 0;
    const uint32_t *d = w + e;
    if (d[0] != UINT32_C(0x454c5644) || (d[1] >> 16) ||
        d[2] >= d[3] || d[3] > w[6] || !d[11] || d[11] > 16)
        return 0;
    const uint32_t limit = n - e;
    /* DVLE const, label, output, uniform, then symbol tables. */
    const uint32_t stride[] = {5u, 4u, 2u, 2u, 1u};
    for (size_t i = 0; i < sizeof(stride) / sizeof(*stride); i++) {
        const uint32_t off = d[6 + 2 * i], count = d[7 + 2 * i];
        if ((off & 3u) || off < 64u ||
            !span(i == 4 ? off : off / 4u, count, stride[i], i == 4 ? limit * 4u : limit))
            return 0;
    }
    return 1;
}

const CupOpeningVertexSpec *cup_opening_vertex_spec(uint32_t pass) {
    if (pass >= CUP_OPENING_VERTEX_PASSES)
        return NULL;
    const CupOpeningVertexSpec *spec = &cup_original_opening_vertex_specs[pass];
    return envelope(spec) && spec->num_uniforms <= CUP_OPENING_VERTEX_UNIFORMS &&
           (spec->uniforms || !spec->num_uniforms) ? spec : NULL;
}

int cup_opening_vertex_stage(uint32_t pass, uint32_t expected_epoch,
                             CupOpeningVertexEpoch epoch, CupOpeningVertexRead read,
                             void *ctx, CupOpeningVertexDraw *out) {
    if (!out || !epoch || !read || !expected_epoch || pass >= CUP_OPENING_VERTEX_PASSES)
        return 0;
    const CupOpeningVertexSpec *spec = cup_opening_vertex_spec(pass);
    if (!spec || epoch(ctx) != expected_epoch)
        return 0;
    CupOpeningVertexDraw draft = {0};
    draft.spec = spec;
    draft.epoch = expected_epoch;
    draft.pass = pass;
    uint32_t previous = 0;
    for (uint32_t i = 0; i < spec->num_uniforms; i++) {
        const CupOpeningVertexUniform u = spec->uniforms[i];
        uint32_t key = ((uint32_t)u.buffer << 16) | u.vector;
        if (u.buffer >= 14 || u.vector >= 4096 || (i && key <= previous) ||
            !read(ctx, pass, u.buffer, u.vector, draft.uniform_words[i]) ||
            epoch(ctx) != expected_epoch)
            return 0;
        previous = key;
        for (size_t j = 0; j < 4; j++)
            if ((draft.uniform_words[i][j] & UINT32_C(0x7f800000)) == UINT32_C(0x7f800000))
                return 0;
    }
    *out = draft;
    return 1;
}
