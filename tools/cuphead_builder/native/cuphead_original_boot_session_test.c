#include "cuphead_original_boot_session.h"
#include "cuphead_first_awake.h"
#include "cuphead_boot_statics.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_scene_view_state.h"
#include "../platform/cuphead_original_device_boot.h"

static _Alignas(8) unsigned char arena[8192];
static CupOriginalDeviceBoot device;
#define session device.session
#define device_pipeline device.pipeline
#define title_loader device.title
static unsigned char *boot,*boot_owner,*boot_transform,*boot_camera,*title_owner,*title_transform,*title_renderer;
static unsigned char *title_sprite,*title_material,*title_screen;
static uint32_t schedules,title_updates,opening_schedules;
static CupBoundSpriteLinks title_links;
static uint32_t awake_count, inputs, draws, label, activated, delta_calls, hydration, retired, materialized, retire_attempts;
static unsigned char *wait;
static unsigned mode;
static uint32_t before_count,fx_count,commits,audio_frames;
static unsigned char *effect,*boot_renderer,*boot_sprite,*boot_material;
static CupBoundSpriteLinks boot_links;
static unsigned char src,dst,mat;
static CupOpeningSubmitCpu cpu;
static const CupStartFxRender unity={0};
static uint32_t authored_preloads,ready_calls;
static const uint16_t title_key[]={'s','c','e','n','e','_','t','i','t','l','e'}, atlas_key[]={'z',0x00e1};
static const CupAuthoredPreloadString fixture_names[]={{atlas_key,2u}};
const CupTitlePreloadCatalog cup_original_title_preload_catalog={
    {title_key,11u},{{0x020003b2u,1u,1u,fixture_names},{0x020003afu,0u,0u,0}}
};

static int order(const CupSceneComponentRow *rows,uint32_t n,uint32_t *out,void *opaque)
{
    (void)opaque;
    if (n && (!rows || !out)) return 0;
    for (uint32_t i=0;i<n;++i) out[i]=i;
    return 1;
}

int cup_aot_06000d9b(unsigned char *receiver)
{
    if (receiver!=boot || ++awake_count!=1u || !cup_u_first_awake_request_frame_rate(60)) return 0;
    return cup_u_scene_membership_world_epoch(cup_rt_generation())==1u;
}
static const uint32_t authored_actions[]={19u};
static const Cup3dsDigitalAction authored_mapping[]={{19u,1u<<4}};
static CupRewiredButtonProfile authored_profile;

static int select_input(void *context,const Cup3dsHidSample *sample,uint32_t phase,CupDeviceBootDigitalInput *out)
{
    uint32_t value=123u;
    CupDeviceBootFrameTiming unavailable={7,8};
    if (cup_original_device_boot_read_frame_timing(&device,sample->generation,sample->frame,&unavailable) ||
        unavailable.system_tick!=7 || unavailable.elapsed_ticks!=8) return 0;
    if (context!=&inputs || !sample || sample->frame!=inputs+1u ||
        cup_original_device_boot_tick(&device,sample) || cup_original_device_boot_load(&device) ||
        cup_rt_rewired_get_button(authored_profile.receiver,19u,0,&value) || value!=123u) return 0;
    if (mode==4u && phase==CUP_ORIGINAL_BOOT_TITLE) return CUP_DEVICE_BOOT_INPUT_NO_REWIRED;
    *out=(CupDeviceBootDigitalInput){&authored_profile,authored_mapping,1};
    return CUP_DEVICE_BOOT_INPUT_DIGITAL;
}
static int input(void *opaque,const Cup3dsHidSample *sample)
{
    uint32_t held=0,down=0;
    if (!cup_rt_rewired_get_button(authored_profile.receiver,19u,CUP_REWIRED_BUTTON_HELD,&held) ||
        !cup_rt_rewired_get_button(authored_profile.receiver,19u,CUP_REWIRED_BUTTON_DOWN,&down) ||
        held!=1u || down!=(sample->frame==1u) ||
        opaque!=&inputs || ++inputs!=sample->frame || cup_original_boot_session_step(&session,sample) ||
        cup_original_device_boot_opening_sprite(&device,sample->generation,1u,sample->frame,boot_renderer))
        return 0;
    /* Model effect registration by the original flow; rendering contracts
     * below are fixtures, not an activation or graphics result. */
    if (sample->frame==2u) device_pipeline.flow.grain.receiver=effect;
    if (sample->frame==3u && mode==3u) device_pipeline.flow.grain.receiver=0;
    return 1;
}
static int opening_cookie;
static void *opening_expected;
static int schedule_opening(void *opaque,uint32_t g,uint32_t e,uint32_t f)
{
    uint32_t held=0;
    CupDeviceBootFrameTiming time={0};
    if (opaque!=opening_expected || f!=inputs || e!=1u || ++opening_schedules!=f ||
        !cup_original_device_boot_opening_start_scope(&device,g,e,f) ||
        cup_original_device_boot_opening_start_scope(&device,g,e,f+1u) ||
        cup_original_device_boot_opening_start_scope(&device,g,e+1u,f) ||
        !cup_original_device_boot_read_frame_timing(&device,g,f,&time) ||
        !cup_rt_rewired_get_button(authored_profile.receiver,19u,CUP_REWIRED_BUTTON_HELD,&held) || !held)
        return 0;
    return 1;
}

