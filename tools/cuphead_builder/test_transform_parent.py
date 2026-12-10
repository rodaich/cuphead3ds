"""Exact CoreModule Transform parent binding with an authoritative fixture graph."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from .cuphead_arm11_aot import Unsupported, compile_object, emit_c, unity_transform_parent
    from . import test_cuphead_fixed_time as arm
except ImportError:
    from cuphead_arm11_aot import Unsupported, compile_object, emit_c, unity_transform_parent
    import test_cuphead_fixed_time as arm

TRANSFORM = "0x01000003"
EXT = {TRANSFORM: "UnityEngine.Transform"}
PARENT = {"kind": "metadata_token", "table": "MemberRef", "scope_assembly": "UnityEngine.CoreModule",
          "scope_public_key_token": "", "symbol": "UnityEngine.Transform::get_parent", "signature_hex": "2000120d"}
ROOT = 0x06000001


def emit(enabled):
    method = {"signature_hex": "0001120d120d", "body_status": "decoded", "exception_handlers": [],
              "instructions": [{"offset": 0, "opcode": "ldarg.0"},
                               {"offset": 1, "opcode": "callvirt", "operand": PARENT},
                               {"offset": 2, "opcode": "ret"}]}
    return emit_c({ROOT: method}, [ROOT], ref_types=EXT, external_types=EXT, unity_registry=enabled)


class TransformParentTests(unittest.TestCase):
    def test_exact_scope_and_return_type(self):
        self.assertEqual(unity_transform_parent(PARENT, EXT), TRANSFORM)
        self.assertIsNone(unity_transform_parent(dict(PARENT, scope_assembly="Elsewhere"), EXT))
        self.assertIsNone(unity_transform_parent(dict(PARENT, signature_hex="20001205"), EXT))
        with self.assertRaises(Unsupported):
            emit(False)
        self.assertIn("cup_u_get_transform_parent", emit(True))

    def test_original_root_is_distinct_from_uninitialized_parent_on_arm11(self):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        native = Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            compiler = shlex.split(cc)
            compile_object(emit(True), root/"game.o", compiler)
            (root/"entry.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            (root/"main.c").write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
extern unsigned char *cup_aot_06000001(unsigned char *);
static _Alignas(8) unsigned char storage[512];
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
#define TRANSFORM 0x02fffffeu
int main(void) {
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    unsigned char *a = cup_rt_new(0x02000001u,4), *b = cup_rt_new(0x02000001u,4);
    unsigned char *ta = cup_rt_new(TRANSFORM,4), *tb = cup_rt_new(TRANSFORM,4);
    CHECK(a && b && ta && tb);
    CHECK(cup_u_register(a,a) && cup_u_register(b,b) && cup_u_register(ta,a) && cup_u_register(tb,b));
    unsigned char *out = a;
    CHECK(!cup_u_read_transform_parent(ta,TRANSFORM,&out) && out == a);
    CHECK(!cup_u_publish_transform_parent(tb,ta,TRANSFORM));
    CHECK(cup_u_publish_transform_parent(ta,0,TRANSFORM));
    CHECK(cup_aot_06000001(ta) == 0);
    CupTransformBoot tree[2] = {{ta, UINT32_MAX}, {tb, 1u}};
    CHECK(!cup_u_publish_transform_hierarchy(tree,2,TRANSFORM));
    CHECK(!cup_u_read_transform_parent(tb,TRANSFORM,&out) && out == a);
    tree[1].parent_index = 0;
    CHECK(cup_u_publish_transform_hierarchy(tree,2,TRANSFORM));
    CHECK(!cup_u_publish_transform_parent(ta,tb,TRANSFORM));
    CHECK(!cup_u_publish_transform_parent(tb,tb,TRANSFORM));
    CHECK(!cup_u_publish_transform_parent(tb,a,TRANSFORM));
    CHECK(cup_aot_06000001(tb) == ta);
    uint32_t active = 77;
    CHECK(!cup_u_read_gameobject_active_self(a,&active) && active == 77);
    CHECK(!cup_u_read_transform_owner_active_in_hierarchy(tb,TRANSFORM,&active) && active == 77);
    CHECK(!cup_u_publish_gameobject_active_self(a,2));
    CHECK(!cup_u_publish_gameobject_active_self(tb,1));
    CHECK(cup_u_publish_gameobject_active_self(b,1));
    CHECK(cup_u_read_gameobject_active_self(b,&active) && active == 1);
    CHECK(!cup_u_read_transform_owner_active_in_hierarchy(tb,TRANSFORM,&active) && active == 1);
    CupActiveChange changes[2] = {{a,77,78},{b,79,80}};
    uint32_t change_count = 55;
    CHECK(!cup_u_plan_active_self(a,TRANSFORM,0,changes,2,&change_count));
    CHECK(change_count == 55 && changes[0].was_active_in_hierarchy == 77);
    CHECK(cup_u_publish_gameobject_active_self(a,0));
    CHECK(cup_u_read_transform_owner_active_in_hierarchy(tb,TRANSFORM,&active) && active == 0);
    CHECK(cup_u_read_gameobject_active_self(b,&active) && active == 1);
    CHECK(cup_u_plan_active_self(b,TRANSFORM,0,0,0,&change_count) && change_count == 0);
    CHECK(cup_u_read_gameobject_active_self(b,&active) && active == 1);
    unsigned char *other = cup_rt_new(0x02000001u,4), *other_t = cup_rt_new(TRANSFORM,4);
    CHECK(other && other_t && cup_u_register(other,other) && cup_u_register(other_t,other));
    CHECK(cup_u_publish_gameobject_active_self(other,1));
    change_count = 55;
    CHECK(!cup_u_plan_active_self(a,TRANSFORM,1,changes,2,&change_count));
    CHECK(change_count == 55 && changes[0].was_active_in_hierarchy == 77);
    CHECK(cup_u_publish_transform_parent(other_t,0,TRANSFORM));
    CHECK(!cup_u_plan_active_self(a,TRANSFORM,1,changes,1,&change_count));
    CHECK(change_count == 55 && changes[0].was_active_in_hierarchy == 77);
    CHECK(cup_u_plan_active_self(a,TRANSFORM,1,changes,2,&change_count) && change_count == 2);
    CHECK(changes[0].owner == a && changes[0].was_active_in_hierarchy == 0 &&
          changes[0].next_active_in_hierarchy == 1);
    CHECK(changes[1].owner == b && changes[1].was_active_in_hierarchy == 0 &&
          changes[1].next_active_in_hierarchy == 1);
    CHECK(cup_u_read_gameobject_active_self(a,&active) && active == 0);
    CHECK(cup_u_read_transform_owner_active_in_hierarchy(tb,TRANSFORM,&active) && active == 0);
    CHECK(cup_u_publish_gameobject_active_self(a,1));
    CHECK(cup_u_read_transform_owner_active_in_hierarchy(tb,TRANSFORM,&active) && active == 1);
    CHECK(cup_u_plan_active_self(a,TRANSFORM,0,changes,2,&change_count) && change_count == 2);
    CHECK(changes[0].was_active_in_hierarchy == 1 && changes[0].next_active_in_hierarchy == 0);
    CHECK(changes[1].was_active_in_hierarchy == 1 && changes[1].next_active_in_hierarchy == 0);
    CHECK(cup_u_publish_gameobject_active_self(b,0));
    CHECK(cup_u_read_transform_owner_active_in_hierarchy(tb,TRANSFORM,&active) && active == 0);
    CHECK(cup_u_publish_gameobject_active_self(b,1));
    CHECK(cup_u_publish_gameobject_active_self(a,0));
    CHECK(cup_u_publish_transform_parent(tb,0,TRANSFORM));
    CHECK(cup_u_read_transform_owner_active_in_hierarchy(tb,TRANSFORM,&active) && active == 1);
    CHECK(cup_u_publish_transform_parent(tb,ta,TRANSFORM));
    CHECK(cup_u_finalize_destroy(a));
    CHECK(!cup_u_publish_gameobject_active_self(a,1));
    CHECK(!cup_u_read_transform_owner_active_in_hierarchy(tb,TRANSFORM,&active) && active == 1);
    CHECK(!cup_u_read_transform_parent(tb,TRANSFORM,&out) && out == a);
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    CHECK(cup_rt_new(0x02000001u,4) == a && cup_rt_new(0x02000001u,4) == b);
    CHECK(cup_rt_new(TRANSFORM,4) == ta && cup_rt_new(TRANSFORM,4) == tb);
    CHECK(cup_u_register(a,a) && cup_u_register(b,b) && cup_u_register(ta,a) && cup_u_register(tb,b));
    CHECK(!cup_u_read_transform_parent(tb,TRANSFORM,&out) && out == a);
    CHECK(!cup_u_read_gameobject_active_self(b,&active) && active == 1);
    return 0;
}
""")
            elf = root/"check.elf"
            subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-nostdlib", "-O2", "-Wall", "-Wextra", "-Werror",
                            f"-Wl,-e,main,-T,{root/'entry.ld'}", "-I", str(native), str(root/"game.o"),
                            str(root/"main.c"), str(native/"cuphead_object_arena.c"),
                            str(native/"cuphead_unity_objects.c"), "-o", str(elf)], check=True)
            arm.FixedTimeTests.run_elf(self, elf)
