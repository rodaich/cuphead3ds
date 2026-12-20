#include "cuphead_opening_draw_3ds.h"
#include <assert.h>

static unsigned char camera_obj,effect_obj,render_obj,renderer[2],sprite[2],material[2];
static CupOriginalDeviceBoot boot;
static CupOpeningCameraInstance camera;
static CupOpeningOffscreen3ds offscreen;
static CupPicaPageCache cache;
static C3D_RenderTarget target;
static u32 gpu_color,gpu_depth;
static CupPicaSpriteVertex scratch[3];
static CupOpeningDraw3ds draw;
static CupBoundSpriteLinks links;
static CupSpriteOrthoProjection views[2];
static const CupOpeningPageMeshRow mesh_rows[2]={
    {{.renderer={1,2,0},.sprite={2,3,0},.material={9,10,0},.page={3,4,0,0},.vertices=3u,.index_count=3u},0},
    {{.renderer={1,5,0},.sprite={2,6,0},.material={9,11,0},.page={3,7,0,0},.vertices=3u,.index_count=3u},1}};
static const CupOpeningPageMeshCatalog meshes={2,mesh_rows};
static CupOpeningPages3ds bank;
static const CupStageSpritePageRoute routes[2]={{{1,2,0},{2,3,0},{3,4,0},{0,0,0}},
    {{1,5,0},{2,6,0},{3,7,0},{0,0,0}}};
static const CupOpeningDrawRow3ds rows[2]={{&views[0],&mesh_rows[0],&routes[0]},
    {&views[1],&mesh_rows[1],&routes[1]}};
static const CupPicaArchiveRow disk_pages[2]={{{3,4,0,0},8,8,0,256,{0}},{{3,7,0,0},8,8,256,256,{0}}};
static const CupPicaPageGeometryRow geometry[2]={0};
static const CupOpeningPageCatalog catalog={0,2,2,disk_pages,geometry,routes};
static CupOpeningDrawRow3ds forged_rows[2];
static const CupOpeningDrawRow3ds *plan_rows=rows;
static CupOpeningDrawRow3ds source_rows[2];
static int use_resolver,wrong_material;
CupPicaPageCache *cup_opening_pages_3ds_cache(CupOpeningPages3ds *s,const CupOpeningOffscreen3ds *v)
{ return s==&bank && v==&offscreen ? &cache : NULL; }
static const CupOpeningCameraComponents components={&render_obj,&camera_obj,&effect_obj};
static uint32_t generation=1,epoch=2,revision=3,calls,cleared,sealed,fail_second,no_rows,clear_only,plain_clears,stale_on_clear;