static int draw(void *opaque,uint32_t g,uint32_t epoch,uint32_t frame,uint32_t scene)
{
    uint32_t held=0;
    if (!cup_rt_rewired_get_button(authored_profile.receiver,19u,CUP_REWIRED_BUTTON_HELD,&held) || !held ||
        opaque!=&inputs || g!=cup_rt_generation() || epoch!=scene+1u || frame!=inputs || scene>1 ||
        cup_original_device_boot_opening_start_scope(&device,g,epoch,frame) || (!scene && opening_schedules!=frame))
        return 0;
    ++draws;
    label=scene;
    return 1;
}
static CupPicaPageCache page_cache;
static CupPicaPageTicket page_ticket;
static const unsigned char tiled[256]={0};
static unsigned char gpu_handle;
static unsigned uploads, destroys, page_authorizations;
static const CupStageSpritePageRoute page_route={{1,3,0},{2,9,0},{4,5,0},{0,0,0}};
static const CupStageSpritePageRoute split_route={{1,3,0},{2,9,0},{4,5,0},{4,6,0}};
static const CupStageSpritePageRoute wrong_route={{1,3,0},{2,10,0},{4,5,0},{0,0,0}};
static const CupPicaSpriteVertex triangle[]={
    {{-0.5f,-0.5f,-0.5f,1},{0,0},{1,1,1,1}},
    {{0.5f,-0.5f,-0.5f,1},{1,0},{1,1,1,1}},
    {{0,0.5f,-0.5f,1},{0,1},{1,1,1,1}}
};
static const uint16_t triangle_indices[]={0,1,2};
static bool resolve_page(void *ctx,uint32_t g,CupPicaPageKey key,CupPicaPageData *v)
{
    if (ctx!=&gpu_handle || g!=cup_rt_generation() || key.file!=4 || key.path_lo!=5 ||
        key.path_hi || key.page!=2) return false;
    *v=(CupPicaPageData){8,8,tiled,sizeof tiled};
    return true;
}
static bool gpu_done(void *ctx,uint32_t g,uint64_t f)
{ return ctx==&gpu_handle && g==cup_rt_generation() && f==1; }
static bool permit_page(void *ctx,void *handle,CupPicaTextureUse why)
{ return ctx==&gpu_handle && (why==CUP_PICA_BEFORE_CREATE ? !handle : handle==&gpu_handle); }
static void *create_page(void *ctx,uint16_t w,uint16_t h)
{ return ctx==&gpu_handle && w==8 && h==8 ? ctx : 0; }
static bool upload_page(void *ctx,void *h,const void *src,size_t n)
{ return ctx==&gpu_handle && h==ctx && src==tiled && n==sizeof tiled && ++uploads==1; }
static void destroy_page(void *ctx,void *h)
{ if (ctx==&gpu_handle && h==ctx) ++destroys; }
static const CupPicaPageOps page_ops={resolve_page,gpu_done};
static const CupPicaTextureOps gpu_ops={permit_page,create_page,upload_page,destroy_page};

static bool authorize_page(void *ctx,uint32_t g,uint32_t epoch,uint32_t frame,uint32_t revision,
                           const CupStageSpritePageRoute *route,uint32_t page,const CupPicaSpriteDraw *draw)
{
    ++page_authorizations;
    return ctx==&gpu_handle && epoch==1 && frame==1 && revision && page==2 &&
        draw->renderer==boot_renderer && draw->sprite==boot_sprite && draw->material==boot_material &&
        (route==&page_route || route==&wrong_route) &&
        !cup_original_device_boot_prepare_sprite_page(&device,g,epoch,frame,boot_transform,route,page,
                                     draw,authorize_page,ctx,&page_cache,&page_ticket);
}

static int verify_opening_page(uint32_t g,uint32_t epoch,uint32_t frame)
{
    const CupPicaSpriteDraw draw_packet={&boot_links,boot_renderer,boot_sprite,boot_material,0,0,
                                        triangle,triangle_indices,3,3};
    return cup_pica_pages_init(&page_cache,g,sizeof tiled,&page_ops,&gpu_handle,&gpu_ops,&gpu_handle) &&
        cup_pica_pages_begin(&page_cache,g,frame) &&
        !cup_original_device_boot_prepare_sprite_page(&device,g,epoch+1,frame,boot_transform,
            &page_route,2,&draw_packet,authorize_page,&gpu_handle,&page_cache,&page_ticket) &&
        !cup_original_device_boot_prepare_sprite_page(&device,g,epoch,frame,boot_transform,
            &split_route,2,&draw_packet,authorize_page,&gpu_handle,&page_cache,&page_ticket) &&
        !page_authorizations &&
        !cup_original_device_boot_prepare_sprite_page(&device,g,epoch,frame,boot_transform,
            &wrong_route,2,&draw_packet,authorize_page,&gpu_handle,&page_cache,&page_ticket) &&
        !uploads && !page_ticket.owner && page_authorizations==1 &&
        cup_original_device_boot_prepare_sprite_page(&device,g,epoch,frame,boot_transform,
            &page_route,2,&draw_packet,authorize_page,&gpu_handle,&page_cache,&page_ticket) &&
        uploads==1 && page_authorizations==2 && cup_pica_pages_ticket_slot(&page_cache,&page_ticket) &&
        cup_pica_pages_seal(&page_cache,g) && !cup_pica_pages_ticket_slot(&page_cache,&page_ticket) &&
        cup_pica_pages_ack(&page_cache,g,frame) && cup_pica_pages_close(&page_cache,g) && destroys==1;
}

static int before_cookie;
static void *before_expected;
static int before_effect(void *opaque,uint32_t g,uint32_t epoch,uint32_t frame)
{
    if (opaque!=before_expected) return 0;
    ++before_count;
    CupDeviceBeforeEffectCamera borrowed={0};
    CupCameraAuthoredState view;
    if (!cup_u_read_camera_state(boot_camera,&view) || !view.enabled) return 0;
    view.enabled=0;
    if (!cup_u_publish_camera_state(boot_camera,&view) ||
        cup_original_device_boot_before_effect_camera(&device,g,epoch,frame,&borrowed) || borrowed.camera)
        return 0;
    view.enabled=1;
    view.culling_mask^=1u; /* distinguish current camera from authored source */
    if (!cup_u_publish_camera_state(boot_camera,&view)) return 0;
    return frame==1u &&
        !cup_original_device_boot_before_effect_camera(&device,g,epoch+1u,frame,&borrowed) &&
        !cup_original_device_boot_before_effect_camera(&device,g,epoch,frame+1u,&borrowed) &&
        !borrowed.camera &&
        cup_original_device_boot_before_effect_camera(&device,g,epoch,frame,&borrowed) &&
        borrowed.camera==boot_camera && borrowed.transform==boot_transform && borrowed.owner==boot_owner &&
        borrowed.revision==cup_u_scene_membership_world_revision(g) &&
        borrowed.live_view.enabled==1u && borrowed.live_view.culling_mask==view.culling_mask &&
        borrowed.live_view.fov==view.fov && borrowed.authored==&cup_boot_camera_render_source.authored && borrowed.authored->clear_flags==2u &&
        cup_original_device_boot_opening_sprite(&device,g,epoch,frame,boot_renderer)==&boot_links &&
        !cup_original_device_boot_opening_sprite(&device,g,epoch+1u,frame,boot_renderer) &&
        !cup_original_device_boot_opening_sprite(&device,g,epoch,frame+1u,boot_renderer) &&
        !cup_original_device_boot_opening_sprite(&device,g,epoch,frame,boot_transform) &&
        verify_opening_page(g,epoch,frame) && draw(device.frame_context,g,epoch,frame,0);
}
#ifdef CUP_TITLE_PASS_TEST
/* Only the Citro3D pass edge is stubbed. Title activation, typed links and
 * frame admission run through the same objects as the other boot cases. */
