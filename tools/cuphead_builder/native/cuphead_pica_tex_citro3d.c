#include "cuphead_pica_tex_citro3d.h"

#ifdef __3DS__
#include <citro3d.h>
#include <stdlib.h>

/* API and storage contract: devkitPro/citro3d include/c3d/texture.h and
 * source/texture.c (C3D_TexInit allocates a non-VRAM, level-0-only 2D texture;
 * C3D_TexUpload copies already tiled bytes). */

static bool permit(void *ctx, void *handle, CupPicaTextureUse use)
{
    const CupPicaCitro3dGate *gate = ctx;
    return gate && gate->permit && gate->permit(gate->user, handle, use);
}

static void *create(void *ctx, uint16_t width, uint16_t height)
{
    (void)ctx;
    C3D_Tex *tex = malloc(sizeof *tex);
    if (!tex)
        return NULL;
    if (!C3D_TexInit(tex, width, height, GPU_RGBA8)) {
        free(tex);
        return NULL;
    }
    if (!tex->data || tex->width != width || tex->height != height
        || tex->size != (size_t)width*height*4u || tex->fmt != GPU_RGBA8
        || tex->minLevel || tex->maxLevel || C3D_TexGetType(tex) != GPU_TEX_2D) {
        C3D_TexDelete(tex);
        free(tex);
        return NULL;
    }
    return tex;
}

static bool upload(void *ctx, void *handle, const void *tiled, size_t bytes)
{
    (void)ctx;
    C3D_Tex *tex = handle;
    if (!tex || !tex->data || !tiled || tex->size != bytes)
        return false;
    C3D_TexUpload(tex, tiled);
    /* C3D_TexFlush calls this on the linear allocation but returns void.
     * Check the actual cache flush result before publishing the handle. */
    return R_SUCCEEDED(GSPGPU_FlushDataCache(tex->data, (u32)bytes));
}

static void destroy(void *ctx, void *handle)
{
    (void)ctx;
    C3D_Tex *tex = handle;
    C3D_TexDelete(tex);
    free(tex);
}

const CupPicaTextureOps *cup_pica_citro3d_ops(void)
{
    static const CupPicaTextureOps ops = { permit, create, upload, destroy };
    return &ops;
}
#endif
