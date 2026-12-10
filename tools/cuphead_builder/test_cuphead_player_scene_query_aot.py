"""Scoped scene query and CLR reference-array access on ARM11 (fixture)."""
import copy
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

ROOT=0x060012c4
LEVEL="0x02000491"
CONTROLLER="0x020009d2"
DERIVED="0x02000a1d"
GO="0x01000012"
FIND={"kind":"metadata_token","table":"MethodSpec","rid":0xb2,
      "declaring_symbol":"UnityEngine.Object::FindObjectsOfType","scope_assembly":"UnityEngine.CoreModule",
      "scope_public_key_token":"","instantiation_hex":"0a0112a748","signature_hex":"1001001d1e00"}
OWNER={"kind":"metadata_token","table":"MemberRef","rid":0x15c,"symbol":"UnityEngine.Component::get_gameObject",
       "signature_hex":"20001249","scope_assembly":"UnityEngine.CoreModule","scope_public_key_token":""}
PROOF={"original_find_player_controllers_verified":True,"call_offset":100,"controller_type":int(CONTROLLER,16),
       "owner_read_offset":115}


def fixture():
    def field(rid,name,offset,sig):
        return (dict(kind="metadata_token",table="Field",rid=rid,declaring_type_token=LEVEL,
                     symbol="Level::"+name),
                dict(owner="Level",owner_token=LEVEL,symbol="Level::"+name,offset=offset,
                     object_size=12,signature_hex=sig))
    count,count_layout=field(1,"fixtureCount",0,"0608")
    first,first_layout=field(2,"fixtureFirst",4,"0612a748")
    owner,owner_layout=field(3,"fixtureOwnerPresent",8,"0608")
    ops=[("call",FIND),("stloc.0",None),("ldarg.0",None),("ldloc.0",None),("ldlen",None),
         ("stfld",count),("ldarg.0",None),("ldloc.0",None),("ldc.i4.0",None),("ldelem.ref",None),
         ("stfld",first),("ldarg.0",None),("ldloc.0",None),("ldc.i4.0",None),("ldelem.ref",None),
         ("callvirt",OWNER),("brfalse",120),("ldc.i4.1",None),("stfld",owner),("ret",None),
         ("pop",None),("ret",None)]
    row=dict(assembly="Assembly-CSharp.dll",type="Level",name="CreatePlayers",signature_hex="200001",
             declaring_type_token=LEVEL,body_status="decoded",is_static=False,exception_handlers=[],
             local_signature_hex="07011d12a748",
             instructions=[dict(opcode=o,operand=a,offset=i+100) for i,(o,a) in enumerate(ops)])
    opts=dict(fields={"0x04000001":count_layout,"0x04000002":first_layout,"0x04000003":owner_layout},
              ref_types={LEVEL:"Level",CONTROLLER:"AbstractPlayerController",DERIVED:"LevelPlayerController",GO:"UnityEngine.GameObject"},
              external_types={GO:"UnityEngine.GameObject"},
              base_prefixes={DERIVED:CONTROLLER},arena_ref_writes=True,unity_registry=True)
    return {ROOT:row},opts


class PlayerSceneQueryAotTests(unittest.TestCase):
    def test_kind_binding_and_fail_closed_scope(self):
        records,opts=fixture()
        with self.assertRaises(aot.Unsupported):
            aot.emit_c(records,[ROOT],**opts)
        s=aot.emit_c(records,[ROOT],player_find_proof=PROOF,**opts)
        self.assertIn("cup_u_find_active_components(cup_match_020009d2",s)
        self.assertIn("cup_rt_read_mapped_array_count",s)
        self.assertIn("cup_rt_checked_mapped_element",s)
        self.assertIn("cup_u_read_component_gameobject",s)
        copied=copy.deepcopy(records)
        copied[ROOT]["instructions"][0]["operand"]["instantiation_hex"]="0a0112a874"
        with self.assertRaisesRegex(aot.Unsupported,"unproved original FindObjectsOfType"):
            aot.emit_c(copied,[ROOT],player_find_proof=PROOF,**opts)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_query_filters_and_loads_typed_reference_from_actual_native_array(self):
        records,opts=fixture()
        code=aot.emit_c(records,[ROOT],player_find_proof=PROOF,**opts)
        cc=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); c=root/"main.c"; obj=root/"generated.o"; elf=root/"fixture.elf"; ld=root/"entry.ld"
            aot.compile_object(code,obj,cc)
            c.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_scene_component_query.h"
static _Alignas(8) unsigned char arena[768];
static CupSceneComponentRow rows[2];
static unsigned calls;
extern void cup_aot_060012c4(unsigned char *);
static int snapshot(int (*p)(uint32_t),const CupSceneComponentRow **out,uint32_t *count,void *unused) {
    if (unused || !p(0x020009d2u) || !p(0x02000a1du) || p(0x02000491u)) return 0;
    *out=rows; *count=2; ++calls; return CUP_SCENE_QUERY_COMPLETE;
}
static int register_row(unsigned i,unsigned active,uint32_t type) {
    unsigned char *g=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4), *t=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *p=cup_rt_new(type,4);
    if (!g || !t || !p || !cup_u_register(g,g) || !cup_u_register(t,g) || !cup_u_register(p,g)
        || !cup_u_publish_gameobject_active_self(g,active) || !cup_u_publish_transform_parent(t,0,CUP_NATIVE_TRANSFORM))
        return 0;
    rows[i]=(CupSceneComponentRow){p,t,1u,0u};
    return 1;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena) || !register_row(0,0,0x020009d2u)
        || !register_row(1,1,0x02000a1du) || !cup_u_bind_scene_enumerator(snapshot,0)) return 1;
    unsigned char *level=cup_rt_new(0x02000491u,12);
    if (!level) return 2;
    cup_aot_060012c4(level);
    const uint32_t *proof=(const uint32_t *)level;
    return calls==1 && proof[0]==1u && proof[1]==(uint32_t)(uintptr_t)rows[1].component
        && proof[2]==1u ? 0 : 3;
}
""",encoding="ascii")
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            names=("cuphead_object_arena.c","cuphead_unity_objects.c","cuphead_scene_component_query.c")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",str(c),str(obj),
                            *(str(native/a) for a in names),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
