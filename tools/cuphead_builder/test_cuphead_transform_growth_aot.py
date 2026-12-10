"""Closed Transform list creation and Add through scoped ARM11 native calls."""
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

MAKE, ADD=0x0600fabc,0x06003e01
OWNER="0x02000a2c"
TRANSFORM="0x01000003"
SPEC="15120501120d"


def fixture():
    field=dict(kind="metadata_token",table="Field",rid=0x453d,declaring_type_token=OWNER,
               symbol="PlatformManager::ignoredPlatforms")

    def member(name,rid,signature):
        return dict(kind="metadata_token",table="MemberRef",rid=rid,signature_hex=signature,
                    declaring_symbol="System.Collections.Generic.List`1::"+name,
                    scope_assembly="mscorlib",scope_public_key_token="b77a5c561934e089",owner_type_spec_hex=SPEC)

    def body(name,sig,ops):
        return dict(assembly="Assembly-CSharp.dll",type="PlatformManager",declaring_type_token=OWNER,
                    name=name,signature_hex=sig,is_static=False,body_status="decoded",exception_handlers=[],
                    instructions=[dict(opcode=o,operand=v,offset=100+i) for i,(o,v) in enumerate(ops)])

    make=body("fixtureMake","200001",[("ldarg.0",None),("newobj",member(".ctor",0x49c,"200001")),
                                     ("stfld",field),("ret",None)])
    add=body("Add","200101120d",[("ldarg.0",None),("ldfld",field),("ldarg.1",None),
                                  ("callvirt",member("Add",0x49e,"2001011300")),("ret",None)])
    compare=dict(original_transform_list_comparer_verified=True,contains_offsets={0x06000ff2:300,0x06003e03:400})
    growth=dict(exact_growth_policy_proven=True,verified_empty_initial_capacity=0,minimum_growth_capacity=4,
                capacity_multiplier=2,add_increments_version_after_store=True,verified_array_resize_dispatch=True,
                original_add_sites={0x06000ff2:302,0x06003e01:103})
    opts=dict(ref_types={OWNER:"PlatformManager",TRANSFORM:"UnityEngine.Transform"},
              external_types={TRANSFORM:"UnityEngine.Transform"},
              fields={"0x0400453d":dict(owner_token=OWNER,owner="PlatformManager",symbol=field["symbol"],
                                        signature_hex="06"+SPEC,object_size=4,offset=0)},
              closed_lists={SPEC:dict(tag=aot.GROWING_TRANSFORM_LIST,capacity=0)},
              arena_ref_writes=True,unity_registry=True,transform_contains_proof=compare)
    return {MAKE:make,ADD:add},opts,growth


class TransformGrowthAotTests(unittest.TestCase):
    def test_growing_abi_requires_source_proof(self):
        records,opts,growth=fixture()
        with self.assertRaises(aot.Unsupported):
            aot.emit_c(records,[MAKE,ADD],**opts)
        result=aot.emit_c(records,[MAKE,ADD],transform_growth_proof=growth,**opts)
        self.assertIn("cup_transform_growth_create()",result)
        self.assertIn("cup_transform_growth_add(",result)
        with self.assertRaises(aot.Unsupported):
            aot.emit_c(records,[MAKE,ADD],transform_growth_proof={**growth,"capacity_multiplier":3},**opts)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_arm11_original_add_binding_grows_instead_of_dropping_entries(self):
        records,opts,growth=fixture()
        src=aot.emit_c(records,[MAKE,ADD],transform_growth_proof=growth,**opts)
        cc=shlex.split(os.environ["ARM11_CC"]); n=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp); c=r/"main.c"; ld=r/"fixture.ld"; obj=r/"caller.o"; elf=r/"fixture.elf"
            aot.compile_object(src,obj,cc)
            c.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_transform_list_growth.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
static _Alignas(8) unsigned char arena[768];
extern void cup_aot_0600fabc(unsigned char *);
extern void cup_aot_06003e01(unsigned char *,unsigned char *);
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *m=cup_rt_new(0x02000a2cu,4), *o=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *t=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    if (!m || !o || !t || !cup_u_register(o,o) || !cup_u_register(t,o)) return 2;
    cup_aot_0600fabc(m);
    for (unsigned i=0;i<5;i++) cup_aot_06003e01(m,i==1 ? 0 : t);
    unsigned char *ref=(unsigned char *)(uintptr_t)*(uint32_t *)m,*slot;
    CupTransformGrowthState state;
    if (!cup_transform_growth_read_state(ref,&state) || state.size!=5u || state.capacity!=8u ||
        state.version!=5u || !cup_transform_growth_get(ref,1,&slot) || slot ||
        !cup_transform_growth_get(ref,4,&slot) || slot!=t) return 3;
    return 0;
}
""",encoding="ascii")
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            files=("cuphead_object_arena.c","cuphead_unity_objects.c",
                   "cuphead_transform_list.c","cuphead_transform_list_growth.c")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-O2",f"-I{n}",f"-Wl,-e,main,-T,{ld}",str(c),str(obj),
                            *(str(n/name) for name in files),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
