"""A scoped GameObject(string) fixture with its exact registered Transform."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from .cuphead_arm11_aot import Unsupported, compile_object, emit_c
    from .test_level_layer_calls import record, LOOKUP
    from . import test_cuphead_fixed_time as arm
except ImportError:
    from cuphead_arm11_aot import Unsupported, compile_object, emit_c
    from test_level_layer_calls import record, LOOKUP
    import test_cuphead_fixed_time as arm

OBJECT_TYPES = {"0x01000001": "UnityEngine.GameObject", "0x01000002": "UnityEngine.Transform"}
CTOR = dict(LOOKUP, symbol="UnityEngine.GameObject::.ctor", signature_hex="2001010e")
TRANSFORM = dict(LOOKUP, symbol="UnityEngine.GameObject::get_transform", signature_hex="20001209")


def prog(ctor=CTOR, transform=TRANSFORM):
    roots = {0x06000001: record("000112050e", [("ldarg.0", None), ("newobj", ctor), ("ret", None)]),
             0x06000002: record("000112091205", [("ldarg.0", None), ("call", transform), ("ret", None)])}
    return emit_c(roots, list(roots), external_types=OBJECT_TYPES, ref_types=OBJECT_TYPES,
                  unity_registry=True, managed_strings=True)


class NamedGameObjectTests(unittest.TestCase):
    def test_exact_declaring_scope_and_transform_return(self):
        self.assertIn("cup_u_create_named_gameobject", prog())
        with self.assertRaises(Unsupported):
            prog(ctor=dict(CTOR, scope_assembly="NotTheOriginalEngine"))
        with self.assertRaises(Unsupported):
            prog(transform=dict(TRANSFORM, signature_hex="20001205"))

    def test_owner_wrappers_and_root_on_arm11(self):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        native = Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            compiler = shlex.split(cc)
            compile_object(prog(), root/"game.o", compiler)
            (root/"entry.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            (root/"main.c").write_text("""
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
extern unsigned char *cup_aot_06000001(unsigned char *);
extern unsigned char *cup_aot_06000002(unsigned char *);
static _Alignas(8) unsigned char storage[1024];
#define CHECK(p) do {if(!(p)) return __LINE__;} while(0)
int main(void) {
    CHECK(cup_rt_bind_arena(storage,sizeof storage));
    CHECK(!cup_u_create_named_gameobject(0));
    static const uint16_t literal[]={81,0,66};
    unsigned char *name=cup_rt_intern_string(literal,3);
    unsigned char *first=cup_aot_06000001(name),*other=cup_aot_06000001(name);
    CHECK(first && other && first!=other && cup_rt_typeof(first)==CUP_NATIVE_GAMEOBJECT);
    unsigned char *a=cup_aot_06000002(first),*b=cup_aot_06000002(other);
    CHECK(a!=b && cup_rt_typeof(a)==CUP_NATIVE_TRANSFORM && cup_rt_typeof(b)==CUP_NATIVE_TRANSFORM);
    CHECK(cup_u_get_transform_parent(a,CUP_NATIVE_TRANSFORM)==0);
    CHECK(cup_u_transform_is_plain(a) && cup_u_transform_is_plain(b));
    unsigned char *actual_owner=0;
    CHECK(cup_u_read_component_gameobject(a,&actual_owner) && actual_owner==first);
    CHECK(cup_u_read_component_gameobject(b,&actual_owner) && actual_owner==other);
    CHECK(!cup_u_read_component_gameobject(first,&actual_owner) && actual_owner==other);
    CHECK(!cup_u_register_named_gameobject(first,b,name));
    const unsigned char *actual=0;
    CHECK(cup_u_read_named_gameobject(first,&actual) && actual==name);
    CHECK(cup_u_finalize_destroy(first) && cup_u_equal(a,0) && !cup_u_equal(b,0));
    CHECK(!cup_u_transform_is_plain(a) && cup_u_transform_is_plain(b));
    CHECK(!cup_u_read_component_gameobject(a,&actual_owner) && actual_owner==other);
    CHECK(!cup_u_read_named_gameobject(first,&actual));
    CHECK(cup_u_read_named_gameobject(other,&actual) && actual==name);
    unsigned char *player=cup_rt_new(0x02000a1d,4), *sibling=cup_rt_new(0x02000a99,4);
    unsigned char *detached=cup_rt_new(0x020009dd,4), *forged=cup_rt_new(CUP_MANAGED_STRING_TAG,12);
    const uint16_t changed[]={66,0,88};
    const unsigned char *new_name=cup_rt_intern_string(changed,3);
    CHECK(player && sibling && detached && forged && new_name);
    CHECK(cup_u_register(player,other) && cup_u_register(sibling,other));
    CHECK(!cup_u_set_player_controller_object_name(detached,new_name));
    CHECK(!cup_u_set_player_controller_object_name(b,new_name));
    CHECK(!cup_u_set_player_controller_object_name(player,forged));
    CHECK(cup_u_read_named_gameobject(other,&actual) && actual==name);
    CHECK(cup_u_set_player_controller_object_name(player,new_name));
    CHECK(cup_u_read_named_gameobject(other,&actual) && actual==new_name);
    CHECK(cup_u_set_player_controller_object_name(sibling,name));
    CHECK(cup_u_read_named_gameobject(other,&actual) && actual==name);
    CHECK(cup_u_finalize_destroy(player));
    CHECK(!cup_u_set_player_controller_object_name(player,new_name));
    CHECK(cup_u_read_named_gameobject(other,&actual) && actual==name);
    CHECK(cup_u_finalize_destroy(other));
    CHECK(!cup_u_set_player_controller_object_name(sibling,new_name));
    return 0;
}
""")
            elf = root/"fixture.elf"
            names = ("cuphead_object_arena.c", "cuphead_unity_objects.c",
                     "cuphead_unity_create.c", "cuphead_managed_string.c")
            subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-nostdlib", "-O2", "-Wall", "-Wextra", "-Werror",
                            f"-Wl,-e,main,-T,{root/'entry.ld'}", "-I", str(native), str(root/"game.o"),
                            str(root/"main.c"), *(str(native/n) for n in names), "-o", str(elf)], check=True)
            arm.FixedTimeTests.run_elf(self,elf)
