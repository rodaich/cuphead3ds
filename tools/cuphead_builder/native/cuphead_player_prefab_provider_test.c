#include "cuphead_player_prefab_provider.h"
#include "cuphead_player_instantiate.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"

static _Alignas(8) unsigned char arena[2048], next[512];
static unsigned mode, calls;
static unsigned char *asset;
static CupPrefabOwnerSpec owners[] = {
    {4,UINT32_MAX,1,CUP_U_TRANSFORM_PLAIN,12,
     {{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}}}
};
static CupPrefabComponentSpec components[] = {
    {0,CUP_NATIVE_TRANSFORM,4}, {0,CUP_PLAYER_GROUND_TYPE,12}
};
static const CupPrefabReferenceSlot slots[] = {{CUP_PLAYER_GROUND_TYPE,12,4,CUP_NATIVE_TRANSFORM}};
static const CupPrefabReferenceFixup fixups[] = {{2,0,1}};
static CupPrefabScalarSlot scalar_slots[] = {
    {CUP_PLAYER_GROUND_TYPE,12,8,CUP_PREFAB_F32},
    {CUP_PLAYER_GROUND_TYPE,12,0,CUP_PREFAB_BOOL}
};
static CupPrefabScalarWrite scalar_writes[] = {{2,0,0x80000000u},{2,1,1}};
static const CupPlayerPrefabPlan plan = {owners,components,slots,fixups,1,2,1,1,1,
    scalar_slots,scalar_writes,2,2};

static int preflight(void *ctx,const unsigned char *p,uint32_t type,uint32_t gen,const CupPlayerPrefabPlan **out)
{
    if (ctx!=&mode || type!=CUP_PLAYER_GROUND_TYPE || gen!=cup_rt_generation() || p!=asset)
        return 0;
    ++calls;
    if (mode==1) return 0;
    if (mode==4) {
        (void)cup_rt_new(CUP_PLAYER_GROUND_TYPE,12); /* forbidden in preflight */
        return 0;
    }
    *out=&plan;
    return 1;
}

static uint32_t word(const unsigned char *p)
{
    return p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}

static int restore(void *ctx,const CupPlayerPrefabInstance *i)
{
    if (ctx!=&mode || i->plan!=&plan || i->generation!=cup_rt_generation() ||
        (calls&3)!=1 || word(i->components[1]+4)!=(uintptr_t)i->components[0] ||
        word(i->components[1]+8)!=0x80000000u || i->components[1][0]!=1)
        return 0;
    ++calls;
    i->components[1][0]=42;
    return 1;
}

static int admit(void *ctx,const CupPlayerPrefabInstance *i)
{
    if (ctx!=&mode || (calls&3)!=2 || i->components[1][0]!=42)
        return 0;
    ++calls;
    return mode!=2;
}

static int lifecycle(void *ctx,const CupPlayerPrefabInstance *i)
{
    unsigned char *unexpected=asset;
    if (ctx!=&mode || (calls&3)!=3 || i->components[1][0]!=42 ||
        cup_u_instantiate_player(asset,CUP_PLAYER_GROUND_TYPE,&unexpected) || unexpected!=asset)
        return 0;
    ++calls;
    i->components[1][0]=72;
    return 1;
}

int main(void)
{
    static const CupPlayerPrefabServices svc = {preflight,restore,admit,lifecycle};
    unsigned char *out=arena;
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    uint32_t gen=cup_rt_generation();
    asset=cup_rt_new(CUP_PLAYER_GROUND_TYPE,12);
    if (!asset || cup_u_bind_player_prefab_services(gen,0,&mode) ||
        !cup_u_bind_player_prefab_services(gen,&svc,&mode) ||
        !cup_u_enroll_player_prototype(gen,asset,CUP_PLAYER_GROUND_TYPE))
        return 2;
    uint32_t checkpoint=cup_rt_allocation_checkpoint();
    mode=1;
    if (cup_u_instantiate_player(asset,CUP_PLAYER_GROUND_TYPE,&out) || out!=arena ||
        cup_rt_allocation_checkpoint()!=checkpoint || calls!=1) return 3;
    mode=0; calls=0;
    components[1].owner_index=1;
    if (cup_u_instantiate_player(asset,CUP_PLAYER_GROUND_TYPE,&out) || out!=arena ||
        cup_rt_allocation_checkpoint()!=checkpoint || calls!=1) return 4;
    components[1].owner_index=0; calls=0;
    scalar_writes[1].bits=2;
    if (cup_u_instantiate_player(asset,CUP_PLAYER_GROUND_TYPE,&out) || out!=arena ||
        cup_rt_allocation_checkpoint()!=checkpoint || calls!=1) return 12;
    scalar_writes[1].bits=1;
    scalar_slots[1].offset=4; calls=0;
    if (cup_u_instantiate_player(asset,CUP_PLAYER_GROUND_TYPE,&out) || out!=arena ||
        cup_rt_allocation_checkpoint()!=checkpoint || calls!=1) return 13;
    scalar_slots[1].offset=8; calls=0;
    if (cup_u_instantiate_player(asset,CUP_PLAYER_GROUND_TYPE,&out) || out!=arena ||
        cup_rt_allocation_checkpoint()!=checkpoint || calls!=1) return 14;
    scalar_slots[1].offset=0; calls=0;
    if (!cup_u_instantiate_player(asset,CUP_PLAYER_GROUND_TYPE,&out) ||
        out==arena || out==asset || out[0]!=72 || calls!=4) return 5;
    unsigned char *first=out;
    if (!cup_u_instantiate_player(asset,CUP_PLAYER_GROUND_TYPE,&out) ||
        out==first || out[0]!=72 || calls!=8) return 6;
    mode=2;
    first=out;
    if (cup_u_instantiate_player(asset,CUP_PLAYER_GROUND_TYPE,&out) || out!=first || calls!=11)
        return 7;
    mode=0;
    if (cup_u_instantiate_player(asset,CUP_PLAYER_GROUND_TYPE,&out) || out!=first || calls!=11)
        return 8;
    if (!cup_rt_bind_arena(next,sizeof next)) return 9;
    gen=cup_rt_generation();
    asset=cup_rt_new(CUP_PLAYER_GROUND_TYPE,12);
    calls=0; mode=4;
    if (!cup_u_bind_player_prefab_services(gen,&svc,&mode) ||
        !cup_u_enroll_player_prototype(gen,asset,CUP_PLAYER_GROUND_TYPE) ||
        cup_u_instantiate_player(asset,CUP_PLAYER_GROUND_TYPE,&out) || out!=first || calls!=1)
        return 10;
    mode=0;
    if (cup_u_instantiate_player(asset,CUP_PLAYER_GROUND_TYPE,&out) || out!=first || calls!=1)
        return 11;
    return 0;
}
