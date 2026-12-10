#include "cuphead_gameobject_activation.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#define CHECK(cond) do { if (!(cond)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[512];
static unsigned char *root,*child;
static unsigned prepare_calls,commit_calls,mode,expected_after,expected_count;

static int prepare(void *scope,const unsigned char *object,uint32_t old,uint32_t new_self,
                   const CupActiveChange *changes,uint32_t count)
{
    uint32_t observed;
    ++prepare_calls;
    if (scope!=arena || object!=root || new_self!=expected_after || count!=expected_count ||
        !cup_u_read_gameobject_active_self(root,&observed) || observed!=old)
        return 0;
    if (expected_count && (changes[0].owner!=root ||
        changes[0].was_active_in_hierarchy!=old || changes[0].next_active_in_hierarchy!=new_self))
        return 0;
    if (expected_count==2 && (changes[1].owner!=child ||
        changes[1].was_active_in_hierarchy!=old || changes[1].next_active_in_hierarchy!=new_self))
        return 0;
    if (mode==2)
        (void)cup_u_publish_gameobject_active_self(child,0);
    if (mode==3)
        (void)cup_u_set_gameobject_active_scoped(child,new_self);
    return mode!=1;
}

static int commit(void *scope,const unsigned char *object,uint32_t new_self,
                  const CupActiveChange *changes,uint32_t count)
{
    uint32_t observed;
    (void)changes;
    ++commit_calls;
    return scope==arena && object==root && count==expected_count && new_self==expected_after &&
        cup_u_read_gameobject_active_self(root,&observed) && observed==new_self && mode!=4;
}

static unsigned char *create_owner(unsigned char **owner)
{
    *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *t=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    return *owner && t && cup_u_register(*owner,*owner) && cup_u_register(t,*owner) ? t : 0;
}

static int create_tree(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena))
        return 0;
    unsigned char *rt=create_owner(&root),*ct=create_owner(&child);
    const CupTransformBoot rows[]={{rt,UINT32_MAX},{ct,0}};
    return rt && ct && cup_u_publish_transform_hierarchy(rows,2,CUP_NATIVE_TRANSFORM) &&
        cup_u_publish_gameobject_active_self(root,1) && cup_u_publish_gameobject_active_self(child,1);
}

int main(void)
{
    static const CupGameObjectActivationServices services={arena,prepare,commit};
    CHECK(!cup_u_bind_gameobject_activation(&services));
    CHECK(create_tree());
    CHECK(!cup_u_set_gameobject_active_scoped(root,0) && cup_u_bind_gameobject_activation(&services));
    CHECK(!cup_u_bind_gameobject_activation(&services));
    CHECK(!cup_u_set_gameobject_active_scoped(root,2));
    CHECK(cup_u_set_gameobject_active_scoped(root,1) && prepare_calls==0 && commit_calls==0);
    mode=1; expected_after=0; expected_count=2;
    CHECK(!cup_u_set_gameobject_active_scoped(root,0) && prepare_calls==1 && commit_calls==0);
    mode=0;
    CHECK(cup_u_set_gameobject_active_scoped(root,0) && prepare_calls==2 && commit_calls==1);
    expected_after=1;
    CHECK(cup_u_set_gameobject_active_scoped(root,1) && prepare_calls==3 && commit_calls==2);
    mode=2; expected_after=0;
    CHECK(!cup_u_set_gameobject_active_scoped(root,0) && prepare_calls==4 && commit_calls==2);
    CHECK(!cup_u_set_gameobject_active_scoped(root,0));
    CHECK(create_tree() && cup_u_bind_gameobject_activation(&services));
    mode=3;
    CHECK(!cup_u_set_gameobject_active_scoped(root,0) && commit_calls==2);
    CHECK(create_tree() && cup_u_bind_gameobject_activation(&services));
    mode=4;
    CHECK(!cup_u_set_gameobject_active_scoped(root,0) && commit_calls==3);
    uint32_t active=7;
    CHECK(cup_u_read_gameobject_active_self(root,&active) && active==0);
    CHECK(!cup_u_set_gameobject_active_scoped(root,1) && commit_calls==3);
    return 0;
}
