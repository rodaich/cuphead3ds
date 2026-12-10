"""Native prefab structure publication oracle for preallocated exact wrappers."""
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


class NativePrefabStructureTests(unittest.TestCase):
    def test_ordered_two_instance_publication_and_rejection_arm11(self):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        native = Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            script = path/"fixture.ld"
            script.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            (path/"fixture.c").write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
#define CHECK(p) do { if (!(p)) return __LINE__; } while (0)
#define T CUP_NATIVE_TRANSFORM
#define G CUP_NATIVE_GAMEOBJECT
#define ROLE 0x02000666u
static _Alignas(8) unsigned char arena[2048];
static const CupTransformPoseWords pose={
    {0x80000000u,0x3f800000u,0},{0,0,0,0x3f800000u},
    {0x3f800000u,0x3f800000u,0x3f800000u}
};
static int role(uint32_t type) { return type==ROLE; }
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *a=cup_rt_new(G,4), *b=cup_rt_new(G,4);
    unsigned char *ta=cup_rt_new(T,4), *tb=cup_rt_new(T,4), *ta_extra=cup_rt_new(T,4);
    unsigned char *first=cup_rt_new(ROLE,4), *second=cup_rt_new(ROLE,4);
    CHECK(a && b && ta && tb && ta_extra && first && second);
    CupPrefabOwnerBoot owners[]={
        {a,ta,UINT32_MAX,1,CUP_U_TRANSFORM_PLAIN,7,&pose},
        {b,tb,0,0,CUP_U_TRANSFORM_RECT,31,&pose}
    };
    CupPrefabComponentBoot group[]={{ta,0},{first,0},{second,0},{tb,1}};
    owners[1].parent_owner_index=1;
    CHECK(!cup_u_register_prefab_structure(owners,2,group,4));
    CHECK(!cup_u_is_registered_gameobject(a,G));
    owners[1].parent_owner_index=0;
    owners[0].layer=32;
    CHECK(!cup_u_register_prefab_structure(owners,2,group,4));
    CHECK(!cup_u_is_registered_gameobject(a,G));
    owners[0].layer=7;
    group[2].component=first;
    CHECK(!cup_u_register_prefab_structure(owners,2,group,4));
    CHECK(!cup_u_is_registered_gameobject(a,G) && !cup_u_is_registered_component(ta,T));
    group[2].component=ta_extra;
    CHECK(!cup_u_register_prefab_structure(owners,2,group,4));
    group[2].component=second;
    group[2].owner_index=1;
    group[3].owner_index=0;
    CHECK(!cup_u_register_prefab_structure(owners,2,group,4));
    group[2].owner_index=0;
    group[3].owner_index=1;
    CHECK(cup_u_register_prefab_structure(owners,2,group,4));
    CHECK(cup_u_get_component(a,role)==first && cup_u_get_transform(a,T)==ta);
    CHECK(cup_u_get_transform(b,T)==tb && !cup_u_get_component(b,role));
    CHECK(cup_u_transform_is_plain(ta) && !cup_u_transform_is_plain(tb));
    unsigned char *parent=0, *owner=0;
    uint32_t active=7,layer=77;
    CHECK(cup_u_read_transform_parent(tb,T,&parent) && parent==ta);
    CHECK(cup_u_read_component_gameobject(second,&owner) && owner==a);
    CHECK(cup_u_read_transform_owner_active_in_hierarchy(tb,T,&active) && !active);
    CHECK(cup_u_read_gameobject_layer(a,&layer) && layer==7);
    CHECK(cup_u_read_gameobject_layer(b,&layer) && layer==31);
    CupTransformPoseWords local;
    CHECK(cup_u_read_verified_local_pose(tb,&local) && local.position[0]==0x80000000u);
    CHECK(!cup_u_read_complete_world_pose(tb,&local));
    CHECK(!cup_u_register_prefab_structure(owners,2,group,4));
    unsigned char *a2=cup_rt_new(G,4), *b2=cup_rt_new(G,4);
    unsigned char *ta2=cup_rt_new(T,4), *tb2=cup_rt_new(T,4), *role2=cup_rt_new(ROLE,4);
    CHECK(a2 && b2 && ta2 && tb2 && role2);
    CupPrefabOwnerBoot other[]={
        {a2,ta2,UINT32_MAX,1,CUP_U_TRANSFORM_PLAIN,7,&pose},
        {b2,tb2,0,0,CUP_U_TRANSFORM_RECT,31,&pose}
    };
    CupPrefabComponentBoot other_group[]={{ta2,0},{role2,0},{tb2,1}};
    CHECK(cup_u_register_prefab_structure(other,2,other_group,3));
    CHECK(cup_u_get_component(a2,role)==role2 && cup_u_get_component(a,role)==first);
    CHECK(cup_u_read_transform_parent(tb2,T,&parent) && parent==ta2);
    CHECK(cup_u_read_component_gameobject(role2,&owner) && owner==a2);
    uint32_t xyz[3]={77,77,77};
    const uint32_t flip_y[]={0x3f800000u,0xbf800000u,0x3f800000u};
    const uint32_t bad[]={0x3f800000u,0x7fc12345u,0x3f800000u};
    CHECK(!cup_u_read_transform_local_scale(tb,xyz) && xyz[0]==77);
    CHECK(!cup_u_apply_known_transform_local_scale(tb,flip_y));
    CHECK(cup_u_publish_complete_world_pose(ta,&pose));
    CHECK(cup_u_publish_complete_world_pose(tb,&pose) && cup_u_publish_complete_world_pose(ta2,&pose));
    CHECK(cup_u_read_transform_local_scale(ta,xyz) && xyz[1]==0x3f800000u);
    CHECK(!cup_u_apply_known_transform_local_scale(ta,bad));
    CHECK(cup_u_apply_known_transform_local_scale(ta,xyz)); /* unchanged, preserves world proof */
    CHECK(cup_u_read_complete_world_pose(ta,&local) && cup_u_read_complete_world_pose(tb,&local));
    CHECK(cup_u_apply_known_transform_local_scale(ta,flip_y));
    CHECK(cup_u_read_verified_local_pose(ta,&local) && local.scale[1]==0xbf800000u
        && local.position[0]==0x80000000u && local.rotation[3]==0x3f800000u);
    CHECK(!cup_u_read_complete_world_pose(ta,&local) && !cup_u_read_complete_world_pose(tb,&local));
    CHECK(cup_u_read_complete_world_pose(ta2,&local));
    CHECK(cup_u_read_transform_world_position(ta,T,xyz) && xyz[0]==0x80000000u);
    return 0;
}
""")
            image = path/"prefab.elf"
            subprocess.run([*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-nostdlib","-O2","-Wall","-Wextra","-Werror",
                            f"-Wl,-e,main,-T,{script}","-I",str(native),str(path/"fixture.c"),
                            str(native/"cuphead_unity_objects.c"),str(native/"cuphead_object_arena.c"),
                            "-o",str(image)],check=True)
            arm.FixedTimeTests.run_elf(self,image)
