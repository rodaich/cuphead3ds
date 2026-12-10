#include "cuphead_root_pack_draw.h"
#include "cuphead_scene_destination_world.h"
#include "cuphead_unity_sprite_state.h"
#include "cuphead_unity_create.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"

static _Alignas(8) unsigned char arena[4096];
static unsigned char texels[256],*sprite,*material;
static uint32_t done,loads,uploads,witness;
static int device;
static const CupRenderObjectKey key_renderer={1,41,0},key_sprite={1,42,0},key_material={1,43,0};
static const unsigned char *asset(void *ctx,uint32_t type,CupRenderObjectKey key)
{
    (void)ctx;
    if (key.file!=1 || key.path_hi) return 0;
    if (type==CUP_U_SPRITE_ASSET && key.path_lo==42) return sprite;
    return type==CUP_U_MATERIAL_ASSET && key.path_lo==43 ? material : 0;
}

static int start(void *ctx,uint32_t index,uint32_t *handle)
{ if (ctx || index!=12) return 0; ++loads; *handle=9; return 1; }
static int get_done(void *ctx,uint32_t handle,uint32_t *out)
{ if (ctx || handle!=9) return 0; *out=done; return 1; }
static int count(void *ctx,int32_t *value) { if (ctx) return 0; *value=0; return 1; }
static int progress(void *ctx,uint32_t handle,uint32_t *value)
{ if (ctx || handle!=9) return 0; *value=0x3f800000; return 1; }
static int report(void *ctx,uint32_t value) { return !ctx && value==0x3f800000; }
static int finish(void *ctx) { return !ctx && done==1; }
static int uncalled_scene_order(const CupSceneComponentRow *r,uint32_t n,uint32_t *p,void *ctx)
{ (void)r;(void)n;(void)p;(void)ctx; return 0; }

static bool resolve(void *ctx,uint32_t g,CupPicaPageKey key,CupPicaPageData *p)
{
    if (ctx || g!=1 || key.file!=3 || key.path_lo!=44 || key.path_hi!=2 || key.page!=8) return false;
    *p=(CupPicaPageData){8,8,texels,sizeof texels};
    return true;
}
static bool fence(void *ctx,uint32_t g,uint64_t f) { return !ctx && g==1 && f==6; }
static bool permit(void *ctx,void *handle,CupPicaTextureUse use)
{ return !ctx && (use==CUP_PICA_BEFORE_CREATE ? !handle : handle==&device); }
static void *create(void *ctx,uint16_t w,uint16_t h) { return !ctx && w==8 && h==8 ? &device : 0; }
static bool upload(void *ctx,void *h,const void *p,size_t n)
{ if (ctx || h!=&device || p!=texels || n!=sizeof texels) return false; ++uploads; return true; }
static void destroy(void *ctx,void *handle) { (void)ctx;(void)handle; }

static bool authority(void *ctx,uint32_t g,uint64_t frame,const CupStageSpritePageRoute *route,
                      uint32_t page,const CupPicaSpriteDraw *draw)
{
    ++witness;
    return !ctx && g==1 && frame==6 && route->sprite.path_lo==42 && page==8 && draw->order==7;
}

int main(void)
{
    static CupSceneDestinationAsync op;
    static CupBoundSpriteLinks links;
    static CupPicaPageCache cache;
    static const uint16_t name[]={82,80};
    const CupVerifiedSceneHandoff authored={4,9,12,name,2};
    const CupSceneDestinationBackend loader={0,start,get_done,count,progress,report,finish};
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *renderer=cup_rt_new(CUP_NATIVE_SPRITE_RENDERER,cup_u_sprite_renderer_payload_bytes());
    unsigned char *transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    sprite=cup_u_new_render_asset_identity(CUP_U_SPRITE_ASSET,key_sprite);
    material=cup_u_new_render_asset_identity(CUP_U_MATERIAL_ASSET,key_material);
    if (!go || !renderer || !transform || !sprite || !material || !cup_u_register(go,go)
        || !cup_u_register(renderer,go) || !cup_u_register(transform,go) ||
        !cup_u_publish_transform_parent(transform,0,CUP_NATIVE_TRANSFORM) ||
        !cup_u_publish_gameobject_active_self(go,1))
        return 2;
    const CupSpriteAuthoredLinks assets={key_renderer,key_sprite,&key_material,1};
    const CupSpriteRendererAppearance appearance={1,0,0,0,0,0,{0,0,0,0x3f800000}};
    if (!cup_u_bind_sprite_links(&links,renderer,key_renderer,&assets,asset,0) ||
        !cup_u_publish_sprite_renderer_appearance(renderer,&appearance)) return 3;
    const CupSceneMembershipComponent all[]={{transform,transform,0},{renderer,transform,1}};
    const CupSceneWorldRoot root={transform,all,2};
    const CupMaterializedSceneWorld world={1,12,9,&root,1,uncalled_scene_order,0};
    const CupPicaPageOps source={resolve,fence};
    const CupPicaTextureOps gpu={permit,create,upload,destroy};
    if (!cup_pica_pages_init(&cache,1,256,&source,0,&gpu,0) || !cup_pica_pages_begin(&cache,1,6)) return 4;

    static const CupPicaSpriteVertex vertices[3]={{{0,0,0,1},{0,0},{0,0,0,1}},
        {{1,0,0,1},{1,0},{0,0,0,1}},{{1,1,0,1},{1,1},{0,0,0,1}}};
    static const uint16_t indices[3]={0,1,2};
    CupPicaSpriteDraw draw={&links,renderer,sprite,material,0,7,vertices,indices,3,3};
    CupStageSpritePageRoute route={key_renderer,key_sprite,{3,44,2},{0,0,0}};
    CupPicaPageTicket ticket;
    ticket.frame=77;
#define PREPARE(fn) cup_u_prepare_root_pack_draw(&op,transform,&route,8,&draw,fn,0,&cache,&ticket)
    if (PREPARE(authority) ||
        !cup_scene_destination_start(&op,&loader,&authored,0x240222,4,9,cup_rt_intern_string(name,2)) ||
        loads!=1 || !cup_scene_destination_publish_world(&op,&world) ||
        cup_scene_destination_step(&op,1)!=CUP_SCENE_ASYNC_WAIT || PREPARE(authority) ||
        uploads || witness || ticket.frame!=77) return 5;
    done=1;
    if (cup_scene_destination_step(&op,2)!=CUP_SCENE_ASYNC_DONE ||
        PREPARE(0) || !cup_u_publish_gameobject_active_self(go,0) || PREPARE(authority) ||
        !cup_u_publish_gameobject_active_self(go,1)) return 6;
    route.alpha.file=1;
    if (PREPARE(authority) || uploads || witness) return 7;
    route.alpha.file=0;
    draw.order=8;
    if (PREPARE(authority) || uploads || witness!=1 || ticket.frame!=77) return 8;
    draw.order=7;
    if (!PREPARE(authority) || uploads!=1 || witness!=2 || ticket.frame!=6 ||
        !cup_pica_pages_ticket_slot(&cache,&ticket) || ticket.key.page!=8) return 9;
    if (!cup_u_scene_membership_remove(1,transform) || PREPARE(authority) ||
        uploads!=1 || witness!=2) return 10;
    return cup_pica_pages_seal(&cache,1) && cup_pica_pages_ack(&cache,1,6) &&
           cup_pica_pages_close(&cache,1) ? 0 : 11;
}
