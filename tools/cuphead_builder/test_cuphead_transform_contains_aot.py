"""Scoped original Contains uses verified Mono/Unity equality, not CLR pointer equality."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_arm11_aot as aot
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import cuphead_arm11_aot as aot
    import test_cuphead_fixed_time as arm

ROOT=0x06003e03
MANAGER="0x02000a2c"
TRANSFORM="0x01000003"
TAG="0x02f00133"
SPEC="15120501120d"
PROOF={"original_transform_list_comparer_verified":True,
       "contains_offsets":{0x06003e03:103,0x06000ff2:501},"list_growth_bound":False}


def build_scope():
    field=dict(table="Field",kind="metadata_token",rid=0x453d,declaring_type_token=MANAGER,
               symbol="PlatformManager::ignoredPlatforms")
    member=dict(table="MemberRef",kind="metadata_token",rid=0x6fa,signature_hex="2001021300",
                declaring_symbol="System.Collections.Generic.List`1::Contains",scope_assembly="mscorlib",
                scope_public_key_token="b77a5c561934e089",owner_type_spec_hex=SPEC)
    row=dict(assembly="Assembly-CSharp.dll",type="PlatformManager",declaring_type_token=MANAGER,
             name="IsPlatformIgnored",signature_hex="200102120d",is_static=False,body_status="decoded",
             exception_handlers=[],instructions=[dict(opcode=op,operand=arg,offset=100+i)
             for i,(op,arg) in enumerate((("ldarg.0",None),("ldfld",field),("ldarg.1",None),
                                         ("callvirt",member),("ret",None)))])
    cfg=dict(fields={"0x0400453d":dict(owner="PlatformManager",owner_token=MANAGER,symbol=field["symbol"],
                                      signature_hex="06"+SPEC,offset=0,object_size=4)},
             external_types={TRANSFORM:"UnityEngine.Transform"},
             ref_types={MANAGER:"PlatformManager",TRANSFORM:"UnityEngine.Transform"},unity_registry=True,
             closed_lists={SPEC:{"tag":TAG,"capacity":4}})
    return {ROOT:row},cfg


class TransformContainsAotTests(unittest.TestCase):
    def test_scoped_binding_keeps_unproved_call_unavailable(self):
        records,cfg=build_scope()
        with self.assertRaisesRegex(aot.Unsupported,"exact closed comparer"):
            aot.emit_c(records,[ROOT],**cfg)
        result=aot.emit_c(records,[ROOT],transform_contains_proof=PROOF,**cfg)
        self.assertIn("cup_transform_list_managed_contains(",result)
        records[ROOT]["instructions"][3]["operand"]["scope_assembly"]="Other"
        with self.assertRaisesRegex(aot.Unsupported,"exact closed comparer"):
            aot.emit_c(records,[ROOT],transform_contains_proof=PROOF,**cfg)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_destroyed_first_and_null_first_are_not_swapped_on_arm11(self):
        records,cfg=build_scope()
        result=aot.emit_c(records,[ROOT],transform_contains_proof=PROOF,**cfg)
        compiler=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); c=root/"main.c"; obj=root/"list.o"; elf=root/"fixture.elf"; ld=root/"fixture.ld"
            aot.compile_object(result,obj,compiler)
            c.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_ref_list.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#define TAG 0x02f00133u
static _Alignas(8) unsigned char arena[768];
extern uint32_t cup_aot_06003e03(unsigned char *, unsigned char *);
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4), *t=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *m=cup_rt_new(0x02000a2cu,4), *stored=cup_ref_list_create(TAG,4), *nil=cup_ref_list_create(TAG,4);
    if (!owner || !t || !m || !stored || !nil || !cup_u_register(owner,owner) || !cup_u_register(t,owner)
        || !cup_ref_list_add((CupRefList *)stored,t) || !cup_ref_list_add((CupRefList *)nil,0)
        || !cup_rt_store_ref(m,stored,TAG)) return 2;
    if (cup_aot_06003e03(m,0) || !cup_u_finalize_destroy(t) || !cup_aot_06003e03(m,0)) return 3;
    if (!cup_rt_store_ref(m,nil,TAG)) return 4;
    return cup_aot_06003e03(m,t) || !cup_aot_06003e03(m,0) ? 5 : 0;
}
""",encoding="ascii")
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            names=("cuphead_object_arena.c","cuphead_unity_objects.c","cuphead_ref_list.c","cuphead_transform_list.c")
            subprocess.run([*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",
                            str(c),str(obj),*(str(native/n) for n in names),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