static CupTitlePicaSession pass;
static CupPicaSpriteFrame gpu;
static unsigned began,sealed,submitted,bound_zero;
static bool refuse_second;
bool cup_title_pica_begin(CupTitlePicaSession *p,uint64_t frame)
{ return p==&pass && frame==7 && ++began!=0; }
bool cup_title_pica_seal(CupTitlePicaSession *p)
{ return p==&pass && !gpu.owner && ++sealed!=0; }
bool cup_title_pica_submit_projected(CupTitlePicaSession *p,const CupSpriteOrthoProjection *v,
    uint32_t w,uint32_t h,const CupOpeningPageMeshRow *row,const CupBoundSpriteLinks *links,
    uint32_t order,CupPicaSpriteVertex *vertices,uint32_t cap,CupTitlePicaDrawAuthority authority,
    void *ctx,CupPicaSpriteFrame *f)
{
    static C3D_Tex fixture_texture;
    if (p!=&pass || v->renderer!=title_renderer || w!=400 || h!=240 || !row || links!=&title_links ||
        order!=submitted+5 || !vertices || cap!=3 || !authority || ctx || f!=&gpu || f->owner!=f) return false;
    ++submitted;
    f->unit0_bound=&fixture_texture;
    return !(refuse_second && submitted==2);
}
void C3D_TexBind(int unit,C3D_Tex *tex)
{ if (!unit && !tex) ++bound_zero; }
static bool pipeline(void *p,const CupPicaSpriteDraw *d,CupPicaSpritePipeline *out)
{ (void)p;(void)d;(void)out; return false; }
static void configure(void *p,const CupPicaSpriteDraw *d,C3D_Tex *tex)
{ (void)p;(void)d;(void)tex; }
static bool authority(void *p,uint32_t g,uint32_t rev,uint64_t f,const CupStageSpritePageRoute *r,
                      uint32_t page,const CupPicaSpriteDraw *d)
{ (void)p;(void)g;(void)rev;(void)f;(void)r;(void)page;(void)d; return false; }
static int check_title_pass(uint32_t g,uint32_t epoch,uint32_t frame)
{
    CupSpriteOrthoProjection view={.generation=g,.width=400,.height=240,.frame=frame,.renderer=title_renderer};
    CupSpriteOrthoProjection decoy=view;
    decoy.world_to_gpu_clip[0][0]=1;
    static const CupOpeningPageMeshRow row;
    CupDeviceTitleSpriteDraw order[]={{&view,&row},{&decoy,&row}};
    CupPicaSpriteVertex vertices[3];
    const CupPicaSpriteDrawOps ops={pipeline,configure};
    pass.title=&session.title;
#define DRAW_PASS() cup_original_device_boot_draw_title_sprites(&device,g,epoch,frame,&pass,&gpu, \
         &ops,0,5,400,240,order,2,vertices,3,authority,0)
    if (DRAW_PASS() || began) return 0;
    order[1].view=&view;
    refuse_second=true;
    if (DRAW_PASS() || began!=1 || sealed!=1 || submitted!=2 || bound_zero!=1 ||
        gpu.owner || device.title_sprite_pass) return 0;
#undef DRAW_PASS
    return 1;
}
#endif

int cup_aot_title_update_read_state(void *opaque,unsigned char *r,int32_t *out)
{ (void)opaque; (void)r; (void)out; return 0; }
int cup_aot_title_update_screen(void *opaque,unsigned char *r)
{ (void)opaque; (void)r; return 0; }
int cup_aot_title_set_enabled(void *opaque,unsigned char *r,uint32_t value)
{ (void)opaque; (void)r; (void)value; return 0; }
static int title_play(void *opaque,unsigned char *name)
{ (void)opaque; (void)name; return 0; }
static int title_load(void *opaque,int32_t a,int32_t b,int32_t c,int32_t d,unsigned char *obj)
{ (void)opaque; (void)a; (void)b; (void)c; (void)d; (void)obj; return 0; }
int cup_aot_title_update_original(const CupTitleUpdateCalls *calls,unsigned char *r)
{
    const CupTitleScreenServices *service=calls->context;
    uint32_t held;
    if (r!=title_screen || service!=&device.title_screen || service->set_enabled!=cup_aot_title_set_enabled ||
        !cup_rt_rewired_get_button(authored_profile.receiver,19u,0,&held) || held!=1u ||
        cup_original_device_boot_update_title(&device,cup_rt_generation(),2,session.frame)) return 0;
    ++title_updates;
    return mode!=9u;
}
static int title_schedule(void *opaque,uint32_t g,uint32_t epoch,uint32_t frame)
{
    if (opaque!=&inputs || ++schedules!=1 || draws!=3 || audio_frames ||
        cup_original_device_boot_update_title(&device,g,epoch+1u,frame) ||
        cup_original_device_boot_update_title(&device,g,epoch,frame+1u)) return 0;
    if (mode==8u) return 1; /* missing original schedule slot */
    const int ok=cup_original_device_boot_update_title(&device,g,epoch,frame);
    if (cup_original_device_boot_update_title(&device,g,epoch,frame)) return 0;
    return ok;
}

static int title_audio_tick(void *opaque,uint32_t g,uint32_t epoch,uint32_t frame)
{
    if (opaque!=&audio_frames || audio_frames || draws!=3u || device.title_drawing || schedules!=1u ||
        g!=cup_rt_generation() || epoch!=cup_u_scene_membership_world_epoch(g) ||
        frame!=session.frame || !cup_title_scene_request_is_active(&session.title) ||
        cup_original_device_boot_title_sprite(&device,g,epoch,frame,title_renderer)) return 0;
    ++audio_frames;
    return mode!=7u;
}

static int title_audio_retire(void *opaque)
{
    return opaque==&audio_frames;
}

