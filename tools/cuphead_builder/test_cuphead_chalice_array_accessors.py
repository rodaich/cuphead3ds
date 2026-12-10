"""Exact Level Boolean[] property round trip in a controlled ARM11 fixture."""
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

ROOT, GET, SET = 0x060012c4, 0x0600129d, 0x0600129e
LEVEL="0x02000491"


def fixture():
    field=dict(kind="metadata_token",table="Field",rid=0x1c11,declaring_type_token=LEVEL,
               symbol="Level::<BlockChaliceCharm>k__BackingField")
    boolean=dict(kind="metadata_token",table="TypeRef",rid=0xa2,symbol="System.Boolean")

    def method(token, name):
        return dict(kind="metadata_token",table="MethodDef",rid=token&0xffffff,symbol="Level::"+name)

    def row(name, sig, ops):
        return dict(assembly="Assembly-CSharp.dll",type="Level",name=name,signature_hex=sig,
                    declaring_type_token=LEVEL,is_static=False,exception_handlers=[],body_status="decoded",
                    instructions=[dict(opcode=op,operand=arg,offset=100+i) for i,(op,arg) in enumerate(ops)])

    create=row("CreatePlayers","200001",[
        ("ldarg.0",None),("ldc.i4.2",None),("newarr",boolean),
        ("call",method(SET,"set_BlockChaliceCharm")),("ldarg.0",None),("call",method(GET,"get_BlockChaliceCharm")),
        ("ldc.i4.0",None),("ldc.i4.1",None),("stelem.i1",None),("ret",None)])
    getter=row("get_BlockChaliceCharm","20001d02",[("ldarg.0",None),("ldfld",field),("ret",None)])
    setter=row("set_BlockChaliceCharm","2001011d02",[("ldarg.0",None),("ldarg.1",None),("stfld",field),("ret",None)])
    proof=dict(original_find_player_controllers_verified=True,call_offset=70,controller_type=0x020009d2,
               arrays={"new_controller":(),"new_bool":(102,),"controller_field":0x1c05,
                       "stelem.ref":(),"stelem.i1":(108,),"ldelem.i1":(),"ldelem.u1":()},
               chalice_accessors={"getter":GET,"setter":SET,"field":0x1c11})
    layout=dict(owner="Level",owner_token=LEVEL,symbol=field["symbol"],signature_hex="061d02",offset=0,object_size=4)
    opts=dict(fields={"0x04001c11":layout},ref_types={LEVEL:"Level","0x020009d2":"AbstractPlayerController"},
              unity_registry=True,arena_ref_writes=True)
    return {ROOT:create,GET:getter,SET:setter},opts,proof


class ChaliceArrayAccessorsTests(unittest.TestCase):
    def test_scope_includes_both_exact_accessors(self):
        records,opts,proof=fixture()
        source=aot.emit_c(records,[ROOT],player_find_proof=proof,**opts)
        self.assertIn("cup_aot_0600129e(",source)
        self.assertIn("cup_aot_0600129d(",source)
        self.assertIn("cup_rt_store_cli_byte_element",source)
        records[GET]["name"]="unproved"
        with self.assertRaisesRegex(aot.Unsupported,"property signature changed"):
            aot.emit_c(records,[ROOT],player_find_proof=proof,**opts)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_same_packed_array_survives_setter_and_getter_on_arm11(self):
        records,opts,proof=fixture()
        src=aot.emit_c(records,[ROOT],player_find_proof=proof,**opts)
        cc=shlex.split(os.environ["ARM11_CC"])
        n=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); obj=root/"boot.o"; ld=root/"entry.ld"; elf=root/"check.elf"; c=root/"main.c"
            aot.compile_object(src,obj,cc)
            c.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_cli_byte_array.h"
static _Alignas(8) unsigned char arena[256];
extern void cup_aot_060012c4(unsigned char *);
extern unsigned char *cup_aot_0600129d(unsigned char *);
int main(void) {
    uint32_t a=7u,b=7u;
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *level=cup_rt_new(0x02000491u,4);
    if (!level) return 2;
    cup_aot_060012c4(level);
    unsigned char *array=cup_aot_0600129d(level);
    if (!cup_rt_load_cli_byte_element(array,0x02c00002u,0,&a) ||
        !cup_rt_load_cli_byte_element(array,0x02c00002u,1,&b)) return 3;
    return a!=1u || b!=0u;
}
""",encoding="ascii")
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            names=("cuphead_object_arena.c","cuphead_cli_byte_array.c")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-O2",f"-I{n}",f"-Wl,-e,main,-T,{ld}",str(c),str(obj),
                            *(str(n/name) for name in names),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
