"""Exercise the original factory's scoped CLR cast without instantiating a scene."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_arm11_aot as aot, test_cuphead_fixed_time as arm
except ImportError:
    import cuphead_arm11_aot as aot
    import test_cuphead_fixed_time as arm

FACTORY, CURRENT, ROOT = 0x06003b0f, 0x06001269, 0x060012c4
RETRO, LEVEL, CONTROLLER = "0x02000251","0x02000491","0x020009d2"


def fixture():
    def row(owner, owner_id, name, sig, offsets, code):
        return dict(assembly="Assembly-CSharp.dll",declaring_type_token=owner_id,type=owner,name=name,
                    is_static=True,signature_hex=sig,body_status="decoded",exception_handlers=[],
                    instructions=[dict(offset=i,opcode=op,operand=arg) for i,(op,arg) in zip(offsets,code)])
    target=dict(kind="metadata_token",table="TypeDef",rid=0x251,symbol="RetroArcadeLevel")
    cur=dict(kind="metadata_token",table="MethodDef",rid=CURRENT&0xffffff,symbol="Level::get_Current")
    data={
        ROOT:{},
        FACTORY:row("AbstractPlayerController",CONTROLLER,"Create","000312a74811ab20112d11ab40",
                    [0x211cbf,0x211cc4,0x211cc9,0x211cca,0x211ccb],
                    [("call",cur),("castclass",target),("pop",None),("ldnull",None),("ret",None)]),
        CURRENT:row("Level",LEVEL,"get_Current","0000129244",[0,1],[("ldnull",None),("ret",None)]),
    }
    opts=dict(unity_registry=True,ref_types={RETRO:"RetroArcadeLevel",LEVEL:"Level",
               CONTROLLER:"AbstractPlayerController"},base_prefixes={RETRO:LEVEL},
              enum32={"0x02000ac8":"08","0x02000ad0":"08"},
              value_types={"0x0100000b":8},external_types={"0x0100000b":"UnityEngine.Vector2"})
    proof=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
               factory_retro_cast=dict(offset=0x211cc4,type=0x02000251))
    return data, opts, proof


class PlayerFactoryCastTests(unittest.TestCase):
    def test_emit_exact_cast_and_never_convert_failure_to_null(self):
        data,opts,proof=fixture()
        c=aot.emit_c(data,[FACTORY],player_find_proof=proof,**opts)
        self.assertIn("cup_u_checked_component_cast(",c)
        self.assertIn("cup_match_02000251",c)
        data[FACTORY]["instructions"][1]["operand"]["rid"]=0x252
        with self.assertRaisesRegex(aot.Unsupported,"unverified original factory"):
            aot.emit_c(data,[FACTORY],player_find_proof=proof,**opts)
        with self.assertRaisesRegex(aot.Unsupported,"invalid original factory"):
            aot.emit_c(data,[FACTORY],player_find_proof=proof,**{**opts,"base_prefixes":{}})

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_managed_null_tombstones_wrong_type_and_generation_on_arm11(self):
        data,opts,proof=fixture()
        emitted=aot.emit_c(data,[FACTORY],player_find_proof=proof,**opts)
        native=Path(__file__).with_name("native")
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); obj=p/"factory.o"; ld=p/"entry.ld"; elf=p/"test.elf"; code=p/"main.c"
            aot.compile_object(emitted,obj,cc)
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            code.write_text("""
#include "cuphead_component_cast.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
static _Alignas(8) unsigned char arena[256], next[256];
static int accept(uint32_t tag) { return tag==0x02000251u; }
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *go=cup_rt_new(0x02fffff9u,4), *retro=cup_rt_new(0x02000251u,4);
    unsigned char *base=cup_rt_new(0x02000491u,4), *unregistered=cup_rt_new(0x02000251u,4);
    if (!go || !retro || !base || !unregistered || !cup_u_register(go,go)
        || !cup_u_register(retro,go) || !cup_u_register(base,go)) return 2;
    unsigned char *out=go;
    if (!cup_u_checked_component_cast(0,accept,&out) || out!=0) return 3;
    if (!cup_u_checked_component_cast(retro,accept,&out) || out!=retro) return 4;
    if (cup_u_checked_component_cast(base,accept,&out) || cup_u_checked_component_cast(unregistered,accept,&out)
        || out!=retro) return 5;
    if (!cup_u_finalize_destroy(go) || !cup_u_checked_component_cast(retro,accept,&out)
        || out!=retro || !cup_u_equal(retro,0)) return 6;
    if (!cup_rt_bind_arena(next,sizeof next) || cup_u_checked_component_cast(retro,accept,&out)
        || out!=retro) return 7;
    return 0;
}
""",encoding="ascii")
            names=("cuphead_component_cast.c","cuphead_object_arena.c","cuphead_unity_objects.c")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",str(code),str(obj),
                            *(str(native/name) for name in names),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
