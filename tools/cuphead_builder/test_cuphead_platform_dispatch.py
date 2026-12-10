"""The original landing-site virtual slot must dispatch by native CLR type."""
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

ROOT=0x06003db0
BASE=0x06000ff2
OVERRIDE=0x06003647
PLATFORM="0x0200043c"
DERIVED="0x02000aae"
MOTOR="0x02000a1f"
TRANSFORM="0x01000003"
TYPES={PLATFORM:"LevelPlatform",DERIVED:"PlatformingLevelPlatformSag",MOTOR:"LevelPlayerMotor",
       TRANSFORM:"UnityEngine.Transform"}
PROOF={"offset":0x21e5d0,"declaration":BASE,
       "targets":{int(PLATFORM,16):BASE,int(DERIVED,16):OVERRIDE},"abstract_receiver_types":()}


def fixture():
    fields={}
    def fld(n,owner,name,sig,offset,sz):
        fields[f"0x04{n:06x}"]=dict(owner=TYPES[owner],owner_token=owner,
                               symbol=TYPES[owner]+"::"+name,offset=offset,object_size=sz,signature_hex=sig)
        return dict(kind="metadata_token",table="Field",rid=n,declaring_type_token=owner,symbol=TYPES[owner]+"::"+name)
    p=fld(1,MOTOR,"platform","061290f0",0,8)
    t=fld(2,MOTOR,"child","06120d",4,8)
    a=fld(3,PLATFORM,"marker","0608",0,4)
    b=fld(4,DERIVED,"marker","0608",0,4)
    def row(owner,name,sig,virtual,ops,offset):
        return dict(assembly="Assembly-CSharp.dll",type=TYPES[owner],declaring_type_token=owner,
                    name=name,signature_hex=sig,is_static=False,is_virtual=virtual,body_status="decoded",
                    exception_handlers=[],local_signature_hex="",instructions=[
                        dict(opcode=op,operand=arg,offset=offset+i) for i,(op,arg) in enumerate(ops)])
    def impl(owner,value,f):
        return row(owner,"AddChild","200101120d",True,[("ldarg.0",None),("ldc.i4.s",value),
                                                        ("stfld",f),("ret",None)],0)
    site=dict(kind="metadata_token",table="MethodDef",rid=BASE&0xffffff,symbol="LevelPlatform::AddChild")
    root=row(MOTOR,"OnGrounded","200001",False,[("ldarg.0",None),("ldfld",p),("ldarg.0",None),
                                           ("ldfld",t),("callvirt",site),("ret",None)],PROOF["offset"]-4)
    return {ROOT:root,BASE:impl(PLATFORM,11,a),OVERRIDE:impl(DERIVED,27,b)},fields


class ScopedPlatformDispatchTests(unittest.TestCase):
    def options(self,fields):
        return dict(fields=fields,ref_types=TYPES,external_types={TRANSFORM:"UnityEngine.Transform"},
                    base_prefixes={DERIVED:PLATFORM},unity_registry=True)

    def test_exact_option_and_subtype_implementations(self):
        records,fields=fixture()
        opts=self.options(fields)
        with self.assertRaisesRegex(aot.Unsupported,"requires raw virtual slot dispatch proof"):
            aot.emit_c(records,[ROOT],**opts)
        src=aot.emit_c(records,[ROOT],platform_addchild_dispatch=PROOF,**opts)
        self.assertIn("case 0x0200043cu: cup_aot_06000ff2",src)
        self.assertIn("case 0x02000aaeu: cup_aot_06003647",src)
        self.assertIn("default: __builtin_trap()",src)
        wrong=copy.deepcopy(PROOF)
        wrong["targets"][int(PLATFORM,16)]=OVERRIDE
        with self.assertRaises(aot.Unsupported):
            aot.emit_c(records,[ROOT],platform_addchild_dispatch=wrong,**opts)
        wrong=copy.deepcopy(records)
        wrong[OVERRIDE]["signature_hex"]="200001"
        with self.assertRaises(aot.Unsupported):
            aot.emit_c(wrong,[ROOT],platform_addchild_dispatch=PROOF,**opts)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_synthetic_base_and_override_route_to_distinct_arm11_bodies(self):
        records,fields=fixture()
        src=aot.emit_c(records,[ROOT],platform_addchild_dispatch=PROOF,**self.options(fields))
        cc=shlex.split(os.environ["ARM11_CC"])
        n=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp); a=tmp/"a.o"; elf=tmp/"dispatch.elf"
            aot.compile_object(src,a,cc)
            (tmp/"main.c").write_text("""
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[256];
extern void cup_aot_06003db0(unsigned char *);
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *self=cup_rt_new(0x02000a1fu,8), *p=cup_rt_new(0x0200043cu,4);
    unsigned char *q=cup_rt_new(0x02000aaeu,4), *t=cup_rt_new(0x02fffffeu,4);
    if (!self || !p || !q || !t || !cup_rt_store_ref(self,p,0x0200043cu)
        || !cup_rt_store_ref(self+4,t,0x02fffffeu)) return 2;
    cup_aot_06003db0(self);
    if (*(uint32_t *)p!=11 || *(uint32_t *)q!=0 || !cup_rt_store_ref(self,q,0x02000aaeu)) return 3;
    cup_aot_06003db0(self);
    return *(uint32_t *)p!=11 || *(uint32_t *)q!=27 ? 4 : 0;
}
""",encoding="ascii")
            ld=tmp/"proof.ld"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-nostdlib","-O2",f"-I{n}",f"-Wl,-e,main,-T,{ld}",
                            str(tmp/"main.c"),str(a),str(n/"cuphead_object_arena.c"),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
