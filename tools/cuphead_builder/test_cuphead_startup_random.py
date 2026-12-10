"""Exercise original-shaped Rand.Bool comparison with an ordered native service."""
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

ROOT, RAND = 0x060012c4, 0x06000aa3
CALL = dict(kind="metadata_token",table="MemberRef",rid=0x172,symbol="UnityEngine.Random::Range",
            signature_hex="0002080808",scope_assembly="UnityEngine.CoreModule",scope_public_key_token="")


def fixture():
    ops=[("ldc.i4.0",None),("ldc.i4.2",None),("call",CALL),("ldc.i4.1",None),
         ("bne.un",0x7dd79),("ldc.i4.1",None),("br",0x7dd7a),("ldc.i4.0",None),("ret",None)]
    data=dict(assembly="Assembly-CSharp.dll",type="Rand",name="Bool",declaring_type_token="0x02000383",
              signature_hex="000002",is_static=True,body_status="decoded",exception_handlers=[],
              instructions=[dict(opcode=op,operand=arg,offset=i+0x7dd72) for i,(op,arg) in enumerate(ops)])
    binding=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
                 random_range=dict(offset=0x7dd74,member=0x0a000172))
    options=dict(unity_registry=True,ref_types={"0x020009d2":"AbstractPlayerController"})
    return {ROOT:{},RAND:data}, options, binding


class StartupRandomTests(unittest.TestCase):
    def test_verifies_exact_scoped_integer_site(self):
        methods, options, proof=fixture()
        c=aot.emit_c(methods,[RAND],player_find_proof=proof,**options)
        self.assertIn("cup_u_startup_random_range",c)
        methods[RAND]["instructions"][2]["operand"]={**CALL,"scope_assembly":"Assembly-CSharp"}
        with self.assertRaisesRegex(aot.Unsupported,"integer draw changed"):
            aot.emit_c(methods,[RAND],player_find_proof=proof,**options)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_one_draw_and_original_true_false_in_arm11(self):
        methods, options, proof=fixture()
        cc=shlex.split(os.environ["ARM11_CC"])
        src=aot.emit_c(methods,[RAND],player_find_proof=proof,**options)
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); obj=p/"random.o"; ld=p/"entry.ld"; elf=p/"check.elf"; c=p/"main.c"
            aot.compile_object(src,obj,cc)
            c.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_startup_random.h"
static _Alignas(8) unsigned char arena[256];
extern uint32_t cup_aot_06000aa3(void);
static int draw(void *state, uint32_t min, uint32_t max, uint32_t *out) {
    unsigned *i=state;
    uint32_t ignored=7;
    if (min || (max!=2 && max!=8) || cup_u_playerdata_puzzle_random_range(0,8,&ignored) || cup_u_startup_random_range(0,2,&ignored) || ignored!=7) return 0;
    *out=(*i)++;
    return 1;
}
int main(void) {
    unsigned count=0;
    uint32_t out=7;
    if (cup_u_bind_startup_random(draw,&count) || !cup_rt_bind_arena(arena,sizeof arena)
        || cup_u_startup_random_range(0,2,&out)
        || !cup_u_bind_startup_random(draw,&count) || cup_u_bind_startup_random(draw,&count)) return 1;
    if (cup_u_startup_random_range(0,3,&out) || count || out!=7) return 2;
    if (cup_aot_06000aa3() || count!=1 || cup_aot_06000aa3()!=1 || count!=2) return 3;
    if (cup_u_startup_random_range(0,2,&out) || out!=7 || count!=3) return 4;
    if (!cup_rt_bind_arena(arena,sizeof arena) || cup_u_startup_random_range(0,2,&out)
        || out!=7 || count!=3 || !cup_u_bind_startup_random(draw,&count)) return 5;
    if (cup_u_playerdata_puzzle_random_range(0,9,&out) || cup_u_playerdata_puzzle_random_range(1,8,&out) ||
        !cup_u_playerdata_puzzle_random_range(0,8,&out) || out!=3 || count!=4 ||
        cup_u_startup_random_range(0,8,&out)) return 6;
    return 0;
}
""",encoding="ascii")
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",str(c),str(obj),
                            str(native/"cuphead_object_arena.c"),str(native/"cuphead_startup_random.c"),
                            "-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
