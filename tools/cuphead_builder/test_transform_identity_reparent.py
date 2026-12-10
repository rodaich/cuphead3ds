"""Exact geometry primitive: leaf under an authoritative identity chain."""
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


class IdentityReparentTests(unittest.TestCase):
    def test_native_geometry_preserves_all_pose_words_on_arm11(self):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        native = Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            ld = path/"fixture.ld"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            (path/"fixture.c").write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
#define T CUP_NATIVE_TRANSFORM
#define CHECK(p) do { if (!(p)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[1024];
static const CupTransformPoseWords identity = {{0,0,0},{0,0,0,0x3f800000u},
                                             {0x3f800000u,0x3f800000u,0x3f800000u}};
static const CupTransformPoseWords shape = {{0x80000000u,0xc1100000u,0},
                                             {0,0,0xbf3504f3u,0x3f3504f3u},
                                             {0x40000000u,0x3f800000u,0x3f800000u}};
static unsigned char *make_transform(void) {
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4), *t=cup_rt_new(T,4);
    if (!go || !t || !cup_u_register(go,go) || !cup_u_register(t,go) ||
        !cup_u_publish_transform_kind(t,CUP_U_TRANSFORM_PLAIN) ||
        !cup_u_publish_transform_parent(t,0,T)) return 0;
    return t;
}
static int same(const CupTransformPoseWords *a,const CupTransformPoseWords *b) {
    for (unsigned n=0;n<3;++n)
        if(a->position[n]!=b->position[n] || a->scale[n]!=b->scale[n]) return 0;
    for (unsigned n=0;n<4;++n)
        if(a->rotation[n]!=b->rotation[n]) return 0;
    return 1;
}
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *root=make_transform(), *group=make_transform(), *box=make_transform();
    CupTransformPoseWords actual;
    unsigned char *p=root;
    CHECK(root && group && box);
    CHECK(cup_u_publish_complete_world_pose(group,&identity));
    CHECK(cup_u_publish_complete_world_pose(box,&shape));
    CHECK(!cup_u_reparent_leaf_into_identity(group,root));
    CHECK(cup_u_read_transform_parent(group,T,&p) && !p);
    CHECK(cup_u_publish_complete_world_pose(root,&shape));
    CHECK(!cup_u_reparent_leaf_into_identity(group,root));
    CHECK(cup_u_read_transform_parent(group,T,&p) && !p);
    CHECK(cup_u_publish_complete_world_pose(root,&identity));
    CHECK(cup_u_reparent_leaf_into_identity(group,root));
    CHECK(cup_u_read_transform_parent(group,T,&p) && p==root);
    CHECK(!cup_u_reparent_leaf_into_identity(root,group));
    CHECK(cup_u_reparent_leaf_into_identity(box,group));
    CHECK(cup_u_read_transform_parent(box,T,&p) && p==group);
    CHECK(cup_u_read_complete_world_pose(box,&actual) && same(&actual,&shape));
    CHECK(cup_u_read_verified_local_pose(box,&actual) && same(&actual,&shape));
    CHECK(cup_u_publish_transform_world_position(box,T,shape.position));
    CHECK(!cup_u_read_complete_world_pose(box,&actual));
    CHECK(!cup_u_read_verified_local_pose(box,&actual));
    CHECK(cup_u_read_complete_world_pose(group,&actual) && same(&actual,&identity));
    CHECK(cup_u_publish_transform_parent(box,0,T));
    CHECK(!cup_u_read_complete_world_pose(group,&actual));
    CHECK(!cup_u_read_verified_local_pose(group,&actual));
    return 0;
}
""")
            exe=path/"fixture.elf"
            subprocess.run([*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-nostdlib","-O2","-Wall","-Wextra","-Werror",
                            f"-Wl,-e,main,-T,{ld}","-I",str(native),str(path/"fixture.c"),
                            str(native/"cuphead_unity_objects.c"),str(native/"cuphead_object_arena.c"),
                            "-o",str(exe)],check=True)
            arm.FixedTimeTests.run_elf(self,exe)
