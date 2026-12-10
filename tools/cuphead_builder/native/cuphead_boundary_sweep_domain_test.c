#include "cuphead_boundary_sweep.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

static _Alignas(8) unsigned char storage[1024];
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)

int main(void)
{
    CHECK(cup_rt_bind_arena(storage,sizeof storage));
    unsigned char *owner = cup_u_create_named_gameobject(cup_rt_intern_string(0,0));
    unsigned char *transform = cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM);
    unsigned char *body = cup_u_add_rigidbody_2d(owner);
    unsigned char *box = cup_u_add_box_collider_2d(owner);
    CHECK(owner && transform && box && body);
    const CupOwnedBoundaryBox objects[] = {{box,body,transform},{box,body,transform}};
    const uint32_t mask = 1u << 20;
    const uint32_t size[] = {0x461c4000u,0x43c80000u}; /* Original observed 10000 x 400. */
    const uint32_t zero[] = {0,0};
    const CupTransformPoseWords pose = {{0,0,0}, {0,0,0,0x3f800000u},
                                                {0x3f800000u,0x3f800000u,0x3f800000u}};
    CupBoxCastQuery down = {{0,0x437a0000u,0x40000000u,0x40000000u,0,0,0xbf800000u,0x7f800000u},mask};
    CupBoundarySweepDomain result = {87,87,87,87};

    CHECK(!cup_boundary_sweep_classify_domain(&down,objects,1,mask,1,&result) && result.eligible==87);
    CHECK(cup_u_set_box_collider_size(box,size) && cup_u_set_box_collider_trigger(box,1));
    CHECK(cup_u_set_gameobject_layer(owner,20) && cup_u_publish_gameobject_active_self(owner,1));
    CHECK(cup_u_publish_box_collider_enabled(box,1) && cup_u_publish_rigidbody_simulated(body,1));
    CHECK(cup_u_publish_transform_parent(transform,0,CUP_NATIVE_TRANSFORM));
    CHECK(cup_u_publish_complete_world_pose(transform,&pose));
    CHECK(!cup_boundary_sweep_classify_domain(&down,objects,1,mask,1,&result) && result.face==87);
    CHECK(cup_boundary_sweep_classify_domain(&down,objects,1,mask,0,&result) && result.eligible==0);
    CHECK(cup_u_publish_box_collider_geometry(box,zero,0));
    CHECK(cup_boundary_sweep_classify_domain(&down,objects,1,mask,1,&result) &&
          result.eligible==1 && result.face==1 && !result.separated && !result.ambiguous);
    CHECK(!cup_boundary_sweep_classify_domain(&down,objects,2,mask,1,&result) && result.face==1);
    CHECK(!cup_boundary_sweep_classify_domain(&down,objects,1,0,1,&result) && result.face==1);
    down.words[7]=0x41200000u; /* Finite distance 10: short of this boundary's front face. */
    CHECK(cup_boundary_sweep_classify_domain(&down,objects,1,mask,1,&result) &&
          result.eligible==1 && result.separated==1 && !result.face && !result.ambiguous);
    down.words[1]=0; /* Initial overlap may have a Unity-specific convention. */
    CHECK(cup_boundary_sweep_classify_domain(&down,objects,1,mask,1,&result) &&
          result.eligible==1 && result.ambiguous==1 && !result.separated && !result.face);
    down.words[4]=0x3f800000u;
    CHECK(!cup_boundary_sweep_classify_domain(&down,0,0,mask,1,&result) && result.ambiguous==1);
    down.words[4]=0;
    CHECK(cup_u_finalize_destroy(owner));
    CHECK(!cup_boundary_sweep_classify_domain(&down,objects,1,mask,1,&result) && result.ambiguous==1);
    return 0;
}
