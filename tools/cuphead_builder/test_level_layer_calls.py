"""Exact scoped NameToLayer, String.Empty and owner layer state on ARM11."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from .cuphead_arm11_aot import Unsupported, compile_object, emit_c, unity_layer_member
    from . import test_cuphead_fixed_time as arm
except ImportError:
    from cuphead_arm11_aot import Unsupported, compile_object, emit_c, unity_layer_member
    import test_cuphead_fixed_time as arm

GO = {"0x01000001": "UnityEngine.GameObject"}
EMPTY = {"kind":"metadata_token", "table":"MemberRef", "symbol":"System.String::Empty",
         "signature_hex":"060e", "scope_assembly":"mscorlib", "scope_public_key_token":"b77a5c561934e089"}
LOOKUP = {"kind":"metadata_token", "table":"MemberRef", "symbol":"UnityEngine.LayerMask::NameToLayer",
          "signature_hex":"0001080e", "scope_assembly":"UnityEngine.CoreModule", "scope_public_key_token":""}
SET = dict(LOOKUP, symbol="UnityEngine.GameObject::set_layer", signature_hex="20010108")
TAG = dict(LOOKUP, symbol="UnityEngine.GameObject::set_tag", signature_hex="2001010e")


def record(signature, commands):
    return {"signature_hex": signature, "body_status": "decoded", "exception_handlers": [],
            "instructions": [{"offset": i, "opcode": op, "operand": operand}
                             for i, (op, operand) in enumerate(commands)]}


def make_source(enabled=True, lookup=LOOKUP):
    methods = {
        0x06000001: record("00000e", [("ldsfld", EMPTY), ("ret", None)]),
        0x06000002: record("0001080e", [("ldarg.0", None), ("call", lookup), ("ret", None)]),
        0x06000003: record("000201120508", [("ldarg.0", None), ("ldarg.1", None), ("callvirt", SET), ("ret", None)]),
        0x06000004: record("00020112050e", [("ldarg.0", None), ("ldarg.1", None), ("callvirt", TAG), ("ret", None)]),
    }
    return emit_c(methods, list(methods), external_types=GO, ref_types=GO,
                  managed_strings=True, unity_registry=enabled)


class LevelLayerTests(unittest.TestCase):
    def test_strict_method_scope_and_signature(self):
        self.assertTrue(unity_layer_member(LOOKUP, LOOKUP["symbol"], LOOKUP["signature_hex"]))
        self.assertFalse(unity_layer_member(dict(LOOKUP, scope_assembly="Wrong"), LOOKUP["symbol"], LOOKUP["signature_hex"]))
        self.assertIn("cup_u_name_to_layer", make_source())
        with self.assertRaises(Unsupported):
            make_source(False)
        with self.assertRaises(Unsupported):
            make_source(lookup=dict(LOOKUP, signature_hex="00010808"))

    def test_verified_layer_table_and_owner_state_on_arm11(self):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        native = Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            compiler = shlex.split(cc)
            compile_object(make_source(), root/"game.o", compiler)
            (root/"entry.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            (root/"main.c").write_text("""
#include <stddef.h>
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_layers.h"
#include "cuphead_managed_string.h"
extern unsigned char *cup_aot_06000001(void);
extern uint32_t cup_aot_06000002(unsigned char *);
extern void cup_aot_06000003(unsigned char *,uint32_t);
extern void cup_aot_06000004(unsigned char *,unsigned char *);
static _Alignas(8) unsigned char storage[1024];
/* Bare ARM fixture only: GCC may emit byte fill for static table initializers. */
void *memset(void *d,int val,size_t n) {
    volatile unsigned char *p=d; while(n--) *p++=(unsigned char)val; return d;
}
#define CHECK(p) do { if (!(p)) return __LINE__; } while(0)
int main(void) {
    CHECK(cup_rt_bind_arena(storage,sizeof storage));
    unsigned char *owner = cup_rt_new(0x02000001u,4), *component=cup_rt_new(0x02000002u,4);
    CHECK(owner && component && cup_u_register(owner,owner) && cup_u_register(component,owner));
    static const uint16_t ground[] = {'B','o','u','n','d','s','_','G','r','o','u','n','d'};
    static const uint16_t other[] = {'b','o','u','n','d','s','_','g','r','o','u','n','d'};
    unsigned char *a = cup_rt_intern_string(ground,sizeof ground/sizeof *ground);
    unsigned char *b = cup_rt_intern_string(other,sizeof other/sizeof *other);
    CHECK(a && b);
    uint32_t value=88;
    CHECK(!cup_u_name_to_layer(a,&value) && value == 88);
    static const unsigned char *table[32];
    table[20]=a;
    CHECK(cup_u_publish_layer_names(table));
    CHECK(cup_aot_06000001()==cup_rt_intern_string(0,0));
    CHECK(cup_aot_06000002(a)==20 && cup_aot_06000002(b)==UINT32_MAX);
    CHECK(!cup_u_read_gameobject_layer(owner,&value) && value==88);
    cup_aot_06000003(owner,20);
    CHECK(cup_u_read_gameobject_layer(owner,&value) && value==20);
    CHECK(!cup_u_set_gameobject_layer(component,20) && !cup_u_set_gameobject_layer(owner,32));
    const unsigned char *tag = 0;
    CHECK(!cup_u_read_gameobject_tag(owner,&tag) && !cup_u_set_gameobject_tag(owner,a));
    const unsigned char *tags[1] = {a};
    CHECK(cup_u_publish_project_tags(tags,1));
    CHECK(!cup_u_set_gameobject_tag(component,a) && !cup_u_set_gameobject_tag(owner,b));
    cup_aot_06000004(owner,a);
    CHECK(cup_u_read_gameobject_tag(owner,&tag) && tag==a);
    const unsigned char *changed[1] = {b};
    CHECK(!cup_u_publish_project_tags(changed,1));
    CHECK(cup_u_read_gameobject_tag(owner,&tag) && tag==a);
    table[19]=a;
    CHECK(!cup_u_publish_layer_names(table) && cup_aot_06000002(a)==20);
    CHECK(cup_u_finalize_destroy(owner) && !cup_u_read_gameobject_layer(owner,&value));
    CHECK(cup_rt_bind_arena(storage,sizeof storage));
    CHECK(!cup_u_name_to_layer(a,&value) && !cup_u_read_gameobject_tag(owner,&tag));
    return 0;
}
""")
            elf = root/"fixture.elf"
            names = ("cuphead_object_arena.c", "cuphead_unity_objects.c",
                     "cuphead_unity_layers.c", "cuphead_managed_string.c")
            subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-nostdlib", "-O2", "-Wall", "-Wextra", "-Werror",
                            f"-Wl,-e,main,-T,{root/'entry.ld'}", "-I", str(native), str(root/"game.o"),
                            str(root/"main.c"), *(str(native/n) for n in names), "-o", str(elf)], check=True)
            arm.FixedTimeTests.run_elf(self, elf)
