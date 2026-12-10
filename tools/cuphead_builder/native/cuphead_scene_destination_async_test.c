#include "cuphead_scene_destination_async.h"
#include "cuphead_scene_destination_world.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"

static _Alignas(8) unsigned char arena[1024], next_arena[1024];
typedef struct { uint32_t events, done, fail, progress; int32_t pending; } Fixture;
static int event(Fixture *f,uint32_t code) { f->events=f->events*16+code; return 1; }
static int load(void *v,uint32_t index,uint32_t *h) {
    *h=81; return index==37 && event(v,1);
}
static int done(void *v,uint32_t h,uint32_t *value) {
    Fixture *f=v; *value=f->done; return h==81 && event(f,2);
}
static int counter(void *v,int32_t *value) {
    Fixture *f=v; *value=f->pending; return event(f,3);
}
static int progress(void *v,uint32_t h,uint32_t *bits) {
    Fixture *f=v; *bits=f->progress; return h==81 && event(f,4);
}
static int update(void *v,uint32_t value) {
    Fixture *f=v; return value==f->progress && event(f,5) && !f->fail;
}
static int publish(void *v) { return event(v,6); }
static int solo_order(const CupSceneComponentRow *rows,uint32_t n,uint32_t *order,void *ctx) {
    if (ctx || !rows || !order || n!=1) return 0;
    order[0]=0;
    return 1;
}
static int exact_world(CupSceneDestinationAsync *op) {
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *root=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    if (!cup_u_register(owner,owner) || !cup_u_register(root,owner) ||
        !cup_u_publish_transform_parent(root,0,CUP_NATIVE_TRANSFORM) ||
        !cup_u_publish_gameobject_active_self(owner,1))
        return 0;
    const CupSceneMembershipComponent row={root,root,0};
    const CupSceneWorldRoot world_root={root,&row,1};
    const CupMaterializedSceneWorld world={cup_rt_generation(),37,81,&world_root,1,solo_order,0};
    return cup_scene_destination_publish_world(op,&world) && !cup_scene_destination_publish_world(op,&world);
}

int main(void) {
    static const uint16_t expected[]={115, 99};
    CupVerifiedSceneHandoff receipt={4,9,37,expected,2};
    Fixture f={.progress=UINT32_C(0x3f800000),.pending=1};
    const CupSceneDestinationBackend b={&f,load,done,counter,progress,update,publish};
    static CupSceneDestinationAsync op, fail, invalid, premature;
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *name=cup_rt_intern_string(expected,2);
    if (!name || cup_scene_destination_start(&op,&b,&receipt,0x240094,4,9,name) || f.events ||
        !cup_scene_destination_start(&op,&b,&receipt,0x240222,4,9,name) || f.events!=1) return 2;
    if (cup_scene_destination_step(&op,7)!=CUP_SCENE_ASYNC_WAIT || f.events!=0x1245 ||
        cup_scene_destination_step(&op,7)!=CUP_SCENE_ASYNC_WAIT ||
        cup_scene_destination_step(&op,6)!=CUP_SCENE_ASYNC_REJECT || f.events!=0x1245) return 3;
    if (!exact_world(&op))
        return 9;
    f.done=1;
    if (cup_scene_destination_step(&op,8)!=CUP_SCENE_ASYNC_WAIT || f.events!=0x12452345) return 4;
    f.events=0; f.pending=-1;
    if (cup_scene_destination_step(&op,9)!=CUP_SCENE_ASYNC_DONE || f.events!=0x236 ||
        cup_scene_destination_step(&op,10)!=CUP_SCENE_ASYNC_DONE || f.events!=0x236) return 5;
    f.events=0; f.fail=1; f.done=0;
    if (!cup_scene_destination_start(&fail,&b,&receipt,0x240222,4,9,name) ||
        cup_scene_destination_step(&fail,1)!=CUP_SCENE_ASYNC_FAIL ||
        cup_scene_destination_step(&fail,2)!=CUP_SCENE_ASYNC_FAIL || f.events!=0x1245) return 6;
    f.events=0; f.progress=UINT32_C(0x7fc00000);
    if (!cup_scene_destination_start(&invalid,&b,&receipt,0x240222,4,9,name) ||
        cup_scene_destination_step(&invalid,1)!=CUP_SCENE_ASYNC_FAIL || f.events!=0x124) return 7;
    f.events=0; f.done=1;
    if (!cup_scene_destination_start(&premature,&b,&receipt,0x240222,4,9,name) ||
        cup_scene_destination_step(&premature,1)!=CUP_SCENE_ASYNC_FAIL ||
        cup_scene_destination_step(&premature,2)!=CUP_SCENE_ASYNC_FAIL || f.events!=0x12)
        return 10;
    if (!cup_rt_bind_arena(next_arena,sizeof next_arena) ||
        cup_scene_destination_step(&op,11)!=CUP_SCENE_ASYNC_FAIL || f.events!=0x12) return 8;
    return 0;
}
