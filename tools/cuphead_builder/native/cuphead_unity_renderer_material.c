#include "cuphead_unity_renderer_material.h"
#include "cuphead_object_arena.h"

enum { LIMIT = 256, PAYLOAD = 4 };
typedef struct {
    const unsigned char *renderer, *shared;
    const CupBoundSpriteLinks *links;
    unsigned char *material;
    uint32_t token;
} Entry;

static Entry entries[LIMIT];
static CupRendererMaterialBackend backend;
static void *context;
static uint32_t active, newest, used;
static int busy;

static int current(uint32_t generation)
{
    return !busy && generation && generation == active && generation == cup_rt_generation();
}

static Entry *find(const unsigned char *renderer)
{
    for (uint32_t i=0;i<used;++i)
        if (entries[i].renderer==renderer)
            return &entries[i];
    return 0;
}

static int live(const Entry *e)
{
    const unsigned char *shared=0;
    return e && cup_u_read_material_link(e->links,e->renderer,0,&shared) && shared==e->shared;
}

static int valid_instance(const Entry *e)
{
    return e->token && cup_rt_matches_payload(e->material,CUP_U_MATERIAL_INSTANCE,PAYLOAD);
}

int cup_u_begin_renderer_materials(uint32_t generation,const CupRendererMaterialBackend *ops,void *ctx)
{
    if (busy || active || !generation || generation<=newest || generation!=cup_rt_generation()
        || !ops || !ops->clone || !ops->dispose)
        return 0;
    backend=*ops;
    context=ctx;
    active=newest=generation;
    return 1;
}

int cup_u_enroll_renderer_material(uint32_t generation,const unsigned char *renderer,
                                   const CupBoundSpriteLinks *links)
{
    const unsigned char *shared=0;
    if (!current(generation) || used>=LIMIT || find(renderer)
        || !cup_u_read_material_link(links,renderer,0,&shared) || !shared)
        return 0;
    entries[used++]=(Entry){renderer,shared,links,0,0};
    return 1;
}

int cup_u_get_renderer_material(uint32_t generation,const unsigned char *renderer,unsigned char **out)
{
    if (!out || !current(generation))
        return 0;
    Entry *e=find(renderer);
    if (!live(e))
        return 0;
    if (e->material) {
        if (!valid_instance(e))
            return 0;
        *out=e->material;
        return 1;
    }
    uint32_t token=0;
    busy=1;
    const int ok=backend.clone(context,generation,renderer,e->shared,&token);
    if (ok!=1 || !token) {
        busy=0;
        return 0;
    }
    for (uint32_t i=0;i<used;++i)
        if (entries[i].token==token) {
            /* A contract-violating backend returned an already owned token.
             * Never dispose it through this failed acquisition. */
            busy=0;
            return 0;
        }
    if (generation!=cup_rt_generation() || !live(e)) {
        backend.dispose(context,generation,token);
        busy=0;
        return 0;
    }
    unsigned char *material=cup_rt_new(CUP_U_MATERIAL_INSTANCE,PAYLOAD);
    if (!material) {
        backend.dispose(context,generation,token);
        busy=0;
        return 0;
    }
    e->material=material;
    e->token=token;
    busy=0;
    *out=material;
    return 1;
}

int cup_u_read_material_instance(uint32_t generation,const unsigned char *renderer,
                                  const unsigned char *material,uint32_t *out)
{
    if (!out || !current(generation))
        return 0;
    const Entry *e=find(renderer);
    if (!live(e) || e->material!=material || !valid_instance(e))
        return 0;
    *out=e->token;
    return 1;
}

int cup_u_end_renderer_materials(uint32_t generation)
{
    if (busy || !generation || generation!=active)
        return 0;
    busy=1;
    for (uint32_t i=0;i<used;++i) {
        if (entries[i].token)
            backend.dispose(context,generation,entries[i].token);
        entries[i]=(Entry){0};
    }
    used=active=0;
    context=0;
    backend=(CupRendererMaterialBackend){0};
    busy=0;
    return 1;
}