static int title_draw(void *opaque,uint32_t g,uint32_t epoch,uint32_t frame)
{
#ifdef CUP_TITLE_PASS_TEST
    if (!check_title_pass(g,epoch,frame)) return 0;
#endif
    return audio_frames==1u && cup_original_device_boot_title_sprite(&device,g,epoch,frame,title_renderer)==&title_links &&
        !cup_original_device_boot_title_sprite(&device,g,epoch,frame+1u,title_renderer) &&
        !cup_original_device_boot_title_sprite(&device,g,epoch-1u,frame,title_renderer) &&
        !cup_original_device_boot_title_sprite(&device,g,epoch,frame,boot_renderer) &&
        draw(opaque,g,epoch,frame,1);
}
/* This fixture has a stand-in draw entry; it must not dispatch original FX. */
static int unused_resource_check(void *opaque,unsigned char *effect,uint32_t *out)
{ (void)opaque;(void)effect;(void)out;__builtin_trap(); }

static int compose(void *opaque,uint32_t g,uint32_t epoch,uint32_t frame,unsigned char *fx,CupOpeningSceneTargets *t)
{
    if (opaque!=&fx_count || fx!=effect || (frame!=2u && frame!=3u)) return 0;
    ++fx_count;
    *t=(CupOpeningSceneTargets){g,epoch,frame,fx,&src,&dst};
    return 1;
}
static int frame_active(void *opaque,const CupOpeningSceneTargets *t)
{
    return opaque==&fx_count && t->frame==session.frame && t->effect==effect;
}
static int finish(void *opaque,const CupOpeningSceneTargets *t,int commit)
{
    if (!frame_active(opaque,t)) return 0;
    if (!commit) return mode==2u;
    ++commits;
    return draw(&inputs,t->generation,t->epoch,t->frame,0);
}
static int cpu_active(void *c,const CupOpeningCpuTicket *t) { (void)c;(void)t;return 1; }
static int cpu_capture(void *c,const CupOpeningCpuTicket *t,const CupOpeningMaterial *m,
                       CupOpeningCpuDraw *d) { (void)c;(void)t;(void)m;(void)d;return 1; }
static int cpu_publish(void *c,const CupOpeningCpuTicket *t,const CupOpeningRasterSurface *d)
{ (void)c;(void)t;(void)d;return 1; }

int cup_opening_render_draw_with_scene_services(CupOpeningRenderDraw *d,const CupStartFxRender *v,
    void *c,CupOpeningRenderActive active,CupOpeningRenderBlit submit,CupOpeningRenderPlain plain,CupOpeningRenderExtent extent,CupOpeningRenderSettings settings,uint32_t e,
    unsigned char *fx,unsigned char *s,unsigned char *t)
{
    const uint32_t g=cup_rt_generation();
    return !plain && !extent && !settings && d==&device.opening_frame.draw && v==&unity && fx==effect && s==&src && t==&dst &&
        active(c,g,e) && submit(c,g,e,s,t,&mat,0,0);
}
int cup_opening_submit_cpu(void *c,uint32_t g,uint32_t e,unsigned char *s,unsigned char *t,
    unsigned char *m,uint32_t pass,const CupOpeningMaterial *data)
{
    return mode!=2u && c==&cpu && cpu.frame==session.frame && g==cup_rt_generation() &&
        e==1u && s==&src && t==&dst && m==&mat && !pass && !data;
}
#ifdef CUP_TITLE_PASS_TEST
static int fixture_effect_receiver(void *context,unsigned char **out)
{
    if (context!=&fx_count) return 0;
    *out=device_pipeline.flow.grain.receiver;
    return 1;
}
static int fixture_effect_chain(void *context,const CupOpeningSceneTargets *t)
{
    return frame_active(context,t) &&
        cup_opening_submit_cpu(&cpu,t->generation,t->epoch,t->source,t->destination,&mat,0,0);
}
#endif
static int dlc(void *opaque,unsigned char **out)
{
    if (opaque!=&authored_preloads || ++authored_preloads!=1u || session.frame!=4u ||
        device_pipeline.services.preload.dlc_load(device_pipeline.services.preload.context,out) ||
        cup_original_boot_session_request_title(&session,1u,0u,out)) return 0;
    *out=0;
    return 1;
}
static int ready(void *opaque,uint32_t type,const CupTitlePreloadCatalog *catalog)
{
    unsigned char *out=wait;
    if (opaque!=&authored_preloads || authored_preloads!=1u || type!=0x020003b2u ||
        catalog!=&cup_original_title_preload_catalog ||
        device_pipeline.services.preload.preload_names(device_pipeline.services.preload.context,type,wait,&out) ||
        out!=wait) return 0;
    if (++ready_calls==1u) return 0;
    ++authored_preloads;
    return 1;
}
static int asset(void *opaque,uint32_t type,const unsigned char *key,unsigned char *option,unsigned char **out)
{
    if (opaque!=&authored_preloads || ++authored_preloads!=3u || type!=0x020003afu || !key || !option) return 0;
    *out=option;
    return 1;
}
static int advance(void *opaque,unsigned char *it,uint32_t *more,unsigned char **value)
{
    if (opaque!=&session) return 0;
    if (session.frame==1u) {
        *more=1u;
        *value=wait;
        return 1;
    }
    const uint16_t label_units[]={'s','c','e','n','e','_','t','i','t','l','e'};
    unsigned char *name=cup_rt_intern_string(label_units,sizeof label_units/sizeof *label_units);
    unsigned char *operation=0,*value_check=wait;
    CupStartPreload *p=&device_pipeline.services.preload;
    if (!p->dlc_load(p->context,&value_check) || value_check ||
        p->preload_names(p->context,0x020003b2u,name,&value_check) || value_check ||
        !p->preload_names(p->context,0x020003b2u,name,&value_check)) return 0;
    const unsigned char *slot=cup_rt_array_reference_slot(value_check,CUP_START_PRELOAD_NAMES,0u);
    uint16_t unit;
    if (!slot) return 0;
    const uint32_t address=(uint32_t)slot[0] | (uint32_t)slot[1]<<8 | (uint32_t)slot[2]<<16 | (uint32_t)slot[3]<<24;
    if (!cup_rt_string_char_at((const unsigned char *)(uintptr_t)address,1u,&unit) || unit!=0x00e1 ||
        !p->load_asset(p->context,0x020003afu,name,wait,&value_check) || value_check!=wait)
        return 0;
    for (uint32_t i=88u;i<92u;++i) it[i]=255u;
    if (session.frame!=4u || !name || !cup_rt_store_ref(it+40u,name,CUP_MANAGED_STRING_TAG) ||
        !cup_u_boot_store_flag(0x8c91cu,1u) ||
        !device_pipeline.services.preload.load_scene_async(device_pipeline.services.preload.context,1u,0u,&operation))
        return 0;
    *more=0;
    return 1;
}
static CupFirstStartStep start(CupFirstStart *s,uint32_t frame,unsigned char *receiver,CupFirstStartContinuation *hook)
{
    (void)hook;
    unsigned char *iterator=cup_rt_new(CUP_FIRST_START_ITERATOR,92u);
    return cup_first_start(s,frame,receiver,iterator,advance,&session);
}
static int scaled_dt(void *ctx,uint32_t *word)
{
    CupDeviceBootFrameTiming timing={17,19};
    const uint32_t g=cup_rt_generation(),f=session.frame;
    if (cup_original_device_boot_read_frame_timing(&device,g,f-1u,&timing) ||
        cup_original_device_boot_read_frame_timing(&device,g+1u,f,&timing) ||
        timing.system_tick!=17 || timing.elapsed_ticks!=19 ||
        !cup_original_device_boot_read_frame_timing(&device,g,f,&timing) ||
        timing.system_tick!=UINT64_C(0x100000015) || timing.elapsed_ticks!=55u ||
        ctx!=&delta_calls || f!=++delta_calls+1u) return 0;
    *word=session.frame==2u?0u:UINT32_C(0x3d800000); /* paused, then 1/16 each frame */
    return 1;
}
typedef struct { CupBootStartFlow *flow; uint32_t bits,calls; } FrameDeltaProbe;
static int probe_delta(void *ctx,uint32_t *word)
{
    FrameDeltaProbe *p=ctx;
    uint32_t rejected=11u;
    if (cup_boot_start_flow_delta_time(p->flow,&rejected) || rejected!=11u) return 0;
    ++p->calls;
    *word=p->bits;
    return 1;
}

