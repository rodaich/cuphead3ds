/* Controlled source/provider fixture for the generated original method. */
#include "cuphead_gameobject_activation.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_renderer_material.h"
#include "cuphead_unity_sprite_sites.h"
#include "cuphead_unity_sprite_state.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
#define ANIMATION UINT32_C(0x02000a11)
static _Alignas(8) unsigned char arena[4096];
static unsigned char *objects[4],*renderers[2],*shared;
static CupBoundSpriteLinks links[2];
static const CupRenderObjectKey asset={1,7,0};
static uint32_t state_order[4],transitions,queries,clones,disposed,generation;
extern void cup_aot_06003d0b(unsigned char *,uint32_t);

static int prepare(void *context,const unsigned char *target,uint32_t old,uint32_t next,
                   const CupActiveChange *list,uint32_t n)
{
    uint32_t observed=2;
    return context==arena && n==1 && list[0].owner==target && list[0].was_active_in_hierarchy==old
        && list[0].next_active_in_hierarchy==next && cup_u_read_gameobject_active_self(target,&observed)
        && observed==old;
}
static int commit(void *context,const unsigned char *target,uint32_t next,
                  const CupActiveChange *list,uint32_t n)
{
    uint32_t value=2;
    if (context!=arena || transitions>=4 || n!=1 || list[0].owner!=target ||
        !cup_u_read_gameobject_active_self(target,&value) || value!=next)
        return 0;
    for (uint32_t i=1;i<4;++i)
        if (objects[i]==target) {
            state_order[transitions++]=(i<<1)|next;
            return 1;
        }
    return 0;
}
static int lookup(void *context,uint32_t g,const unsigned char *owner,unsigned char **out)
{
    uint32_t active=0;
    if (context!=arena || g!=generation || !cup_u_read_gameobject_active_self(owner,&active) || !active)
        return 0;
    for (uint32_t i=0;i<2;++i)
        if (objects[i+1]==owner) {
            ++queries;
            *out=renderers[i];
            return 1;
        }
    return 0;
}
static const unsigned char *resolve(void *ctx,uint32_t tag,CupRenderObjectKey key)
{
    return ctx==arena && tag==CUP_U_MATERIAL_ASSET && key.file==asset.file
        && key.path_lo==asset.path_lo && key.path_hi==asset.path_hi ? shared : 0;
}
static int clone(void *context,uint32_t g,const unsigned char *renderer,
                 const unsigned char *source,uint32_t *token)
{
    if (context!=arena || g!=generation || source!=shared ||
        (renderer!=renderers[0] && renderer!=renderers[1]))
        return 0;
    *token=90u+(++clones);
    return 1;
}
static void dispose(void *context,uint32_t g,uint32_t token)
{
    if (context==arena && g==generation && (token==91u || token==92u))
        ++disposed;
}
static unsigned char *field(const unsigned char *bytes)
{
    const uint32_t word=(uint32_t)bytes[0]|(uint32_t)bytes[1]<<8|(uint32_t)bytes[2]<<16|(uint32_t)bytes[3]<<24;
    return (unsigned char *)(uintptr_t)word;
}

int main(void)
{
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    generation=cup_rt_generation();
    CupTransformBoot rows[4];
    for (uint32_t i=0;i<4;++i) {
        unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4),*transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
        CHECK(owner && transform && cup_u_register(owner,owner) && cup_u_register(transform,owner));
        objects[i]=owner;
        rows[i].transform=transform;
        rows[i].parent_index=i ? 0u : UINT32_MAX;
        CHECK(cup_u_publish_gameobject_active_self(owner,(i==0 || i==3)));
    }
    CHECK(cup_u_publish_transform_hierarchy(rows,4,CUP_NATIVE_TRANSFORM));
    unsigned char *anim=cup_rt_new(ANIMATION,20);
    CHECK(anim && cup_u_register(anim,objects[0]));
    for (uint32_t i=0;i<3;++i)
        CHECK(cup_rt_store_ref(anim+i*4,objects[i+1],CUP_NATIVE_GAMEOBJECT));
    static const CupGameObjectActivationServices activation={arena,prepare,commit};
    static const CupRendererMaterialBackend materials={clone,dispose};
    CHECK(cup_u_bind_gameobject_activation(&activation));
    CHECK(cup_u_begin_renderer_materials(generation,&materials,arena));
    CHECK(cup_u_bind_sprite_renderer_queries(generation,lookup,arena));
    shared=cup_u_new_render_asset_identity(CUP_U_MATERIAL_ASSET,asset);
    CHECK(shared);
    for (uint32_t i=0;i<2;++i) {
        renderers[i]=cup_rt_new(CUP_NATIVE_SPRITE_RENDERER,cup_u_sprite_renderer_payload_bytes());
        CupRenderObjectKey key={1,i+10,0},nil={0,0,0};
        const CupSpriteAuthoredLinks authored={key,nil,&asset,1};
        CHECK(renderers[i] && cup_u_register(renderers[i],objects[i+1]) &&
              cup_u_bind_sprite_links(&links[i],renderers[i],key,&authored,resolve,arena) &&
              cup_u_enroll_renderer_material(generation,renderers[i],&links[i]));
    }
    cup_aot_06003d0b(anim,1);
    unsigned char *cuphead=field(anim+16);
    CHECK(transitions==2 && state_order[0]==3 && state_order[1]==6 && queries==1 && clones==1);
    CHECK(field(anim+12)==renderers[0] && cuphead!=shared && cup_rt_typeof(cuphead)==CUP_U_MATERIAL_INSTANCE);
    cup_aot_06003d0b(anim,0);
    unsigned char *mugman=field(anim+16);
    CHECK(transitions==4 && state_order[2]==2 && state_order[3]==5 && queries==2 && clones==2);
    CHECK(field(anim+12)==renderers[1] && mugman!=cuphead && mugman!=shared && cup_rt_typeof(mugman)==CUP_U_MATERIAL_INSTANCE);
    cup_aot_06003d0b(anim,0);
    CHECK(transitions==4 && queries==3 && clones==2 && field(anim+16)==mugman);
    CHECK(cup_u_end_renderer_materials(generation) && disposed==2);
    return 0;
}
