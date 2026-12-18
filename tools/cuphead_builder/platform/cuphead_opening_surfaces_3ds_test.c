#include "cuphead_opening_surfaces_3ds.h"
#include <assert.h>

static CupOpeningSurfaces3ds surfaces;
static CupOriginalDeviceBoot boot;
static CupOpeningCameraInstance camera;
static CupBootRendererAwakeState awake;
static CupBootRendererSetupLayout layout;
static uint32_t generation=5;
static unsigned opened,closed,fail_gpu,fail_scan,wide;
uint32_t cup_rt_generation(void) { return generation; }
GSPGPU_FramebufferFormat gfxGetScreenFormat(gfxScreen_t screen)
{ assert(screen==GFX_TOP); return GSP_BGR8_OES; }
bool gfxIsWide(void) { return wide!=0; }
bool gfxIs3D(void) { return false; }
int cup_opening_offscreen_3ds_open(CupOpeningOffscreen3ds *s,const CupOpeningCameraInstance *c,
    const CupBootRendererAwakeState *a,const CupBootRendererSetupLayout *l)
{
    assert(s==&surfaces.offscreen && c==&camera && a==&awake && l==&layout && surfaces.busy);
    assert(!cup_opening_surfaces_3ds_open(&surfaces,&boot,c,a,l,generation));
    ++opened;
    if (fail_gpu) return 0;
    s->owner=s;
    return 1;
}
int cup_opening_offscreen_3ds_close(CupOpeningOffscreen3ds *s)
{
    assert(s==&surfaces.offscreen && s->owner==s && surfaces.busy);
    if (s->busy) return 0;
    ++closed;
    *s=(CupOpeningOffscreen3ds){0};
    return 1;
}
int cup_opening_scanout_3ds_bind(CupOpeningScanout3ds *s,const CupOpeningSceneFrame *f,
    const CupOpeningCameraInstance *c,const CupBootRendererAwakeState *a,
    const CupBootRendererSetupLayout *l,uint8_t *bgr,size_t n)
{
    assert(s==&surfaces.scanout && f==&boot.opening_frame && c==&camera && a==&awake && l==&layout);
    assert(bgr && n==CUP_OPENING_SCANOUT_BYTES && surfaces.offscreen.owner);
    if (fail_scan) return 0;
    s->owner=s; s->scene=f; s->bgr=bgr;
    return 1;
}
int main(void)
{
    wide=1;
    assert(!cup_opening_surfaces_3ds_open(&surfaces,&boot,&camera,&awake,&layout,generation));
    assert(!opened);
    wide=0;
    fail_gpu=1;
    assert(!cup_opening_surfaces_3ds_open(&surfaces,&boot,&camera,&awake,&layout,generation));
    assert(opened==1 && !closed && !surfaces.scratch && !surfaces.busy);
    fail_gpu=0;
    fail_scan=1;
    assert(!cup_opening_surfaces_3ds_open(&surfaces,&boot,&camera,&awake,&layout,generation));
    assert(opened==2 && closed==1 && !surfaces.offscreen.owner && !surfaces.scratch && !surfaces.busy);
    fail_scan=0;
    assert(cup_opening_surfaces_3ds_open(&surfaces,&boot,&camera,&awake,&layout,generation));
    assert(!boot.attempted && opened==3 && surfaces.rows_bytes==CUP_OPENING_SCANOUT_RGBA_BYTES);
    assert(surfaces.rows+surfaces.rows_bytes==surfaces.scanout.bgr);
    assert(surfaces.destination.rgba==surfaces.scanout.bgr+CUP_OPENING_SCANOUT_BYTES);
    assert(surfaces.destination.width==CUP_OPENING_SCANOUT_W &&
        surfaces.destination.height==CUP_OPENING_SCANOUT_H &&
        surfaces.destination.stride==CUP_OPENING_SCANOUT_W*4u &&
        surfaces.destination.bytes==CUP_OPENING_SCANOUT_RGBA_BYTES);
    surfaces.destination.rgba[surfaces.destination.bytes-1]=83;
    surfaces.rows[surfaces.rows_bytes-1]=25;
    surfaces.scanout.bgr[0]=37;
    surfaces.scanout.bgr[CUP_OPENING_SCANOUT_BYTES-1]=57;
    assert(surfaces.rows[surfaces.rows_bytes-1]==25 && surfaces.scanout.bgr[0]==37 &&
        surfaces.destination.rgba[surfaces.destination.bytes-1]==83);
    surfaces.registry=(struct CupOpeningTargets3ds *)&surfaces;
    assert(!cup_opening_surfaces_3ds_close(&surfaces));
    surfaces.registry=NULL;
    ++generation;
    assert(!cup_opening_surfaces_3ds_close(&surfaces));
    --generation;
    boot.opening_frame.busy=1;
    assert(!cup_opening_surfaces_3ds_close(&surfaces));
    boot.opening_frame.busy=0;
    surfaces.scanout.staged.frame=1;
    assert(!cup_opening_surfaces_3ds_close(&surfaces));
    surfaces.scanout.staged.frame=0;
    surfaces.offscreen.busy=1;
    assert(!cup_opening_surfaces_3ds_close(&surfaces));
    surfaces.offscreen.busy=0;
    assert(cup_opening_surfaces_3ds_close(&surfaces) && closed==2 && !surfaces.owner && !surfaces.rows);
    return 0;
}
