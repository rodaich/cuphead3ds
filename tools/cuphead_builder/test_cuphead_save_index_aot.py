"""Run the exact original getter shape with changing, checked static reads."""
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

GETTER = 0x06000e83
SAVE_PROOF = {"getter":GETTER,"setter":0x06000e84,"cctor":0x06000edc,
              "index_field":0x040017bb,"keys_field":0x040017b7,"clamp_member":0x0a0001f9,"key_count":3}


def fixture():
    owner = "0x0200040b"
    def field(rid, name):
        return dict(kind="metadata_token",table="Field",rid=rid,declaring_type_token=owner,symbol="PlayerData::"+name)
    clamp = dict(kind="metadata_token",table="MemberRef",rid=0x1f9,symbol="UnityEngine.Mathf::Clamp",
                 signature_hex="000308080808",scope_assembly="UnityEngine.CoreModule",scope_public_key_token="")
    body = [(0x925b4,"ldsfld",field(0x17bb,"_CurrentSaveFileIndex")),(0x925b9,"ldc.i4.0",None),
            (0x925ba,"ldsfld",field(0x17b7,"SAVE_FILE_KEYS")),(0x925bf,"ldlen",None),(0x925c0,"conv.i4",None),
            (0x925c1,"ldc.i4.1",None),(0x925c2,"sub",None),(0x925c3,"call",clamp),(0x925c8,"ret",None)]
    record = dict(assembly="Assembly-CSharp.dll",declaring_type_token=owner,type="PlayerData",
                  name="get_CurrentSaveFileIndex",signature_hex="000008",is_static=True,body_status="decoded",
                  exception_handlers=[],instructions=[dict(offset=i,opcode=op,operand=arg) for i,op,arg in body])
    proof = dict(original_find_player_controllers_verified=True, controller_type=0x020009d2,
                 call_offset=1, save_index=SAVE_PROOF)
    return {GETTER:record,0x060012c4:{}}, dict(player_find_proof=proof,unity_registry=True,
                                              ref_types={"0x020009d2":"AbstractPlayerController"})


class SaveIndexAotTests(unittest.TestCase):
    def test_exact_scope_and_operands(self):
        methods, kwargs = fixture()
        source = aot.emit_c(methods,[GETTER],**kwargs)
        self.assertIn("cup_u_read_playerdata_static(0u,",source)
        self.assertIn("cup_u_read_playerdata_static(1u,",source)
        methods[GETTER]["instructions"][2]["operand"]["rid"] = 0x17b8
        with self.assertRaisesRegex(aot.Unsupported,"invalid original PlayerData static field"):
            aot.emit_c(methods,[GETTER],**kwargs)
        methods, kwargs = fixture()
        kwargs["player_find_proof"].pop("save_index")
        with self.assertRaisesRegex(aot.Unsupported,"ldsfld"):
            aot.emit_c(methods,[GETTER],**kwargs)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_compiled_getter(self):
        methods, kwargs = fixture()
        source = aot.emit_c(methods,[GETTER],**kwargs)
        native = Path(__file__).with_name("native")
        cc = shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); obj=p/"save.o"; ld=p/"entry.ld"; elf=p/"test.elf"; main=p/"main.c"
            aot.compile_object(source,obj,cc)
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            main.write_text("""
#include "cuphead_save_index.h"
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[128], second[128];
static unsigned index_bits, key_count=3, step, ready;
extern unsigned cup_aot_06000e83(void);
static int read_static(void *ctx, enum cup_u_playerdata_save_slot slot, uint32_t *out){
    if (ctx != &step || !ready || (unsigned)slot != (step & 1u)) return 0;
    *out = slot == CUP_SAVE_RAW_INDEX ? index_bits : key_count;
    step++;
    return 1;
}
int main(void){
    unsigned out=77;
    if (cup_u_read_playerdata_static(0,&out) || out!=77) return 1;
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_u_bind_playerdata_statics(cup_rt_generation(),read_static,&step) ||
        cup_u_bind_playerdata_statics(cup_rt_generation(),read_static,&step)) return 2;
    if (cup_u_read_playerdata_static(0,&out) || out!=77) return 3;
    ready=1;
    index_bits=0x80000000u;
    if (cup_aot_06000e83()!=0) return 4;
    index_bits=1;
    if (cup_aot_06000e83()!=1) return 5;
    index_bits=0x7fffffffu;
    if (cup_aot_06000e83()!=2 || step!=6) return 6;
    if (!cup_u_read_playerdata_static(0,&out) || out!=index_bits) return 7;
    key_count=4;
    if (cup_u_read_playerdata_static(1,&out) || out!=index_bits) return 8;
    if (!cup_rt_bind_arena(second,sizeof second) || cup_u_read_playerdata_static(0,&out)) return 9;
    return 0;
}
""",encoding="ascii")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",str(main),str(obj),
                            *(str(native/x) for x in ("cuphead_save_index.c","cuphead_object_arena.c")),
                            "-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