static int test_frame_delta(void)
{
    /* Fresh process or ARM11 image per case; BSS avoids an implicit libc memset. */
    static CupBootStartFlow flow;
    FrameDeltaProbe probe={&flow,0x80000000u,0};
    uint32_t dt=99u,other=88u;
    flow.owner=&flow;
    flow.generation=cup_rt_generation();
    flow.frame=1;
    flow.services.clock=(CupStartFxAnimation){&probe,probe_delta};
    if (cup_boot_start_flow_delta_time(&flow,&dt) || dt!=99u || probe.calls) return 0;
    flow.busy=1;
    if (!cup_boot_start_flow_delta_time(&flow,&dt) || dt!=0x80000000u) return 0;
    probe.bits=0x3d800000u;
    if (!cup_boot_start_flow_delta_time(&flow,&other) || other!=dt || probe.calls!=1u) return 0;
    flow.frame=2;
    if (!cup_boot_start_flow_delta_time(&flow,&dt) || dt!=probe.bits || probe.calls!=2u) return 0;
    flow.frame=3;
    probe.bits=0x7fc00000u;
    return !cup_boot_start_flow_delta_time(&flow,&other) && other==0x80000000u &&
        flow.delta_frame==2u && probe.calls==3u;
}

static int test_invalid_wait_samples(unsigned char *object)
{
    if (!test_frame_delta()) return 0;
    CupStartWaitClock s={0};
    uint32_t ready=9;
    if (!cup_start_wait_clock_begin(&s,1u,object) ||
        cup_start_wait_clock_begin(&s,1u,object) ||
        cup_start_wait_clock_advance(&s,1u,object,0,&ready) ||
        cup_start_wait_clock_advance(&s,3u,object,0,&ready) ||
        cup_start_wait_clock_advance(&s,2u,0,0,&ready) ||
        cup_start_wait_clock_advance(&s,2u,object,UINT32_C(0x7f800000),&ready) ||
        cup_start_wait_clock_advance(&s,2u,object,UINT32_C(0x7fc00000),&ready) ||
        cup_start_wait_clock_advance(&s,2u,object,UINT32_C(0xbc800000),&ready) ||
        ready!=9u || s.last_frame!=1u ||
        !cup_start_wait_clock_advance(&s,2u,object,UINT32_C(0x80000000),&ready) || ready) return 0;
    return 1;
}
static int init_world(unsigned char **owner,unsigned char **transform)
{
    *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    *transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4u);
    return *owner && *transform && cup_u_register(*owner,*owner) &&
        cup_u_register(*transform,*owner) && cup_u_publish_transform_parent(*transform,0,CUP_NATIVE_TRANSFORM) &&
        cup_u_publish_gameobject_active_self(*owner,1u);
}

/* Test-only original-code/scene counterparts, linked only into this fixture. */
static const CupPrefabOwnerSpec boot_owners[]={{.payload_bytes=4u,.parent_owner_index=UINT32_MAX,.active_self=1u}};
static const CupPrefabComponentSpec boot_comps[]={{0,CUP_NATIVE_TRANSFORM,4u},{0,CUP_FIRST_START_RECEIVER,4u},
    {0,CUP_NATIVE_SPRITE_RENDERER,28u},{0,CUP_NATIVE_CAMERA,CUP_CAMERA_PAYLOAD_BYTES}};
const CupBootSceneStructureInfo cup_boot_scene_source_info={1u,1u,4u,1u};
const CupBootCameraRenderSource cup_boot_camera_render_source={.component_index=3u,
    .authored={.clear_flags=2u,.background={0,0,0,0x3f800000u},.viewport={0,0,0x3f800000u,0x3f800000u}}};
const CupSceneForestContract cup_boot_scene_forest_contract={0u,1u,1u,4u,boot_owners,boot_comps};
static const CupRenderObjectKey boot_material_keys[]={{2,11,0}};
static const CupTitleSpriteRow boot_rows[]={
    {0,2,{{1,3,0},{2,9,0},boot_material_keys,1},{1,0,0,0,0,0,{0x3f800000u,0x3f800000u,0x3f800000u,0x3f800000u}}}};
