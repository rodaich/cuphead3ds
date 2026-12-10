"""Original startup's controller and Boolean array operations (ARM11 fixture)."""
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
ELEMENT="0x020009d2"


def fixture():
    layouts={}
    def field(rid,name,sig,offset):
        label="Level::"+name
        layouts[f"0x04{rid:06x}"]=dict(owner="Level",owner_token=LEVEL,symbol=label,
             signature_hex=sig,offset=offset,object_size=16)
        return dict(kind="metadata_token",table="Field",rid=rid,symbol=label,declaring_type_token=LEVEL)
    original=field(1,"fixtureController","0612a748",0)
    players=field(2,"players","061d12a748",4)
    unsigned_value=field(3,"fixtureByte","0608",8)
    signed_value=field(4,"fixtureSignedByte","0608",12)
    ctl=dict(kind="metadata_token",table="TypeDef",rid=0x9d2,symbol="AbstractPlayerController")
    b=dict(kind="metadata_token",table="TypeRef",rid=0x72,symbol="System.Boolean")
    controller=(("ldarg.0",None),("ldc.i4.2",None),("newarr",ctl),("dup",None),("ldc.i4.1",None),
                ("ldarg.0",None),("ldfld",original),("stelem.ref",None),("stfld",players))
    # The original has a controller-array local but no Boolean[] local.
    def byte_part(result,op):
        return (("ldarg.0",None),("ldc.i4.2",None),("newarr",b),("dup",None),("ldc.i4.1",None),
                ("ldc.i4",511),("stelem.i1",None),("ldc.i4.1",None),(op,None),("stfld",result))
    program=controller+byte_part(unsigned_value,"ldelem.u1")+byte_part(signed_value,"ldelem.i1")+(("ret",None),)
    ops=[dict(opcode=op,operand=arg,offset=100+i) for i,(op,arg) in enumerate(program)]
    def where(op):
        return tuple(i["offset"] for i in ops if i["opcode"]==op)
    proof={"original_find_player_controllers_verified":True,"call_offset":5,"controller_type":int(ELEMENT,16),
           "arrays":dict(new_controller=(102,),new_bool=tuple(i["offset"] for i in ops
               if i["opcode"]=="newarr" and i["operand"]==b),controller_field=2,
               **{x:where(x) for x in ("stelem.ref","stelem.i1","ldelem.i1","ldelem.u1")})}
    methods={ROOT:dict(assembly="Assembly-CSharp.dll",type="Level",name="CreatePlayers",is_static=False,
                       signature_hex="200001",declaring_type_token=LEVEL,body_status="decoded",
                       exception_handlers=[],instructions=ops)}
    opts=dict(fields=layouts,unity_registry=True,arena_ref_writes=True,
              ref_types={LEVEL:"Level",ELEMENT:"AbstractPlayerController"})
    return methods,proof,opts


class PlayerNewArrayTests(unittest.TestCase):
    def test_emits_only_the_proved_reference_and_byte_array_slots(self):
        methods,binding,opts=fixture()
        sq=aot.emit_c(methods,[ROOT],player_find_proof=binding,**opts)
        self.assertIn("cup_rt_new_mapped_array(0x02d00002u,",sq)
        self.assertIn("cup_rt_new_cli_byte_array(0x02c00002u,",sq)
        self.assertIn("|= 0xffffff00u",sq)
        methods[ROOT]["instructions"][2]["operand"]["rid"]=1
        with self.assertRaisesRegex(aot.Unsupported,"proved CLR element"):
            aot.emit_c(methods,[ROOT],player_find_proof=binding,**opts)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_arm11_player_arrays_retain_ref_order_and_cli_i1_sign(self):
        methods,binding,opts=fixture()
        source=aot.emit_c(methods,[ROOT],player_find_proof=binding,**opts)
        cc=shlex.split(os.environ["ARM11_CC"]); native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); m=p/"main.c"; obj=p/"native.o"; elf=p/"fixture.elf"; ld=p/"entry.ld"
            aot.compile_object(source,obj,cc)
            m.write_text("""
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[512];
extern void cup_aot_060012c4(unsigned char *);
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *level=cup_rt_new(0x02000491u,16), *player=cup_rt_new(0x020009d2u,4);
    if (!level || !player || !cup_rt_store_ref(level,player,0x020009d2u)) return 2;
    cup_aot_060012c4(level);
    const uint32_t *p=(const uint32_t *)level;
    unsigned char *array=(unsigned char *)(uintptr_t)p[1];
    uint32_t len;
    if (!cup_rt_read_mapped_array_count(array,0x02d00002u,4,0,&len) || len!=2u) return 3;
    const uint32_t *a=(const uint32_t *)cup_rt_checked_mapped_element(array,0x02d00002u,0,4,0);
    const uint32_t *b=(const uint32_t *)cup_rt_checked_mapped_element(array,0x02d00002u,1,4,0);
    return a && b && !*a && *b==(uint32_t)(uintptr_t)player && p[2]==255u && p[3]==0xffffffffu ? 0 : 4;
}
""",encoding="ascii")
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                 "-ffreestanding","-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",
                 str(m),str(obj),str(native/"cuphead_object_arena.c"),str(native/"cuphead_cli_byte_array.c"),
                 "-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
