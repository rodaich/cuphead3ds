"""Checked collider registration and exact original-ground properties on ARM11."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import test_cuphead_fixed_time as arm


class ColliderPropertyTests(unittest.TestCase):
    def test_exact_ground_component_state_on_arm11(self):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        native = Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            compiler = shlex.split(cc)
            (root/"entry.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            (root/"main.c").write_text("""
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
#include "cuphead_unity_physics_state.h"
static _Alignas(8) unsigned char storage[1024];
#define CHECK(p) do {if(!(p)) return __LINE__;} while(0)
int main(void) {
    CHECK(cup_rt_bind_arena(storage,sizeof storage));
    unsigned char *owner=cup_u_create_named_gameobject(cup_rt_intern_string(0,0));
    CHECK(owner && cup_u_is_registered_gameobject(owner,CUP_NATIVE_GAMEOBJECT));
    unsigned char *box=cup_u_add_box_collider_2d(owner);
    unsigned char *body=cup_u_add_rigidbody_2d(owner);
    CHECK(box && body && !cup_u_add_rigidbody_2d(owner));
    CHECK(!cup_u_add_box_collider_2d(box));
    const uint32_t size[2]={0x461c4000u,0x43c80000u}; /* original 10000, 400 */
    const uint32_t invalid[2]={0x7fc00000u,0};
    CupBoxCollider2DState collider;
    CupRigidbody2DState rigidbody;
    CHECK(!cup_u_read_box_collider_state(box,&collider));
    CHECK(cup_u_set_box_collider_size(box,size) && !cup_u_read_box_collider_state(box,&collider));
    CHECK(cup_u_set_box_collider_trigger(box,1) && !cup_u_set_box_collider_size(box,invalid));
    CHECK(cup_u_read_box_collider_state(box,&collider));
    CHECK(collider.size_xy[0]==size[0] && collider.size_xy[1]==size[1] && collider.is_trigger==1);
    CHECK(!cup_u_read_rigidbody_state(body,&rigidbody));
    CHECK(cup_u_set_rigidbody_gravity_scale(body,0) && cup_u_set_rigidbody_drag(body,0));
    CHECK(cup_u_set_rigidbody_angular_drag(body,0) && cup_u_set_rigidbody_kinematic(body,1));
    CHECK(!cup_u_set_rigidbody_kinematic(body,2) && cup_u_read_rigidbody_state(body,&rigidbody));
    CHECK(rigidbody.gravity_scale==0 && rigidbody.drag==0 && rigidbody.angular_drag==0 && rigidbody.is_kinematic==1);
    unsigned char *tr=cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM);
    unsigned char *other=cup_u_create_named_gameobject(cup_rt_intern_string(0,0));
    CHECK(other && tr);
    unsigned char *other_t=cup_u_get_transform(other,CUP_NATIVE_TRANSFORM);
    unsigned char *script=cup_rt_new(0x02001234u,4);
    unsigned char *unproven=cup_rt_new(0x02004321u,4);
    uint32_t layout=77u;
    CHECK(script && unproven && cup_u_register(script,owner) && cup_u_register(unproven,other));
    CHECK(!cup_u_publish_monobehaviour_provenance(owner));
    CHECK(!cup_u_publish_monobehaviour_provenance(tr) && !cup_u_publish_monobehaviour_provenance(box));
    CHECK(!cup_u_set_monobehaviour_use_gui_layout(script,0));
    CHECK(cup_u_publish_monobehaviour_provenance(script));
    CHECK(!cup_u_read_monobehaviour_use_gui_layout(script,&layout) && layout==77);
    CHECK(cup_u_set_monobehaviour_use_gui_layout(script,1) && !cup_u_set_monobehaviour_use_gui_layout(script,2));
    CHECK(cup_u_read_monobehaviour_use_gui_layout(script,&layout) && layout==1);
    CHECK(cup_u_set_monobehaviour_use_gui_layout(script,0));
    CHECK(!cup_u_read_monobehaviour_use_gui_layout(unproven,&layout) && layout==1);
    CHECK(cup_u_read_monobehaviour_use_gui_layout(script,&layout) && layout==0);
    uint32_t passes=77u;
    CHECK(!cup_u_filter_owned_boundary_box(box,body,tr,0x00100000u,1,&passes) && passes==77u);
    CHECK(cup_u_set_gameobject_layer(owner,20) && cup_u_publish_gameobject_active_self(owner,1));
    CHECK(cup_u_publish_box_collider_enabled(box,1) && cup_u_read_box_collider_state(box,&collider));
    CHECK(!cup_u_filter_owned_boundary_box(box,body,tr,0x00100000u,1,&passes) && passes==77u);
    CHECK(cup_u_publish_rigidbody_simulated(body,1) && cup_u_read_rigidbody_state(body,&rigidbody));
    CHECK(!cup_u_filter_owned_boundary_box(box,body,other_t,0x00100000u,1,&passes) && passes==77u);
    CHECK(!cup_u_filter_owned_boundary_box(box,body,tr,0x00100000u,2,&passes) && passes==77u);
    CHECK(cup_u_filter_owned_boundary_box(box,body,tr,0x00100000u,0,&passes) && passes==0u);
    CHECK(cup_u_filter_owned_boundary_box(box,body,tr,0x00100000u,1,&passes) && passes==1u);
    CHECK(cup_u_filter_owned_boundary_box(box,body,tr,0x00200000u,1,&passes) && passes==0u);
    CHECK(cup_u_publish_box_collider_enabled(box,0));
    CHECK(cup_u_filter_owned_boundary_box(box,body,tr,0x00100000u,1,&passes) && passes==0u);
    CHECK(cup_u_publish_box_collider_enabled(box,1) && cup_u_publish_rigidbody_simulated(body,0));
    CHECK(cup_u_filter_owned_boundary_box(box,body,tr,0x00100000u,1,&passes) && passes==0u);
    CHECK(cup_u_publish_rigidbody_simulated(body,1));
    CHECK(cup_u_publish_gameobject_active_self(other,0));
    CHECK(cup_u_publish_transform_parent(tr,other_t,CUP_NATIVE_TRANSFORM));
    CHECK(cup_u_filter_owned_boundary_box(box,body,tr,0x00100000u,1,&passes) && passes==0u);
    CHECK(cup_u_publish_gameobject_active_self(other,1) && cup_u_set_gameobject_layer(owner,31));
    CHECK(cup_u_filter_owned_boundary_box(box,body,tr,0x80000000u,1,&passes) && passes==1u);
    CupTransformPoseWords world={{0x41a00000u,0xc3520000u,0u},
                                {0u,0x80000000u,0u,0xbf800000u},
                                {0x3f800000u,0x3f800000u,0x3f800000u}};
    CupTransformPoseWords basis={{0u,0u,0u},{0u,0u,0u,0x3f800000u},
                                {0x3f800000u,0x3f800000u,0x3f800000u}};
    CupBoundaryInterval2D interval={{987,987},{987,987}};
    const uint32_t offset[]={0xc0a00000u,0x3f800000u};
    CHECK(cup_u_publish_complete_world_pose(tr,&world));
    CHECK(!cup_u_read_aligned_boundary_interval(box,tr,&interval) && interval.min_xy[0]==987);
    uint32_t measured[]={0x11111111u,0x22222222u};
    CHECK(!cup_u_read_verified_box_collider_offset(box,measured) && measured[0]==0x11111111u && measured[1]==0x22222222u);
    CHECK(!cup_u_read_verified_box_collider_offset(body,measured) && measured[0]==0x11111111u);
    unsigned char *detached=cup_rt_new(CUP_NATIVE_BOX_COLLIDER_2D,28);
    CHECK(detached && !cup_u_read_verified_box_collider_offset(detached,measured));
    const uint32_t signed_zero[]={0x80000000u,0x00800001u};
    CHECK(cup_u_publish_box_collider_geometry(box,signed_zero,0x3e800000u));
    CHECK(cup_u_read_verified_box_collider_offset(box,measured) &&
          measured[0]==0x80000000u && measured[1]==0x00800001u);
    CHECK(cup_u_publish_box_collider_geometry(box,offset,0x3e800000u));
    CHECK(cup_u_read_verified_box_collider_offset(box,measured) &&
          measured[0]==offset[0] && measured[1]==offset[1]);
    CHECK(!cup_u_read_aligned_boundary_interval(box,tr,&interval) && interval.max_xy[1]==987);
    CHECK(cup_u_publish_box_collider_geometry(box,offset,0x80000000u));
    CHECK(!cup_u_publish_box_collider_geometry(box,invalid,0));
    CHECK(!cup_u_read_aligned_boundary_interval(box,other_t,&interval));
    CHECK(!cup_u_read_aligned_boundary_interval(box,tr,&interval)); /* parent basis unknown */
    CHECK(cup_u_publish_complete_world_pose(other_t,&basis));
    CHECK(!cup_u_read_complete_world_pose(tr,&world)); /* old child snapshot expired */
    CHECK(cup_u_publish_complete_world_pose(tr,&world));
    CHECK(cup_u_publish_complete_world_pose(other_t,&basis)); /* equal words preserve snapshot */
    CHECK(cup_u_read_aligned_boundary_interval(box,tr,&interval));
    CHECK(interval.min_xy[0]==-4985 && interval.max_xy[0]==5015);
    CHECK(interval.min_xy[1]==-409 && interval.max_xy[1]==-9);
    world.scale[0]=0x40000000u;
    CHECK(cup_u_publish_complete_world_pose(tr,&world));
    CHECK(!cup_u_read_aligned_boundary_interval(box,tr,&interval) && interval.max_xy[1]==-9);
    world.scale[0]=0x3f800000u;
    world.rotation[2]=0x3f3504f3u;
    world.rotation[3]=0x3f3504f3u;
    CHECK(cup_u_publish_complete_world_pose(tr,&world));
    CHECK(!cup_u_read_aligned_boundary_interval(box,tr,&interval));
    world.rotation[2]=0;
    world.rotation[3]=0x3f800000u;
    CHECK(cup_u_publish_complete_world_pose(tr,&world));
    CHECK(cup_u_publish_transform_world_position(tr,CUP_NATIVE_TRANSFORM,world.position));
    CHECK(!cup_u_read_aligned_boundary_interval(box,tr,&interval));
    CHECK(cup_u_publish_complete_world_pose(tr,&world));
    basis.position[0]=0x3f800000u;
    CHECK(cup_u_publish_transform_world_position(other_t,CUP_NATIVE_TRANSFORM,basis.position));
    CHECK(!cup_u_read_complete_world_pose(tr,&world));
    CHECK(!cup_u_read_aligned_boundary_interval(box,tr,&interval));
    CHECK(cup_u_publish_complete_world_pose(other_t,&basis));
    CHECK(cup_u_publish_complete_world_pose(tr,&world));
    CHECK(cup_u_read_aligned_boundary_interval(box,tr,&interval));
    const CupOwnedBoundaryBox listed[]={{box,body,tr}};
    const CupOwnedBoundaryBox duplicate[]={{box,body,tr},{box,body,tr}};
    const uint32_t covered=0x80100000u;
    uint32_t empty=77u;
    CHECK(!cup_u_confirm_empty_boundary_cast(listed,1,covered,0x40000000u,1,&empty) && empty==77u);
    CHECK(!cup_u_confirm_empty_boundary_cast(duplicate,2,covered,0x00100000u,1,&empty) && empty==77u);
    CHECK(cup_u_confirm_empty_boundary_cast(listed,1,covered,0x00100000u,1,&empty) && empty==1u);
    CHECK(cup_u_confirm_empty_boundary_cast(listed,1,covered,0x80000000u,0,&empty) && empty==1u);
    CHECK(cup_u_confirm_empty_boundary_cast(listed,1,covered,0x80000000u,1,&empty) && empty==0u);
    CHECK(cup_u_finalize_destroy(owner));
    CHECK(!cup_u_read_verified_box_collider_offset(box,measured) &&
          measured[0]==offset[0] && measured[1]==offset[1]);
    CHECK(!cup_u_set_monobehaviour_use_gui_layout(script,1));
    CHECK(!cup_u_read_monobehaviour_use_gui_layout(script,&layout) && layout==0);
    CHECK(!cup_u_read_aligned_boundary_interval(box,tr,&interval) && interval.max_xy[1]==-9);
    CHECK(!cup_u_confirm_empty_boundary_cast(listed,1,covered,0x80000000u,1,&empty) && empty==0u);
    CHECK(!cup_u_filter_owned_boundary_box(box,body,tr,0x80000000u,1,&passes) && passes==1u);
    CHECK(!cup_u_read_box_collider_state(box,&collider) && !cup_u_read_rigidbody_state(body,&rigidbody));
    return 0;
}
""")
            elf = root/"fixture.elf"
            names = ("cuphead_object_arena.c", "cuphead_unity_objects.c",
                     "cuphead_unity_create.c", "cuphead_managed_string.c", "cuphead_unity_physics_state.c")
            subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-nostdlib", "-O2", "-Wall", "-Wextra", "-Werror",
                            f"-Wl,-e,main,-T,{root/'entry.ld'}", "-I", str(native), str(root/"main.c"),
                            *(str(native/n) for n in names), "-o", str(elf)], check=True)
            arm.FixedTimeTests.run_elf(self,elf)