const CupTitleSpriteCatalog cup_original_boot_sprites={1,4,1,boot_rows};
int cup_original_boot_bind_sprites(CupTitleSpriteBindings *state,const CupVerifiedSceneForestInstance *scene,
    CupBoundSpriteLinks *links,uint32_t cap,CupResolveRenderAsset resolve,void *ctx)
{
    return cup_boot_sprites_bind(state,&cup_original_boot_sprites,scene,&cup_boot_scene_forest_contract,
                                links,cap,resolve,ctx);
}
static const unsigned char *resolve_boot(void *ctx,uint32_t type,CupRenderObjectKey key)
{
    if (ctx!=&boot_sprite || key.file!=2 || key.path_hi || awake_count) return 0;
    if (type==CUP_U_SPRITE_ASSET && key.path_lo==9) return boot_sprite;
    if (type==CUP_U_MATERIAL_ASSET && key.path_lo==11) return boot_material;
    return 0;
}
int cup_boot_scene_materialize_structure(uint32_t g,unsigned char **owners,uint32_t n,
                                        unsigned char **components,uint32_t c)
{
    if (g!=cup_rt_generation() || n!=1u || c!=4u || !init_world(&boot_owner,&boot_transform)) return 0;
    boot=cup_rt_new(CUP_FIRST_START_RECEIVER,4u);
    boot_renderer=cup_rt_new(CUP_NATIVE_SPRITE_RENDERER,28u);
    boot_camera=cup_rt_new(CUP_NATIVE_CAMERA,CUP_CAMERA_PAYLOAD_BYTES);
    const CupCameraAuthoredState fixture_view={1,1,0x40a00000u,0x42700000u,0x3e99999au,
        0x447a0000u,0xbf800000u,UINT32_MAX};
    if (!boot || !boot_renderer || !boot_camera || !cup_u_register(boot_camera,boot_owner) ||
        !cup_u_register(boot,boot_owner) ||
        !cup_u_register(boot_renderer,boot_owner) || !cup_u_publish_camera_state(boot_camera,&fixture_view)) return 0;
    owners[0]=boot_owner;
    components[0]=boot_transform;
    components[1]=boot;
    components[2]=boot_renderer;
    components[3]=boot_camera;
    return 1;
}
int cup_boot_start_pipeline_bind_original(CupBootStartPipeline *p,uint32_t g,const CupBootStartPipelineServices *svc)
{
    if (p!=&device_pipeline || p->owner || g!=cup_rt_generation() ||
        svc->preload.context!=&session || svc->preload.load_scene_async!=cup_original_boot_session_request_title)
        return 0;
    p->owner=p;
    p->generation=g;
    p->flow.owner=&p->flow;
    p->flow.generation=g;
    p->flow.original.start=start;
    p->flow.services.clock=svc->boot.clock;
    p->services.preload=svc->preload;
    return cup_start_fx_animation_task_bind(&p->flow.grain,g,&p->flow.services.clock,advance);
}
static int prepare_opening(void *opaque,const CupVerifiedSceneForestInstance *scene)
{
    return opaque==&inputs && scene->owners[0]==boot_owner && scene->components[0]==boot_transform &&
        scene->components[1]==boot && scene->components[2]==boot_renderer && scene->components[3]==boot_camera && !scene->loader_handle &&
        cup_boot_sprites_read(&device.opening_sprites,boot_renderer)==&boot_links &&
        !cup_title_sprites_read(&device.opening_sprites,1,boot_renderer) && !awake_count &&
        !cup_u_scene_membership_world_epoch(scene->generation);
}

/* Test-only counterparts of the private builder-generated title translation
 * unit. They never enter the startup device link or emit original data. */
const CupTitleSceneStructureInfo cup_title_scene_source_info={1u,1u,3u};
static const CupPrefabOwnerSpec title_owners[]={{.payload_bytes=4u,.parent_owner_index=UINT32_MAX,.active_self=1u}};
static const CupPrefabComponentSpec title_components[]={{0u,CUP_NATIVE_TRANSFORM,4u},
    {0u,CUP_NATIVE_SPRITE_RENDERER,28u},{0u,CUP_START_SCREEN_TAG,64u}};
static const CupRenderObjectKey title_material_key={3,11,0};
static const CupTitleSpriteRow title_sprite_rows[]={
    {0,1,{{1,2,0},{3,9,0},&title_material_key,1},{1,0,0,0,0,0,{0,0,0,0x3f800000}}}
};
static const CupTitleSpriteCatalog title_catalog={1,3,1,title_sprite_rows};
const CupSceneForestContract cup_title_scene_forest_contract={1u,1u,1u,3u,title_owners,title_components};
int cup_title_scene_materialize_structure(uint32_t g,unsigned char **owners,uint32_t n,
                                          unsigned char **components,uint32_t c)
{
    if (g!=cup_rt_generation() || n!=1u || c!=3u || ++materialized!=1u ||
        session.frame!=5u || cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_REJECT ||
        !init_world(&title_owner,&title_transform)) return 0;
    title_renderer=cup_rt_new(CUP_NATIVE_SPRITE_RENDERER,cup_u_sprite_renderer_payload_bytes());
    if (!title_renderer || !cup_u_register(title_renderer,title_owner)) return 0;
    title_screen=cup_rt_new(CUP_START_SCREEN_TAG,64);
    const CupAuthoredBehaviour authored={title_screen,CUP_START_SCREEN_TAG,mode!=10u};
    if (!title_screen || !cup_u_register(title_screen,title_owner) ||
        !cup_u_publish_monobehaviour_provenance(title_screen) ||
        !cup_u_restore_authored_behaviour_batch(g,&authored,1)) return 0;
    components[2]=title_screen;
    owners[0]=title_owner;
    components[0]=title_transform;
    components[1]=title_renderer;
    return 1;
}
static const unsigned char *resolve_title(void *ctx,uint32_t type,CupRenderObjectKey key)
{
    if (ctx!=&hydration || hydration!=2u || retired || key.file!=3 || key.path_hi || mode==5u) return 0;
    if (type==CUP_U_SPRITE_ASSET && key.path_lo==9) return title_sprite;
    if (type==CUP_U_MATERIAL_ASSET && key.path_lo==11) return title_material;
    return 0;
}
int cup_original_title_bind_sprites(CupTitleSpriteBindings *bindings,const CupVerifiedSceneForestInstance *scene,
    CupBoundSpriteLinks *links,uint32_t capacity,CupResolveRenderAsset resolve,void *context)
{
    return cup_title_sprites_bind(bindings,&title_catalog,scene,&cup_title_scene_forest_contract,
                                  links,capacity,resolve,context);
}
static int hydrate_title(void *opaque,const CupVerifiedSceneForestInstance *scene)
{
    if (opaque!=&hydration || scene->generation!=cup_rt_generation() ||
        !scene->loader_handle || scene->loader_handle!=title_loader.ticket || scene->owners[0]!=title_owner ||
        scene->components[0]!=title_transform || session.frame!=5u+hydration ||
        cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_REJECT ||
        cup_title_scene_request_is_active(&session.title))
        return -1;
    return hydration++!=0u;
}
static int retire_opening(void *opaque,uint32_t g,uint32_t epoch)
{
    if (opaque!=&hydration || g!=cup_rt_generation() || epoch!=1u || hydration!=2u ||
        cup_title_sprites_read(&title_loader.sprites,title_loader.ticket,title_renderer)!=&title_links ||
        cup_original_device_boot_title_sprite(&device,g,epoch,session.frame,title_renderer) ||
        cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_REJECT) return 0;
    ++retire_attempts;
    if (mode==6u && retire_attempts==1u) return CUP_TITLE_RETIRE_PENDING;
    return ++retired==1u && cup_u_finalize_destroy(boot_renderer) && cup_u_finalize_destroy(boot) && cup_u_finalize_destroy(boot_camera) &&
        cup_u_finalize_destroy(boot_transform) && cup_u_finalize_destroy(boot_owner);
}
static int activate_title(void *opaque,const CupVerifiedSceneForestInstance *scene)
{
    return opaque==&hydration && retired==1u && ++activated==1u &&
        session.frame==(mode==6u?7u:6u) && scene->loader_handle==title_loader.ticket &&
        cup_u_scene_membership_world_epoch(scene->generation)==2u &&
        !cup_title_scene_request_is_active(&session.title) &&
        cup_original_title_loader_step(&title_loader)==CUP_TITLE_LOADER_REJECT && mode!=1u;
}

