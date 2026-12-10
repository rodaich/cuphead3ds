"""Validate exact original AddComponent MethodSpec and Physics2D setter bindings."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from .cuphead_arm11_aot import compile_object, emit_c, unity_add_boundary_component
    from . import test_cuphead_fixed_time as arm
except ImportError:
    from cuphead_arm11_aot import compile_object, emit_c, unity_add_boundary_component
    import test_cuphead_fixed_time as arm

BOX, BODY, GO, VEC = "0x0100000a", "0x01000006", "0x01000012", "0x0100000b"
EXTERNAL = {BOX:"UnityEngine.BoxCollider2D", BODY:"UnityEngine.Rigidbody2D",
            GO:"UnityEngine.GameObject", VEC:"UnityEngine.Vector2"}
ADD_BOX = {"kind":"metadata_token", "table":"MethodSpec", "rid":0x6b, "instantiation_hex":"0a011229",
           "declaring_symbol":"UnityEngine.GameObject::AddComponent", "signature_hex":"3001001e00",
           "scope_assembly":"UnityEngine.CoreModule", "scope_public_key_token":""}
ADD_BODY = dict(ADD_BOX, rid=0xb8, instantiation_hex="0a011219")


def phys(name, sig):
    return {"kind":"metadata_token", "table":"MemberRef", "symbol":"UnityEngine." + name,
            "signature_hex":sig, "scope_assembly":"UnityEngine.Physics2DModule", "scope_public_key_token":""}


def record(signature, local_sig, ins):
    return {"signature_hex":signature, "local_signature_hex":local_sig,
            "body_status":"decoded", "exception_handlers":[],
            "instructions":[{"offset":i,"opcode":op,"operand":v} for i,(op,v) in enumerate(ins)]}


class ColliderMethodTests(unittest.TestCase):
    def test_exact_fresh_addcomponent_scope_and_instantiation(self):
        self.assertEqual(unity_add_boundary_component(ADD_BOX, EXTERNAL), (BOX, EXTERNAL[BOX]))
        self.assertEqual(unity_add_boundary_component(ADD_BODY, EXTERNAL), (BODY, EXTERNAL[BODY]))
        for bad in (dict(ADD_BOX, instantiation_hex="0a01122d"),
                    dict(ADD_BOX, scope_assembly="UnityEngine.Physics2DModule"),
                    dict(ADD_BODY, signature_hex="20001219"),
                    dict(ADD_BOX, declaring_symbol="UnityEngine.Component::AddComponent")):
            self.assertIsNone(unity_add_boundary_component(bad, EXTERNAL))

    def test_exact_setters_and_scoped_registration_on_arm11(self):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        box = [("ldarg.0",None),("callvirt",ADD_BOX),("stloc.0",None),
               ("ldloc.0",None),("ldarg.1",None),("callvirt",phys("BoxCollider2D::set_size","200101112d")),
               ("ldloc.0",None),("ldc.i4.1",None),("callvirt",phys("Collider2D::set_isTrigger","20010102")),
               ("ldloc.0",None),("ret",None)]
        body = [("ldarg.0",None),("callvirt",ADD_BODY),("stloc.0",None)]
        for field in ("gravityScale","drag","angularDrag"):
            body += [("ldloc.0",None),("ldarg.1",None),("callvirt",phys("Rigidbody2D::set_"+field,"2001010c"))]
        body += [("ldloc.0",None),("ldc.i4.1",None),("callvirt",phys("Rigidbody2D::set_isKinematic","20010102")),
                 ("ldloc.0",None),("ret",None)]
        methods = {0x06000001:record("000212291249112d","07011229",box),
                   0x06000002:record("0002121912490c","07011219",body)}
        c = emit_c(methods,list(methods),external_types=EXTERNAL,
                   ref_types={k:EXTERNAL[k] for k in (GO,BOX,BODY)},value_types={VEC:8},unity_registry=True)
        native = Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            compiler = shlex.split(cc)
            compile_object(c,root/"game.o",compiler)
            (root/"entry.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            (root/"main.c").write_text("""
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
#include "cuphead_unity_physics_state.h"
typedef struct {uint32_t w[2];} Vec2;
extern unsigned char *cup_aot_06000001(unsigned char *,Vec2);
extern unsigned char *cup_aot_06000002(unsigned char *,float);
static _Alignas(8) unsigned char storage[1024];
#define CHECK(x) do { if(!(x)) return __LINE__; } while(0)
int main(void) {
    CHECK(cup_rt_bind_arena(storage,sizeof storage));
    unsigned char *owner=cup_u_create_named_gameobject(cup_rt_intern_string(0,0));
    CHECK(owner);
    const Vec2 size={{0x461c4000u,0x43c80000u}};
    unsigned char *box=cup_aot_06000001(owner,size), *body=cup_aot_06000002(owner,0.f);
    CupBoxCollider2DState a; CupRigidbody2DState b;
    CHECK(cup_u_read_box_collider_state(box,&a));
    CHECK(cup_u_read_rigidbody_state(body,&b));
    CHECK(a.size_xy[0]==size.w[0] && a.size_xy[1]==size.w[1] && a.is_trigger==1);
    CHECK(b.gravity_scale==0 && b.drag==0 && b.angular_drag==0 && b.is_kinematic==1);
    return 0;
}
""")
            elf = root/"fixture.elf"
            names = ("cuphead_object_arena.c","cuphead_unity_objects.c","cuphead_unity_create.c",
                     "cuphead_managed_string.c","cuphead_unity_physics_state.c")
            subprocess.run([*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-nostdlib","-O2","-Wall","-Wextra","-Werror",
                            f"-Wl,-e,main,-T,{root/'entry.ld'}","-I",str(native),str(root/"game.o"),
                            str(root/"main.c"),*(str(native/n) for n in names),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
