#include "cuphead_opening_uniform_source.h"
#include <string.h>

uint32_t cup_opening_named_epoch(void *source) {
    CupOpeningNamedSource *s = source;
    return s && s->epoch && s->expected_epoch &&
           s->epoch(s->ctx) == s->expected_epoch ? s->expected_epoch : 0;
}

int cup_opening_named_read(void *source, uint32_t pass, uint32_t buffer,
                           uint32_t vector, uint32_t out_xyzw[4]) {
    CupOpeningNamedSource *s = source;
    if (!s || !s->word || !out_xyzw || s->reading ||
        pass >= CUP_OPENING_VERTEX_PASSES || buffer >= 14 || vector >= 4096)
        return 0;
    s->reading = 1;
    int ok = 0;
    const CupOpeningNamedPass *p = &cup_original_opening_named[pass];
    uint32_t words[4] = {0};
    if (!cup_opening_named_epoch(s) || !p->rows || p->count > CUP_OPENING_VERTEX_UNIFORMS)
        goto done;
    for (uint32_t i = 0; i < p->count; i++) {
        const CupOpeningNamedRow *r = &p->rows[i];
        if (r->buffer != buffer || r->vector != vector)
            continue;
        for (uint32_t j = 0; j < 4; j++) {
            const CupOpeningNamedLane *l = &r->lanes[j];
            if (!l->buffer && !l->variable)
                continue; /* statically dead lane */
            if (!l->buffer || !l->variable ||
                !s->word(s->ctx, pass, l->buffer, l->variable, l->byte_offset, &words[j]) ||
                !cup_opening_named_epoch(s) ||
                (words[j] & UINT32_C(0x7f800000)) == UINT32_C(0x7f800000))
                goto done;
        }
        memcpy(out_xyzw, words, sizeof(words));
        ok = 1;
        break;
    }
done:
    s->reading = 0;
    return ok;
}
