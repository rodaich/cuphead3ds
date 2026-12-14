#include "cuphead_start_fx_sampler.h"

static int same_sha(const char *a,const char *b) {
    if (!a || !b) return 0;
    for (unsigned i=0; i<64; i++)
        if (!a[i] || a[i]!=b[i]) return 0;
    return !a[64] && !b[64];
}

int cup_start_fx_read_sampler(const CupStartFxPayload *payload,const unsigned char *texture,
                              CupStartFxSamplerRow *out) {
    uint32_t i=0;
    const CupStartFxSamplerCatalog *cat=&cup_original_screen_fx_samplers;
    if (!out || !payload || !payload->catalog || !cat->rows ||
        cat->count!=payload->catalog->count ||
        !same_sha(cat->bundle_sha256,payload->catalog->bundle_sha256) ||
        !cup_start_fx_payload_texture_index(payload,texture,&i) || i>=cat->count)
        return 0;
    *out=cat->rows[i];
    return 1;
}

int cup_start_fx_apply_sampler(const CupStartFxSamplerRow *row,CupOpeningSampler *view) {
    const uint8_t wrap[]={CUP_OPENING_WRAP,CUP_OPENING_CLAMP,CUP_OPENING_MIRROR,
                          CUP_OPENING_MIRROR_ONCE};
    if (!view || !row || row->filter>2 || row->aniso>1 || row->wrap_u>3 ||
        row->wrap_v>3 || row->wrap_w>3 || row->color_space>1 ||
        (row->mip_bias_bits&0x7f800000u)==0x7f800000u) return 0;
    view->wrap_u=wrap[row->wrap_u];
    view->wrap_v=wrap[row->wrap_v];
    view->min_filter=view->mag_filter=row->filter ? CUP_OPENING_LINEAR : CUP_OPENING_POINT;
    view->mip_filter=row->filter==2 ? CUP_OPENING_LINEAR : CUP_OPENING_POINT;
    return 1;
}
