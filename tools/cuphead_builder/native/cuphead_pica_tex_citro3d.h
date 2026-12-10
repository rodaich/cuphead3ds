#ifndef CUPHEAD_PICA_TEX_CITRO3D_H
#define CUPHEAD_PICA_TEX_CITRO3D_H

#include "cuphead_pica_tex_upload.h"

typedef struct {
    void *user;
    /* Must verify initialized Citro3D and the render-thread phase; on retire,
     * verify that this C3D_Tex is unbound on all units and GPU use is complete.
     * Citro3D texture deletion alone does not detach or wait for a texture. */
    bool (*permit)(void *user, const void *citro_texture, CupPicaTextureUse use);
} CupPicaCitro3dGate;

/* Only available when compiled for the real Nintendo 3DS backend. Pass a
 * CupPicaCitro3dGate as ctx to cup_pica_texture_load; borrowed handle is
 * a C3D_Tex *, owned by the slot. This does not select a sampler or bind it. */
#ifdef __3DS__
const CupPicaTextureOps *cup_pica_citro3d_ops(void);
#endif

#endif