int main(int argc,char **argv)
{
    (void)argv;
    mode=(unsigned)(argc-1);
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    static const uint8_t excluded[]={0,0,0,0};
    static const uint32_t root_order[]={0};
    const CupOriginalTitleLoaderServices title_services={&hydration,hydrate_title,retire_opening,
        activate_title,excluded,root_order,3u,1u,order,0,&title_links,1u,resolve_title,&hydration};
    const CupStartFxAnimation clock={&delta_calls,scaled_dt};
    wait=cup_rt_new(CUP_START_WAIT_FOR_SECONDS,4u);
    if (!wait) return 12;
    wait[0]=0xcd; wait[1]=0xcc; wait[2]=0xcc; wait[3]=0x3d;
    if (!test_invalid_wait_samples(wait)) return 13;
    static CupOriginalDeviceBootServices svc;
    svc.pipeline.boot.clock=clock;
    svc.pipeline.preload=(CupStartPreload){&authored_preloads,dlc,0,asset,0};
    svc.preload_ready=ready;
    svc.title=title_services;
    svc.context=&inputs;
    svc.prepare=prepare_opening;
    boot_sprite=cup_u_new_render_asset_identity(CUP_U_SPRITE_ASSET,(CupRenderObjectKey){2,9,0});
    boot_material=cup_u_new_render_asset_identity(CUP_U_MATERIAL_ASSET,(CupRenderObjectKey){2,11,0});
    title_sprite=cup_u_new_render_asset_identity(CUP_U_SPRITE_ASSET,(CupRenderObjectKey){3,9,0});
    title_material=cup_u_new_render_asset_identity(CUP_U_MATERIAL_ASSET,title_material_key);
    if (!boot_sprite || !boot_material || !title_sprite || !title_material) return 31;
    svc.opening_sprite_links=&boot_links;
    svc.opening_sprite_capacity=1u;
    svc.opening_resolve_asset=resolve_boot;
    svc.opening_resolve_context=&boot_sprite;
    svc.input=input;
    svc.schedule_opening=schedule_opening;
    if (argc%2) svc.schedule_opening_context=&opening_cookie;
    opening_expected=svc.schedule_opening_context?svc.schedule_opening_context:svc.context;
    svc.select_input=select_input;
    authored_profile=(CupRewiredButtonProfile){cup_rt_new(CUP_REWIRED_PLAYER_TAG,4u),authored_actions,1};
    if (!cup_3ds_rewired_digital_bind(g,&authored_profile,authored_mapping,1)) return 32;
    svc.draw_before_effect=before_effect;
    if (argc%2) svc.draw_before_effect_context=&before_cookie;
    before_expected=svc.draw_before_effect_context?svc.draw_before_effect_context:svc.context;
    svc.draw_title=title_draw;
    svc.schedule_title=title_schedule;
    svc.title_screen=(CupTitleScreenServices){0,title_play,title_load,0};
    svc.title_audio=(CupDeviceTitleAudio){&audio_frames,title_audio_tick,title_audio_retire};
    cpu.active=cpu_active;
    cpu.capture=cpu_capture;
    cpu.publish=cpu_publish;
    svc.opening=(CupOpeningSceneFrameServices){&fx_count,compose,frame_active,finish,&unity,&cpu,0,0,0,{&fx_count,unused_resource_check},0,0,0};
#ifdef CUP_TITLE_PASS_TEST
    svc.opening.effects=fixture_effect_chain;
    svc.opening.effects_context=&fx_count;
    svc.opening.camera_effect=fixture_effect_receiver;
#endif
    svc.excluded_by_dontsave=excluded;
    svc.root_slots=root_order;
    svc.component_count=4u;
    svc.root_count=1u;
    svc.order=order;
    CupOriginalDeviceBootServices bad_audio=svc;
    bad_audio.title_audio.retire=0;
    if (cup_original_device_boot_open(&device,&bad_audio) || device.attempted) return 38;
#ifdef __3DS__
    CupOriginalDeviceBootServices missing_schedule=svc;
    missing_schedule.schedule_opening=NULL;
    if (cup_original_device_boot_open(&device,&missing_schedule) || device.attempted) return 41;
    CupOriginalDeviceBootServices missing_resources=svc;
    missing_resources.opening.resources=(CupOpeningRenderResources){0};
    if (cup_original_device_boot_open(&device,&missing_resources) || device.attempted) return 39;
    CupOriginalDeviceBootServices missing_chain=svc;
    missing_chain.opening.effects=0;
    if (cup_original_device_boot_open(&device,&missing_chain) || device.attempted) return 40;
#endif
    if (!cup_original_device_boot_open(&device,&svc) || cup_original_device_boot_open(&device,&svc) ||
        !cup_original_device_boot_load(&device) ||
        cup_original_device_boot_opening_sprite(&device,g,1u,1u,boot_renderer)) return 3;
    effect=cup_rt_new(CUP_START_FX_COMPONENT,96u);
    if (!effect || !cup_u_register(effect,boot_owner)) return 18;
    unsigned char *op=0;
    if (device_pipeline.services.preload.dlc_load(device_pipeline.services.preload.context,&op) ||
        cup_original_boot_session_request_title(&session,1,0,&op) ||
        cup_original_boot_session_activate_title(&session,97u)) return 4;
    Cup3dsHidSample sample={.generation=g,.frame=1u,.held=1u<<4,.down=1u<<4,
        .system_tick=UINT64_C(0x100000015),.elapsed_ticks=UINT64_MAX};
    if (cup_original_device_boot_tick(&device,&sample) || session.frame || inputs) return 35;
    sample.elapsed_ticks=55u;
    CupDeviceBootFrameTiming unavailable={7,8};
    CupDeviceBeforeEffectCamera not_borrowed={0};
    if (!cup_original_device_boot_tick(&device,&sample) || draws!=1u || label!=0u ||
        cup_original_device_boot_tick(&device,&sample) || title_loader.ticket ||
        cup_original_device_boot_read_frame_timing(&device,g,1u,&unavailable) ||
        unavailable.system_tick!=7 || unavailable.elapsed_ticks!=8 ||
        cup_original_device_boot_before_effect_camera(&device,g,1u,1u,&not_borrowed) ||
        not_borrowed.camera) return 5;
    sample.down=0;
    if (mode==2u || mode==3u) {
        sample.frame=2u;
        if (mode==3u) {
            if (!cup_original_device_boot_tick(&device,&sample)) return 19;
            sample.frame=3u;
        }
        return !cup_original_device_boot_tick(&device,&sample) && session.failed && before_count==1u &&
            fx_count==1u && commits==(mode==3u) ? 0 : 20;
    }
    for (sample.frame=2u;sample.frame<4u;++sample.frame)
        if (!cup_original_device_boot_tick(&device,&sample) || draws!=sample.frame || title_loader.ticket ||
            delta_calls!=sample.frame-1u || session.phase!=CUP_ORIGINAL_BOOT_OPENING) return 14;
    if (before_count!=1u || fx_count!=2u || commits!=2u ||
        !cup_original_device_boot_tick(&device,&sample) || draws!=3u || !title_loader.ticket ||
        delta_calls!=3u || authored_preloads!=3u || session.phase!=CUP_ORIGINAL_BOOT_LOADING ||
        cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_WAIT || materialized || hydration) return 6;
    sample.frame=5u;
    if (!cup_original_device_boot_tick(&device,&sample) || draws!=3u ||
        cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_WAIT || materialized!=1u || hydration!=1u ||
        cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_WAIT || hydration!=1u || retired) return 7;
    sample.frame=6u;
    if (!cup_original_device_boot_tick(&device,&sample) || draws!=3u) return 10;
    CupOriginalTitleLoadStep step=cup_original_title_loader_step(&title_loader);
    if (mode==6u) {
        if (step!=CUP_TITLE_LOADER_WAIT || hydration!=2u || retire_attempts!=1u ||
            retired || activated || session.failed || cup_u_scene_membership_world_epoch(g)!=1u ||
            cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_WAIT || retire_attempts!=1u)
            return 35;
        sample.frame=7u;
        if (!cup_original_device_boot_tick(&device,&sample) || draws!=3u) return 36;
        step=cup_original_title_loader_step(&title_loader);
        if (retire_attempts!=2u) return 37;
    }
    if (mode==5u)
        return step==CUP_TITLE_LOADER_FAIL && session.failed && materialized==1u && hydration==2u &&
            !retired && !activated && !title_links.generation &&
            cup_u_scene_membership_world_epoch(g)==1u ? 0 : 34;
    if (materialized!=1u || hydration!=2u || retired!=1u || activated!=1u) return 10;
    if (mode==1u) {
        sample.frame=7u;
        return step==CUP_TITLE_LOADER_FAIL && session.failed && !cup_title_scene_request_is_active(&session.title) &&
            !cup_original_device_boot_tick(&device,&sample) && draws==3u &&
            cup_original_title_loader_step(&title_loader)==CUP_TITLE_LOADER_REJECT ? 0 : 16;
    }
    if (step!=CUP_TITLE_LOADER_ACTIVE || cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_ACTIVE ||
        activated!=1u) return 10;
    sample.frame=(mode==6u?8u:7u);
    if (cup_original_device_boot_update_title(&device,g,2u,sample.frame)) return 41;
    if (mode==8u || mode==9u)
        return !cup_original_device_boot_tick(&device,&sample) && session.failed && draws==3u &&
            !audio_frames && schedules==1 && title_updates==(mode==9u) ? 0 : 42;
    if (mode==4u || mode==7u)
        return !cup_original_device_boot_tick(&device,&sample) && session.failed && draws==3u &&
            audio_frames==(mode==7u?1u:0u) ? 0 : 33;
    if (!cup_original_device_boot_tick(&device,&sample) || draws!=4u || label!=1u ||
        schedules!=1u || title_updates!=(mode!=10u) ||
        !cup_original_device_boot_load(&device) ||
        cup_original_device_boot_title_sprite(&device,g,2u,sample.frame,title_renderer) ||
        !cup_rt_bind_arena(arena,sizeof arena) || cup_original_device_boot_tick(&device,&sample) ||
        cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_REJECT) return 11;
    return 0;
}

#if defined(__arm__)
/* Freestanding fixture shim; the production link uses its normal CRT. */
void *memset(void *dst,int value,__SIZE_TYPE__ n)
{
    volatile unsigned char *d=dst;
    for (__SIZE_TYPE__ i=0;i<n;++i) d[i]=(unsigned char)value;
    return dst;
}
void *memcpy(void *dst,const void *src,__SIZE_TYPE__ n)
{
    volatile unsigned char *d=dst;
    const volatile unsigned char *s=src;
    for (__SIZE_TYPE__ i=0;i<n;++i) d[i]=s[i];
    return dst;
}
void __aeabi_memcpy4(void *dst,const void *src,unsigned n) { (void)memcpy(dst,src,n); }
void __aeabi_memcpy8(void *dst,const void *src,unsigned n) { (void)memcpy(dst,src,n); }
#endif
