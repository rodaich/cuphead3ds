#include "cuphead_opening_camera_pass_3ds.h"

static int disjoint(const void *a,size_t na,const void *b,size_t nb)
{
    const uintptr_t ia=(uintptr_t)a,ib=(uintptr_t)b;
    return a && b && na && nb && na<=UINTPTR_MAX-ia && nb<=UINTPTR_MAX-ib &&
        (ia+na<=ib || ib+nb<=ia);
}

int cup_original_opening_camera_pass_3ds_bind(CupOpeningCameraPass3ds *pass,
    CupOpeningOffscreen3ds *offscreen,CupOpeningScanout3ds *scanout,
    const CupOpeningCameraPassOps *ops,uint8_t *rows,size_t bytes,
    const CupStartFxRender *unity,CupOpeningSubmitCpu *cpu,CupOpeningFxViews *fx,
    CupOpeningSceneFrameServices *out)
{
    if (!pass || pass->owner || !ops || !ops->describe_source || !scanout ||
        scanout->owner!=scanout || !out || !cpu || cpu->view || !cpu->active ||
        !cpu->capture || !cpu->builtin || !cpu->material_texture || !fx ||
        !disjoint(fx->encoded,fx->encoded_capacity,fx->rgba,fx->rgba_capacity) ||
        !disjoint(fx->encoded,fx->encoded_capacity,rows,bytes) ||
        !disjoint(fx->rgba,fx->rgba_capacity,rows,bytes) ||
        !disjoint(fx->encoded,fx->encoded_capacity,scanout->bgr,CUP_OPENING_SCANOUT_BYTES) ||
        !disjoint(fx->rgba,fx->rgba_capacity,scanout->bgr,CUP_OPENING_SCANOUT_BYTES)) return 0;

    const CupOpeningCameraPass3ds prior_pass=*pass;
    const CupOpeningSubmitCpu prior_cpu=*cpu;
    CupOpeningSceneFrameServices staged={0};
    if (!cup_opening_camera_pass_3ds_bind(pass,offscreen,scanout,ops,rows,bytes,unity,cpu,&staged))
        return 0;
    if (!cup_original_opening_attach_material_mips(fx,cpu)) {
        *pass=prior_pass;
        *cpu=prior_cpu;
        return 0;
    }
    *out=staged;
    return 1;
}
