#include <3ds/types.h>
#include <3ds/gfx.h>
#include <3ds/result.h>
#include <3ds/services/gspgpu.h>
#include "cuphead_opening_scanout_3ds.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"

static int same(const CupOpeningSceneTargets *a,const CupOpeningSceneTargets *b)
{
    return a->generation==b->generation && a->epoch==b->epoch && a->frame==b->frame &&
        a->effect==b->effect && a->source==b->source && a->destination==b->destination;
}

static int live(const CupOpeningScanout3ds *s,const CupOpeningSceneTargets *t)
{
    CupOpeningCameraComponents camera;
    return s && s->owner==s && t && t->generation==cup_rt_generation() &&
        t->epoch==cup_u_scene_membership_world_epoch(t->generation) &&
        s->scene->owner==s->scene && !s->scene->failed && s->scene->busy &&
        t->frame && t->frame==s->scene->last_frame && same(t,&s->scene->targets) &&
        s->scene->frame_revision &&
        s->scene->frame_revision==cup_u_scene_membership_world_revision(t->generation) &&
        t->effect && t->source && t->destination && t->source!=t->destination &&
        cup_opening_camera_instance_read(s->camera,s->awake,s->layout,&camera) && camera.effect==t->effect;
}

int cup_opening_scanout_3ds_bind(CupOpeningScanout3ds *s,const CupOpeningSceneFrame *scene,
    const CupOpeningCameraInstance *camera,const CupBootRendererAwakeState *awake,
    const CupBootRendererSetupLayout *layout,uint8_t *scratch,size_t bytes)
{
    if (!s || s->owner || !scene || !camera || !awake || !layout || !scratch ||
        bytes!=CUP_OPENING_SCANOUT_BYTES) return 0;
    s->scene=scene;
    s->camera=camera;
    s->awake=awake;
    s->layout=layout;
    s->bgr=scratch;
    s->owner=s;
    return 1;
}

static int stage_surface(CupOpeningScanout3ds *s,const CupOpeningSceneTargets *t,
    const CupOpeningRasterSurface *source)
{
    if (!s || s->owner!=s || s->busy || s->staged.frame || t!=&s->scene->targets ||
        !live(s,t) || t->frame<=s->last_frame ||
        !cup_opening_pack_bgr_top(source,s->bgr,CUP_OPENING_SCANOUT_BYTES)) return 0;
    s->staged=*t;
    return 1;
}

int cup_opening_scanout_3ds_stage(void *opaque,const CupOpeningCpuTicket *ticket,
                                 const CupOpeningRasterSurface *source)
{
    CupOpeningScanout3ds *s=opaque;
    if (!s || s->owner!=s || !ticket || !ticket->material) return 0;
    const CupOpeningSceneTargets *t=&s->scene->targets;
    if (ticket->generation!=t->generation || ticket->epoch!=t->epoch || ticket->frame!=t->frame ||
        ticket->source!=t->source || ticket->destination!=t->destination) return 0;
    return stage_surface(s,t,source);
}

int cup_opening_scanout_3ds_stage_plain(CupOpeningScanout3ds *s,const CupOpeningSceneTargets *t,
    const CupOpeningRasterSurface *source)
{
    return stage_surface(s,t,source);
}

int cup_opening_scanout_3ds_finish(void *opaque,const CupOpeningSceneTargets *t,int commit)
{
    CupOpeningScanout3ds *s=opaque;
    if (!s || s->owner!=s || s->busy || !t || !s->scene->busy ||
        t!=&s->scene->targets) return 0;
    if (!commit) {
        s->staged.frame=0;
        return 1;
    }
    if (!s->staged.frame || !same(&s->staged,t)) return 0;
    s->staged.frame=0;
    if (!live(s,t) || t->frame<=s->last_frame) return 0;
    s->last_frame=t->frame;
    s->busy=1;
    u16 w=0,h=0;
    int ok=0;
    if (gfxGetScreenFormat(GFX_TOP)==GSP_BGR8_OES && !gfxIsWide() && !gfxIs3D()) {
        uint8_t *fb=gfxGetFramebuffer(GFX_TOP,GFX_LEFT,&w,&h);
        const uintptr_t f=(uintptr_t)fb,b=(uintptr_t)s->bgr;
        const size_t n=CUP_OPENING_SCANOUT_BYTES;
        if (fb && w==CUP_OPENING_SCANOUT_H && h==CUP_OPENING_SCANOUT_W &&
            n<=UINTPTR_MAX-f && n<=UINTPTR_MAX-b && (f+n<=b || b+n<=f)) {
            __builtin_memcpy(fb,s->bgr,n);
            if (R_SUCCEEDED(GSPGPU_FlushDataCache(fb,n)) && live(s,t)) {
                gfxScreenSwapBuffers(GFX_TOP,false);
                ok=1;
            }
        }
    }
    s->busy=0;
    return ok;
}