uint32_t cup_rt_generation(void) { return generation; }
uint32_t cup_u_scene_membership_world_epoch(uint32_t g) { return g==generation ? epoch : 0; }
uint32_t cup_u_scene_membership_world_revision(uint32_t g) { return g==generation ? revision : 0; }
int cup_opening_camera_instance_read(const CupOpeningCameraInstance *i,const CupBootRendererAwakeState *a,
    const CupBootRendererSetupLayout *l,CupOpeningCameraComponents *out)
{
    assert(i==&camera && !a && !l);
    *out=components;
    return 1;
}
const CupBoundSpriteLinks *cup_original_device_boot_opening_sprite(const CupOriginalDeviceBoot *b,
    uint32_t g,uint32_t e,uint32_t frame,const unsigned char *r)
{
    return b==&boot && g==generation && e==epoch && frame==boot.session.frame &&
        (r==&renderer[0] || r==&renderer[1]) ? &links : NULL;
}
int cup_u_read_renderer_source(const CupBoundSpriteLinks *state,const unsigned char *r,CupRenderObjectKey *out)
{
    assert(state==&links && (r==renderer || r==renderer+1));
    *out=routes[r==renderer ? 0:1].renderer;
    return 1;
}
int cup_u_read_sprite_link(const CupBoundSpriteLinks *state,const unsigned char *r,
    const unsigned char **out,uint32_t *count)
{
    assert(state==&links && (r==renderer || r==renderer+1));
    *out=sprite+(r==renderer ? 0:1);*count=2;
    return 1;
}
int cup_u_read_material_link(const CupBoundSpriteLinks *state,const unsigned char *r,
    uint32_t ordinal,const unsigned char **out)
{
    assert(state==&links && (r==renderer || r==renderer+1));
    if (ordinal!=(uint32_t)(r==renderer ? 0:1)) return 0;
    *out=material+ordinal;return 1;
}
int cup_u_read_render_asset_key(const unsigned char *asset,uint32_t type,CupRenderObjectKey *out)
{
    if (type==CUP_U_SPRITE_ASSET && (asset==sprite || asset==sprite+1)) {
        *out=routes[asset==sprite ? 0:1].sprite;
        return 1;
    }
    if (type==CUP_U_MATERIAL_ASSET && (asset==material || asset==material+1)) {
        *out=mesh_rows[asset==material ? 0:1].mesh.material;
        if (wrong_material) ++out->path_hi;
        return 1;
    }
    return 0;
}
bool cup_pica_pages_begin(CupPicaPageCache *c,uint32_t g,uint64_t frame)
{
    assert(c==&cache && g==generation && frame==boot.session.frame && !c->open);
    c->open=true;c->issued=frame;
    return true;
}
bool cup_pica_pages_seal(CupPicaPageCache *c,uint32_t g)
{
    assert(c==&cache && g==generation && c->open && !draw.render.owner);
    c->open=false;c->sealed=c->issued;
    ++sealed;
    return true;
}
static int drain_ready;
int cup_opening_offscreen_3ds_drain(CupOpeningOffscreen3ds *o)
{
    assert(o==&offscreen && !o->busy && o->pending_frame);
    if (!drain_ready) return 0;
    o->completed_frame=o->pending_frame;
    o->pending_frame=0;
    return 1;
}
bool cup_opening_offscreen_3ds_device_done(void *ctx,uint32_t g,uint64_t frame)
{
    assert(ctx==&offscreen);
    return g==offscreen.generation && !offscreen.busy && frame==offscreen.completed_frame;
}
bool cup_pica_pages_ack(CupPicaPageCache *c,uint32_t g,uint64_t frame)
{
    assert(c==&cache && c->owner==c && g==generation && c->sealed==frame &&
           !c->open && draw.busy && !offscreen.busy);
    if (frame<=c->done) return false;
    c->done=frame;
    return true;
}
bool cup_pica_sprite_begin(CupPicaSpriteFrame *r,const CupPicaSpriteDrawOps *ops,void *context,uint32_t order)
{
    assert(r==&draw.render && ops && context==&draw && order==0);
    r->owner=r;
    r->next_order=order;
    return true;
}
bool cup_pica_sprite_end(CupPicaSpriteFrame *r)
{
    assert(r->owner==r);
    r->owner=NULL;
    return true;
}
void C3D_FrameBufClear(C3D_FrameBuf *t,C3D_ClearBits flags,u32 color,u32 depth)
{
    assert(t==&target.frameBuf && flags==C3D_CLEAR_ALL);
    assert(color==(clear_only||use_resolver?0x1761b527u:0x11223344u) &&
           depth==(clear_only?0xca000000u:(use_resolver?0x35ffffffu:0x55667788u)));
    if (clear_only) {
        assert(!cache.open && !draw.render.owner && draw.busy);
        ++plain_clears;
        if (stale_on_clear) ++revision;
    } else {
        assert(cache.open && draw.render.owner==&draw.render);
        ++cleared;
    }
}

