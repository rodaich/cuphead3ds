#ifndef CUPHEAD_START_FX_LINEAR_H
#define CUPHEAD_START_FX_LINEAR_H
#include "cuphead_opening_sampler.h"
#include "cuphead_start_fx_payload.h"

#define CUP_START_FX_LINEAR_MIPS 15u
typedef struct {
    CupOpeningMip mips[CUP_START_FX_LINEAR_MIPS];
    uint32_t count;
} CupStartFxLinearTexture;

/* Input and output storage must be disjoint and exclusively owned. Decode
 * BC3_UNORM without a flip. Source color layout/orientation are chosen by
 * the render owner; no sRGB conversion or premultiplication is applied. */
int cup_start_fx_decode_bc3(const void *encoded,uint32_t bytes,uint32_t width,uint32_t height,
    uint32_t mips,void *rgba,uint32_t capacity,CupStartFxLinearTexture *out);
/* Prepare only the original view's mip slice, compacted in caller storage.
 * The caller must authenticate actual first/count from the active typed view.
 * The entire input chain is still shape-checked by this decoder; the packed
 * bank adapter below hashes the whole archive row before returning pixels. */
int cup_start_fx_decode_bc3_view(const void *encoded,uint32_t bytes,uint32_t width,uint32_t height,
    uint32_t mips,uint32_t first,uint32_t count,void *rgba,uint32_t capacity,CupStartFxLinearTexture *out);
typedef struct { uint32_t encoded_bytes,rgba_bytes; } CupStartFxLinearRequirements;
/* Budget for the exact registered view, without touching the archive.
 * Encoded scratch covers the complete row (including unseen levels).
 * RGBA storage covers only the selected levels and must remain borrowed
 * for as long as the returned mip chain is in use. */
int cup_start_fx_linear_requirements(const CupStartFxPayload *,const unsigned char *,
    uint32_t first,uint32_t count,CupStartFxLinearRequirements *);
int cup_start_fx_open_linear_view(CupStartFxPayload *,const unsigned char *,uint32_t first,uint32_t count,
    void *encoded,uint32_t encoded_capacity,void *rgba,uint32_t rgba_capacity,CupStartFxLinearTexture *);
/* Private archive already contains verified BC3 after original Crunch restore.
 * Existing wrapper/epoch and SHA checks run before any decoded view is visible. */
int cup_start_fx_open_linear_texture(CupStartFxPayload *,const unsigned char *,
    void *encoded,uint32_t encoded_capacity,void *rgba,uint32_t rgba_capacity,
    CupStartFxLinearTexture *);

/* Temporary immutable mip views for one owning draw. This does not attest
 * the GPU view, sampling orientation, filter or LOD. The original draw
 * owner must authenticate those separately before using returned pixels. */
#define CUP_START_FX_DRAW_VIEWS 9u
/* From the private exact stock-material/archive match. This is checked
 * against the current registered wrapper and the actual encoded mip bytes. */
typedef struct {
    char bundle_sha256[65];
    uint32_t row,mip,width,height;
    unsigned char row_digest[32],mip_digest[32];
} CupStartFxMipProof;
typedef struct { uint32_t generation,epoch,frame,draw; } CupStartFxDrawKey;
typedef struct {
    const unsigned char *texture;
    uint32_t first,count;
    CupStartFxLinearTexture chain;
    unsigned char mip_digest[32];
    uint8_t proved;
} CupStartFxDrawView;
typedef struct CupStartFxDrawPool {
    const struct CupStartFxDrawPool *owner;
    CupStartFxPayload *payload;
    CupStartFxDrawKey key;
    unsigned char *encoded,*rgba;
    uint32_t encoded_capacity,rgba_capacity,used,views;
    uint8_t open,busy;
    CupStartFxDrawView slots[CUP_START_FX_DRAW_VIEWS];
} CupStartFxDrawPool;

/* Zero-init once. The draw ID increases within the live arena generation.
 * Buffers, pool/metadata and payload must be independently owned. All
 * returned borrows expire at end or arena invalidation, whichever is first. */
int cup_start_fx_draw_begin(CupStartFxDrawPool *,CupStartFxDrawKey,CupStartFxPayload *,
    void *encoded,uint32_t encoded_capacity,void *rgba,uint32_t rgba_capacity);
int cup_start_fx_draw_get(CupStartFxDrawPool *,CupStartFxDrawKey,const unsigned char *,
    uint32_t first,uint32_t count,const CupStartFxLinearTexture **);
/* Unproven or differently proven cached views cannot satisfy a proof.
 * A proof is checked before publishing any decoded mip chain. */
int cup_start_fx_draw_get_proven(CupStartFxDrawPool *,CupStartFxDrawKey,const unsigned char *,
    const CupStartFxMipProof *,const CupStartFxLinearTexture **);
int cup_start_fx_draw_end(CupStartFxDrawPool *,CupStartFxDrawKey);
#endif
