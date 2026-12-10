#include "cuphead_unity_renderer_material.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_sprite_state.h"
#include "cuphead_unity_sprite_sites.h"
#include "cuphead_object_arena.h"

static _Alignas(8) unsigned char arena[4096], other[512];
static CupBoundSpriteLinks a,b,c,d;
static const CupRenderObjectKey shared_key={1,2,3};
static unsigned char *shared;
static uint32_t tries,disposals,mode,disposed[4];
static uint32_t generation, probes;
static unsigned char *query_owner, *empty_owner, *answer;
static unsigned reject_query;
static int callback_ok=1;

static const unsigned char *resolve(void *ctx,uint32_t type,CupRenderObjectKey key)
{
    return ctx==shared && type==CUP_U_MATERIAL_ASSET && key.file==shared_key.file
        && key.path_lo==shared_key.path_lo && key.path_hi==shared_key.path_hi ? shared : 0;
}

static unsigned char *make_renderer(unsigned char *owner,CupBoundSpriteLinks *links,
                                    uint32_t renderer_id,int explicit_null)
{
    unsigned char *r=cup_rt_new(CUP_NATIVE_SPRITE_RENDERER,cup_u_sprite_renderer_payload_bytes());
    CupRenderObjectKey k={1,renderer_id,0}, blank={0};
    const CupSpriteAuthoredLinks authored={k,blank,explicit_null ? &blank : &shared_key,1};
    return r && cup_u_register(r,owner) && cup_u_bind_sprite_links(links,r,k,&authored,resolve,shared) ? r : 0;
}

static int clone(void *ctx,uint32_t g,const unsigned char *renderer,
                 const unsigned char *source,uint32_t *token)
{
    unsigned char *out=shared;
    if (ctx!=arena || source!=shared || g!=generation ||
        cup_u_get_renderer_material(g,renderer,&out) || out!=shared ||
        cup_u_end_renderer_materials(g))
        callback_ok=0;
    ++tries;
    if (mode==1)
        return 0;
    *token=mode==2 ? 77 : 76+tries;
    return 1;
}

static int verified_renderer(void *ctx,uint32_t g,const unsigned char *owner,unsigned char **out)
{
    unsigned char *ignored=shared;
    ++probes;
    if (ctx!=arena || g!=generation
        || cup_u_sprite_sites_get_component(query_owner,&ignored) || ignored!=shared
        || cup_u_sprite_sites_get_material(answer,&ignored) || ignored!=shared
        || cup_u_bind_sprite_renderer_queries(g,verified_renderer,arena)) {
        callback_ok=0;
        return 0;
    }
    if (reject_query || (owner!=query_owner && owner!=empty_owner))
        return 0;
    *out=owner==query_owner ? answer : 0;
    return 1;
}

static void dispose(void *ctx,uint32_t g,uint32_t token)
{
    if (ctx!=arena || g!=generation || disposals>=4 || cup_u_end_renderer_materials(g)) {
        callback_ok=0;
        return;
    }
    disposed[disposals++]=token;
}

int main(void)
{
    const CupRendererMaterialBackend ops={clone,dispose};
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    generation=cup_rt_generation();
    if (!cup_u_begin_renderer_materials(generation,&ops,arena) ||
        cup_u_begin_renderer_materials(generation,&ops,arena)) return 2;
    shared=cup_u_new_render_asset_identity(CUP_U_MATERIAL_ASSET,shared_key);
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    if (!shared || !owner || !cup_u_register(owner,owner)) return 3;
    unsigned char *r=make_renderer(owner,&a,10,0),*s=make_renderer(owner,&b,11,0),
        *t=make_renderer(owner,&c,12,0),*null=make_renderer(owner,&d,13,1);
    if (!r || !s || !t || !null || cup_u_enroll_renderer_material(generation,r,&b)
        || cup_u_enroll_renderer_material(generation,null,&d)
        || !cup_u_enroll_renderer_material(generation,r,&a)
        || !cup_u_enroll_renderer_material(generation,s,&b)
        || !cup_u_enroll_renderer_material(generation,t,&c)
        || cup_u_enroll_renderer_material(generation,r,&a)) return 4;
    query_owner=owner;
    empty_owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    answer=r;
    unsigned char *query=shared;
    if (!empty_owner || !cup_u_register(empty_owner,empty_owner) ||
        cup_u_sprite_sites_get_component(owner,&query) || query!=shared ||
        cup_u_bind_sprite_renderer_queries(generation+1,verified_renderer,arena) ||
        !cup_u_bind_sprite_renderer_queries(generation,verified_renderer,arena) ||
        cup_u_bind_sprite_renderer_queries(generation,verified_renderer,arena) ||
        cup_u_sprite_sites_get_component(r,&query) || probes ||
        !cup_u_sprite_sites_get_component(owner,&query) || query!=r || probes!=1)
        return 13;
    answer=s;
    if (cup_u_sprite_sites_get_component(owner,&query) || query!=r ||
        !cup_u_sprite_sites_get_component(empty_owner,&query) || query || probes!=3)
        return 14;
    reject_query=1;
    if (cup_u_sprite_sites_get_component(owner,&query) || query || probes!=4)
        return 15;
    unsigned char *x=0,*y=0,*unchanged=shared;
    if (!cup_u_sprite_sites_get_material(r,&x) || x==shared ||
        !cup_rt_matches_payload(x,CUP_U_MATERIAL_INSTANCE,4) ||
        !cup_u_get_renderer_material(generation,r,&y) || x!=y || tries!=1)
        return 5;
    mode=1;
    if (cup_u_get_renderer_material(generation,s,&unchanged) || unchanged!=shared || tries!=2)
        return 6;
    mode=2;
    if (cup_u_get_renderer_material(generation,s,&unchanged) || unchanged!=shared || tries!=3 || disposals)
        return 7;
    mode=0;
    uint32_t token=1234;
    const unsigned char *original=0;
    if (!cup_u_get_renderer_material(generation,s,&y) || x==y || y==shared || tries!=4 ||
        cup_u_read_material_instance(generation,r,y,&token) || token!=1234 ||
        cup_u_read_material_instance(generation,r,shared,&token) || token!=1234 ||
        !cup_u_read_material_instance(generation,s,y,&token) || token!=80 ||
        !cup_u_read_material_link(&a,r,0,&original) || original!=shared)
        return 8;
    while (cup_rt_new(CUP_U_MATERIAL_INSTANCE,4)) {}
    if (cup_u_get_renderer_material(generation,t,&unchanged) || unchanged!=shared ||
        tries!=5 || disposals!=1 || disposed[0]!=81) return 9;
    if (!cup_u_finalize_destroy(r) || cup_u_get_renderer_material(generation,r,&unchanged) ||
        cup_u_read_material_instance(generation,r,x,&token) || unchanged!=shared || tries!=5) return 10;
    if (!cup_rt_bind_arena(other,sizeof other) || cup_u_get_renderer_material(generation,s,&unchanged) ||
        cup_u_sprite_sites_get_material(s,&unchanged) || cup_u_sprite_sites_get_component(owner,&unchanged) ||
        unchanged!=shared || probes!=4 ||
        cup_u_read_material_instance(generation,s,y,&token) ||
        cup_u_begin_renderer_materials(cup_rt_generation(),&ops,arena) ||
        !cup_u_end_renderer_materials(generation) || disposals!=3 || disposed[1]!=77 || disposed[2]!=80 ||
        !callback_ok) return 11;
    generation=cup_rt_generation();
    if (!cup_u_begin_renderer_materials(generation,&ops,arena) ||
        !cup_u_end_renderer_materials(generation)) return 12;
    return 0;
}