bool cup_original_device_boot_submit_opening_mesh(CupOriginalDeviceBoot *b,uint32_t g,uint32_t e,uint32_t frame,
    const CupSpriteOrthoProjection *v,uint32_t aspect,const CupOpeningPageMesh *m,
    const CupStageSpritePageRoute *route,uint32_t ordinal,uint32_t order,CupPicaSpriteVertex *verts,
    uint32_t capacity,CupOpeningSpriteAuthority auth,void *context,CupPicaPageCache *pages,CupPicaSpriteFrame *r)
{
    assert(b==&boot && g==generation && e==epoch && frame==boot.session.frame &&
        order<2 && order==r->next_order && v==&views[order] && route==&routes[order] &&
        m==&mesh_rows[order].mesh && aspect==0x3f800000u && ordinal==order &&
        verts==scratch && capacity==3 && auth && context==&draw && pages==&cache &&
        r==&draw.render && cleared==sealed+1 && draw.busy);
    ++calls;
    if (order==1 && fail_second) return false;
    ++r->next_order;
    return true;
}
static const uint32_t live_matrix[3][4]={{1u}};
int cup_u_capture_opening_sprite_projection(uint32_t g,uint64_t frame,const unsigned char *cam,
    const unsigned char *ct,const unsigned char *spr,const unsigned char *rt,uint32_t aspect,
    const uint32_t (*matrix)[4],CupSpriteOrthoProjection *out)
{
    assert(g==generation && frame==boot.session.frame && cam==&camera_obj &&
        ct==&camera_obj && rt==spr && matrix && matrix[0][0]==live_matrix[0][0] && aspect==0x3f800000u);
    *out=(CupSpriteOrthoProjection){.generation=g,.frame=frame,.camera=cam,.renderer=spr};
    return 1;
}
static int capture(void *ctx,const CupOpeningCameraComponents *cam,uint32_t g,uint32_t e,
    uint32_t frame,uint32_t rev,CupOpeningDrawPlan3ds *p)
{
    assert(ctx==&draw && g==generation && e==epoch && frame==boot.session.frame &&
        rev==revision && cam->camera==&camera_obj && draw.busy);
    assert(!cup_opening_draw_3ds_render(&draw,cam));
    if (use_resolver) {
        CupOpeningDrawRow3ds out=rows[1];
        assert(!cup_opening_draw_3ds_resolve_row(&draw,cam,g,e,frame,rev+1,&views[0],0,&out));
        assert(!cup_opening_draw_3ds_resolve_row(&draw,cam,g,e,frame,rev,&views[0],1,&out));
        assert(out.route==rows[1].route && out.mesh==rows[1].mesh && out.projection==rows[1].projection);
        CupSpriteOrthoProjection staged={.frame=99};
        assert(!cup_opening_draw_3ds_capture_row(&draw,cam,g,e,frame,rev,&camera_obj,
            &renderer[0],&renderer[0],0x3f800000u,live_matrix,1,&staged,&out));
        assert(staged.frame==99 && out.projection==rows[1].projection);
        CupOpeningObservedDraw3ds observed[2]={
            {&renderer[0],&renderer[0],0,{{1u}}},
            {&renderer[1],&renderer[1],1,{{1u}}}
        };
        CupOpeningObservedPass3ds pass={&camera_obj,&camera_obj,g,e,frame,rev,0x3f800000u,
            {23,97,181,39},CUP_OPENING_D24_NATIVE_MAX,0x35u,0,observed,2};
        CupOpeningDrawPlan3ds output={.count=99};
        assert(!cup_opening_draw_3ds_capture_batch(&draw,cam,&pass,views,source_rows,1,&output));
        pass.clear_native_depth=0;
        assert(!cup_opening_draw_3ds_capture_batch(&draw,cam,&pass,views,source_rows,2,&output));
        assert(output.count==99);
        pass.clear_native_depth=CUP_OPENING_D24_NATIVE_MAX;
        observed[1].material_ordinal=0;
        assert(!cup_opening_draw_3ds_capture_batch(&draw,cam,&pass,views,source_rows,2,&output));
        assert(output.count==99);
        observed[1].material_ordinal=1;
        return cup_opening_draw_3ds_capture_batch(&draw,cam,&pass,views,source_rows,2,p);
    }
    if (clear_only) {
        const CupOpeningObservedDraw3ds extra={0};
        const CupOpeningObservedPass3ds pass={&camera_obj,NULL,g,e,frame,rev,0,
            {23,97,181,39},CUP_OPENING_D24_NATIVE_ZERO,0xcau,
            clear_only==3?2u:CUP_OPENING_CLEAR_ONLY_VERIFIED,
            clear_only==2?&extra:NULL,0};
        return cup_opening_draw_3ds_capture_batch(&draw,cam,&pass,NULL,NULL,0,p);
    } else {
        *p=(CupOpeningDrawPlan3ds){plan_rows,no_rows?0u:2u,0x3f800000u,0x11223344u,0x55667788u,0};
    }
    return 1;
}
static bool sprite_auth(void *c,uint32_t g,uint32_t e,uint32_t f,uint32_t r,
    const CupStageSpritePageRoute *route,uint32_t p,const CupPicaSpriteDraw *d)
{ (void)c;(void)g;(void)e;(void)f;(void)r;(void)route;(void)p;(void)d;return false; }
static bool pipeline(void *c,const CupPicaSpriteDraw *d,CupPicaSpritePipeline *p)
{ (void)c;(void)d;(void)p;return false; }
static void configure(void *c,const CupPicaSpriteDraw *d,C3D_Tex *t)
{ (void)c;(void)d;(void)t; }
int main(void)
{
    uint32_t rejected=0xabcdef01u;
    assert(!cup_opening_c3d_clear_d24s8(99,0xff,&rejected) && rejected==0xabcdef01u);
    assert(!cup_opening_c3d_clear_d24s8(CUP_OPENING_D24_NATIVE_ZERO,0,NULL));
    const CupOpeningDrawOps3ds ops={&draw,capture,sprite_auth,{pipeline,configure}};
    assert(cup_opening_draw_3ds_bind(&draw,&boot,&offscreen,&cache,scratch,3,&ops));
    assert(!cup_opening_draw_3ds_has_source(&draw));
    assert(!cup_opening_draw_3ds_bind_source(&draw,&bank,&catalog,&meshes));
    bank.catalog=&catalog;
    assert(cup_opening_draw_3ds_bind_source(&draw,&bank,&catalog,&meshes));
    assert(cup_opening_draw_3ds_has_source(&draw));
    cache.owner=&cache;cache.generation=generation;
    boot.owner=&boot;boot.generation=generation;boot.opening_drawing=1;boot.session.busy=1;
    boot.session.phase=CUP_ORIGINAL_BOOT_OPENING;boot.session.boot_epoch=epoch;boot.session.frame=1;
    target.frameBuf.width=CUP_OPENING_RT_WIDTH;target.frameBuf.height=CUP_OPENING_RT_HEIGHT;
    target.frameBuf.colorFmt=GPU_RB_RGBA8;target.frameBuf.depthFmt=GPU_RB_DEPTH24_STENCIL8;
    target.frameBuf.colorBuf=&gpu_color;target.frameBuf.depthBuf=&gpu_depth;
    offscreen.owner=&offscreen;offscreen.camera=&camera;offscreen.target=&target;
    offscreen.generation=generation;offscreen.last_frame=1;offscreen.busy=1;
    for (uint32_t i=0;i<2;++i) {
        views[i].camera=&camera_obj;views[i].renderer=&renderer[i];views[i].generation=generation;views[i].frame=1;
    }
    no_rows=1;
    assert(!cup_opening_draw_3ds_render(&draw,&components) && !cleared && !sealed);
    no_rows=0;
    CupStageSpritePageRoute copied_route=routes[0];
    CupOpeningPageMeshRow copied_mesh=mesh_rows[0];
    forged_rows[0]=rows[0];forged_rows[1]=rows[1];
    plan_rows=forged_rows;
    forged_rows[0].route=&copied_route;
    assert(!cup_opening_draw_3ds_render(&draw,&components) && !cleared && !calls);
    forged_rows[0].route=rows[0].route;forged_rows[0].mesh=&copied_mesh;
    assert(!cup_opening_draw_3ds_render(&draw,&components) && !cleared && !calls);
    forged_rows[0].mesh=&mesh_rows[1];
    assert(!cup_opening_draw_3ds_render(&draw,&components) && !cleared && !calls);
    plan_rows=rows;
    CupOpeningDrawRow3ds out=rows[1];
    assert(!cup_opening_draw_3ds_resolve_row(&draw,&components,generation,epoch,1,revision,&views[0],0,&out));
    use_resolver=1;wrong_material=1;
    assert(!cup_opening_draw_3ds_render(&draw,&components) && !cleared && !calls);
    wrong_material=0;
    assert(cup_opening_draw_3ds_render(&draw,&components) && cleared==1 && sealed==1 && calls==2);
    offscreen.completed_frame=1;
    assert(!cup_opening_draw_3ds_settle(&draw,generation,1));
    offscreen.busy=0;
    assert(cup_opening_draw_3ds_settle(&draw,generation,1) && cache.done==1);
    assert(!cup_opening_draw_3ds_settle(&draw,generation,1));
    offscreen.busy=1;
    boot.session.frame=2;offscreen.last_frame=2;views[0].frame=2;views[1].frame=2;fail_second=1;
    assert(!cup_opening_draw_3ds_render(&draw,&components) && cleared==2 && sealed==2 && calls==4);
    offscreen.busy=0;
    assert(!cup_opening_draw_3ds_settle(&draw,generation,2) && cache.done==1);
    offscreen.pending_frame=2;
    assert(!cup_opening_draw_3ds_drain(&draw) && cache.done==1 && offscreen.pending_frame==2);
    drain_ready=1;
    assert(cup_opening_draw_3ds_drain(&draw) && cache.done==2 && !offscreen.pending_frame);
    assert(cup_opening_draw_3ds_drain(&draw));
    boot.session.frame=19;
    boot.session.phase=CUP_ORIGINAL_BOOT_TITLE;
    assert(cup_opening_draw_3ds_drain(&draw));
    offscreen.pending_frame=2;
    assert(!cup_opening_draw_3ds_drain(&draw) && offscreen.pending_frame==2);
    offscreen.pending_frame=0;
    cache.done=1;
    assert(!cup_opening_draw_3ds_drain(&draw) && cache.done==1);
    cache.done=2;
    cache.generation++;
    assert(!cup_opening_draw_3ds_drain(&draw));
    cache.generation=generation;
    offscreen.busy=1;
    assert(!cup_opening_draw_3ds_drain(&draw));
    boot.session.phase=CUP_ORIGINAL_BOOT_OPENING;
    use_resolver=0;
    boot.session.frame=3;offscreen.last_frame=3;
    clear_only=2;
    assert(!cup_opening_draw_3ds_render(&draw,&components) && !plain_clears);
    clear_only=3;
    assert(!cup_opening_draw_3ds_render(&draw,&components) && !plain_clears);
    clear_only=1;
    cache.open=true;
    assert(!cup_opening_draw_3ds_render(&draw,&components) && !plain_clears);
    cache.open=false;
    assert(cup_opening_draw_3ds_render(&draw,&components) && plain_clears==1 && sealed==2 && calls==4);
    offscreen.completed_frame=3;offscreen.busy=0;
    assert(cup_opening_draw_3ds_settle(&draw,generation,3) && cache.done==2);
    offscreen.busy=1;
    boot.session.frame=4;offscreen.last_frame=4;
    stale_on_clear=1;
    assert(!cup_opening_draw_3ds_render(&draw,&components) && plain_clears==2 && sealed==2 && calls==4);
    ++epoch;
    assert(!cup_opening_draw_3ds_render(&draw,&components) && cleared==2 && sealed==2);
    C3D_Tex handle={0},unexpected={0};
    draw.pages=&bank.cache; bank.owner=&bank; bank.offscreen=&offscreen; bank.generation=generation;
    bank.cache.owner=&bank.cache; bank.cache.generation=generation;
    bank.cache.texture_ctx=&draw.texture_gate; bank.cache.open=true; bank.cache.busy=true;
    bank.cache.issued=4; bank.cache.done=2;
    CupPicaResidentPage *resident=&bank.cache.entries[0];
    resident->bytes=256;resident->last_frame=2;
    resident->texture.handle=&handle;resident->texture.owner=&resident->texture;
    resident->texture.ctx=&draw.texture_gate;
    draw.render.owner=&draw.render; draw.busy=1;
    assert(cup_opening_draw_3ds_page_permit(&draw,NULL,CUP_PICA_BEFORE_CREATE));
    assert(!cup_opening_draw_3ds_page_permit(&draw,&unexpected,CUP_PICA_BEFORE_RETIRE));
    assert(cup_opening_draw_3ds_page_permit(&draw,&handle,CUP_PICA_BEFORE_RETIRE));
    draw.render.unit0_bound=&handle;
    assert(!cup_opening_draw_3ds_page_permit(&draw,&handle,CUP_PICA_BEFORE_RETIRE));
    draw.render.unit0_bound=NULL;
    resident->last_frame=4;
    assert(!cup_opening_draw_3ds_page_permit(&draw,&handle,CUP_PICA_BEFORE_RETIRE));
    bank.cache.busy=false;
    assert(!cup_opening_draw_3ds_page_permit(&draw,&handle,CUP_PICA_BEFORE_BORROW));
    draw.render.submitting=true;
    assert(cup_opening_draw_3ds_page_permit(&draw,&handle,CUP_PICA_BEFORE_BORROW));
    draw.render.submitting=false;
    draw.render.owner=NULL;draw.busy=0;offscreen.busy=0;bank.cache.open=false;bank.cache.busy=true;
    assert(!cup_opening_draw_3ds_page_permit(&draw,&handle,CUP_PICA_BEFORE_RETIRE));
    bank.cache.done=4;
    assert(cup_opening_draw_3ds_page_permit(&draw,&handle,CUP_PICA_BEFORE_RETIRE));
    assert(!cup_opening_draw_3ds_page_permit(&draw,NULL,CUP_PICA_BEFORE_CREATE));
    return 0;
}
