/* Synthetic provider fixture only: no original prefab or Unity callbacks. */
#include "cuphead_player_instantiate.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

static _Alignas(8) unsigned char first[1024], second[1024];
static unsigned char *source, *answer;
static unsigned calls, mode;

static int fake_clone(void *context, unsigned char *prototype, uint32_t type,
                      uint32_t generation, CupPlayerCloneResult *result)
{
    unsigned char *untouched=answer;
    if (context!=&calls || prototype!=source || type!=CUP_PLAYER_GROUND_TYPE
        || generation!=cup_rt_generation()
        || cup_u_instantiate_player(source,type,&untouched) || untouched!=answer
        || cup_u_bind_player_instantiate(generation,fake_clone,context))
        return 0;
    ++calls;
    result->generation=generation;
    result->completed=CUP_PLAYER_CLONE_COMPLETE;
    if (mode==1) {
        result->object=prototype;
        return 1;
    }
    if (mode==2) {
        result->object=answer;
        result->completed &= ~CUP_PLAYER_CLONE_LIFECYCLE;
        return 1;
    }
    if (mode==3) {
        result->object=answer;
        return cup_rt_bind_arena(second,sizeof second);
    }
    if (mode==5) {
        result->object=answer; /* No new object for this invocation. */
        return 1;
    }
    if (mode==4) {
        result->object=cup_rt_new(type,4);
        return 1;
    }
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *created=cup_rt_new(type,4);
    if (!owner || !created || !cup_u_register(owner,owner) || !cup_u_register(created,owner))
        return 0;
    result->object=created;
    return 1;
}

int main(void)
{
    const uint32_t type=CUP_PLAYER_GROUND_TYPE;
    if (!cup_rt_bind_arena(first,sizeof first))
        return 1;
    const uint32_t generation=cup_rt_generation();
    source=cup_rt_new(type,4);
    unsigned char *other=cup_rt_new(type,4), *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *scene=cup_rt_new(type,4), *out=other;
    if (!source || !other || !owner || !scene || !cup_u_register(owner,owner)
        || !cup_u_register(scene,owner))
        return 2;
    if (cup_u_instantiate_player(source,type,&out) || out!=other
        || cup_u_enroll_player_prototype(generation,source,type)
        || !cup_u_bind_player_instantiate(generation,fake_clone,&calls)
        || cup_u_enroll_player_prototype(generation,scene,type)
        || !cup_u_finalize_destroy(scene)
        || cup_u_enroll_player_prototype(generation,scene,type)
        || !cup_u_enroll_player_prototype(generation,source,type)
        || cup_u_enroll_player_prototype(generation,other,type))
        return 3;
    if (cup_u_instantiate_player(other,type,&out)
        || cup_u_instantiate_player(source,CUP_PLAYER_PLANE_TYPE,&out)
        || cup_u_instantiate_player(0,type,&out) || calls || out!=other)
        return 4;
    if (!cup_u_instantiate_player(source,type,&out) || out==source
        || out==other || calls!=1 || !cup_u_is_registered_component(out,type))
        return 5;
    answer=out;
    for (mode=1; mode<=5; ++mode) {
        if (mode==3)
            continue;
        if (cup_u_instantiate_player(source,type,&out) || out!=answer)
            return 6;
    }
    if (calls!=5)
        return 7;
    mode=3;
    if (cup_u_instantiate_player(source,type,&out) || out!=answer || calls!=6
        || cup_u_instantiate_player(source,type,&out) || calls!=6)
        return 8;
    if (cup_u_enroll_player_prototype(generation,source,type)
        || !cup_u_bind_player_instantiate(cup_rt_generation(),fake_clone,&calls)
        || cup_u_instantiate_player(source,type,&out) || calls!=6)
        return 9;
    return 0;
}
