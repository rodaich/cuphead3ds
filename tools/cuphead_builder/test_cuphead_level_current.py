"""Original Level.Current accessor shape on a controlled ARM11 runtime."""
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

READ, WRITE, CREATE=0x06001269,0x0600126a,0x060012c4
LEVEL, DERIVED, PLAYER="0x02000491","0x02000e50","0x020009d2"


def fixture():
    field=dict(kind="metadata_token",table="Field",rid=0x1bda,declaring_type_token=LEVEL,
               symbol="Level::<Current>k__BackingField")
    def record(name,sig,body):
        return dict(assembly="Assembly-CSharp.dll",declaring_type_token=LEVEL,type="Level",name=name,
                    signature_hex=sig,is_static=True,body_status="decoded",exception_handlers=[],
                    instructions=[dict(offset=i,opcode=op,operand=arg) for i,(op,arg) in enumerate(body)])
    methods={CREATE:{},READ:record("get_Current","0000129244",(("ldsfld",field),("ret",None))),
             WRITE:record("set_Current","000101129244",(("ldarg.0",None),("stsfld",field),("ret",None)))}
    options=dict(unity_registry=True,base_prefixes={DERIVED:LEVEL},
                 ref_types={LEVEL:"Level",PLAYER:"AbstractPlayerController",DERIVED:"TestLevel"})
    proof=dict(original_find_player_controllers_verified=True,controller_type=int(PLAYER,16),call_offset=1,
               level_current=dict(getter=READ,setter=WRITE,field=0x04001bda))
    return methods,options,proof


class LevelCurrentTests(unittest.TestCase):
    def test_only_authenticated_field_is_lowered(self):
        methods,options,proof=fixture()
        src=aot.emit_c(methods,[READ,WRITE],player_find_proof=proof,**options)
        self.assertIn("cup_u_write_level_current(",src)
        self.assertIn("cup_u_read_level_current(",src)
        methods[WRITE]["instructions"][1]["operand"]["rid"]=0x1bdb
        with self.assertRaisesRegex(aot.Unsupported,"unverified original Level.Current"):
            aot.emit_c(methods,[READ,WRITE],player_find_proof=proof,**options)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_release_and_generation_rules_on_arm11(self):
        methods,options,proof=fixture()
        source=aot.emit_c(methods,[READ,WRITE],player_find_proof=proof,**options)
        native=Path(__file__).with_name("native")
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); obj=p/"current.o"; ld=p/"entry.ld"; elf=p/"test.elf"; main=p/"main.c"
            aot.compile_object(source,obj,cc)
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            main.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_level_current.h"
#include "cuphead_unity_objects.h"
static _Alignas(8) unsigned char arena[256], second[256];
extern void cup_aot_0600126a(unsigned char *);
extern unsigned char *cup_aot_06001269(void);
static int accept(uint32_t t){return t==0x02000491u || t==0x02000e50u;}
int main(void) {
    unsigned char *out=arena;
    if (cup_u_read_level_current(accept,&out) || out!=arena || cup_u_begin_level_current(0)) return 1;
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 2;
    const uint32_t gen=cup_rt_generation();
    unsigned char *go=cup_rt_new(0x02fffff9u,4), *level=cup_rt_new(0x02000e50u,4);
    unsigned char *wrong=cup_rt_new(0x020009d2u,4);
    if (!level || !wrong || !cup_u_register(go,go) || !cup_u_register(level,go) ||
        !cup_u_register(wrong,go) || !cup_u_begin_level_current(gen) || cup_aot_06001269()) return 3;
    cup_aot_0600126a(level);
    if (cup_aot_06001269()!=level || cup_u_begin_level_current(gen) ||
        cup_u_write_level_current(wrong,accept) || cup_aot_06001269()!=level) return 4;
    if (!cup_u_finalize_destroy(level) || cup_aot_06001269()!=level) return 5;
    cup_aot_0600126a(0);
    if (cup_aot_06001269() || !cup_rt_bind_arena(second,sizeof second) ||
        cup_u_read_level_current(accept,&out) || out!=arena ||
        !cup_u_begin_level_current(cup_rt_generation()) || cup_aot_06001269()) return 6;
    return 0;
}
""",encoding="ascii")
            names=("cuphead_level_current.c","cuphead_component_cast.c","cuphead_object_arena.c","cuphead_unity_objects.c")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",str(main),str(obj),
                            *(str(native/name) for name in names),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
