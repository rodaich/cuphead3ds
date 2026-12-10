"""Verified parameterless landing event shape plus native Action fixture."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
from types import SimpleNamespace
import unittest

try:
    from . import cuphead_arm11_aot as aot
    from . import cuphead_ground_action_proof as proof
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_ground_action_proof as proof
    import test_cuphead_fixed_time as arm

OWNER="0x02000a1f"
ACTION="0x01000020"
FIELD_SIG="06128081"
SHAPE={"reference":ACTION,"field_signature":FIELD_SIG,"invoke_offset":55,"field_offsets":(51,54),
       "scope":"mscorlib","public_key_token":"b77a5c561934e089"}


def fixture():
    field=dict(kind="metadata_token",table="Field",rid=0x44d2,declaring_type_token=OWNER,
               symbol="LevelPlayerMotor::OnGroundedEvent")
    m=dict(kind="metadata_token",table="MemberRef",rid=0x3c4,symbol="System.Action::Invoke",
           signature_hex="200001",scope_assembly="mscorlib",scope_public_key_token="b77a5c561934e089")
    decoded=[dict(opcode=op,operand=operand,offset=50+i,bytes="00") for i,(op,operand) in enumerate(
       (("ldarg.0",None),("ldfld",field),("brfalse",56),("ldarg.0",None),("ldfld",field),("callvirt",m),("ret",None)))]
    row=dict(assembly="Assembly-CSharp.dll",type="LevelPlayerMotor",name="OnGrounded",
             signature_hex="200001",declaring_type_token=OWNER,body_status="decoded",
             is_static=False,exception_handlers=[],instructions=decoded)
    opts=dict(ref_types={OWNER:"LevelPlayerMotor",ACTION:"System.Action"},
              external_types={ACTION:"System.Action"},unity_registry=True,
              fields={"0x040044d2":dict(owner="LevelPlayerMotor",owner_token=OWNER,symbol=field["symbol"],
                                        signature_hex=FIELD_SIG,offset=0,object_size=4)})
    return {proof.GROUND:row},opts


class GroundedActionTests(unittest.TestCase):
    def test_checked_source_sequence_and_no_unscoped_aot_access(self):
        records,opts=fixture()
        cooked=records[proof.GROUND]["instructions"]
        model=[]
        for x in cooked:
            arg=x["operand"]
            if x["opcode"]=="ldfld":
                arg=SimpleNamespace(value=proof.FIELD)
            if x["opcode"]=="callvirt":
                arg=SimpleNamespace(value=proof.INVOKE)
            model.append(SimpleNamespace(offset=x["offset"],opcode=SimpleNamespace(name=x["opcode"]),
                         operand=arg,get_bytes=lambda:b"\x00"))
        self.assertEqual(proof.raw_site(model,cooked)[:2],((51,54),55))
        model[2].operand=55
        with self.assertRaisesRegex(proof.GroundActionProofError,"conditional_sequence_changed"):
            proof.raw_site(model,cooked)
        with self.assertRaisesRegex(aot.Unsupported,"exact original OnGroundedEvent field proof"):
            aot.emit_c(records,[proof.GROUND],**opts)
        c=aot.emit_c(records,[proof.GROUND],ground_action_proof=SHAPE,**opts)
        self.assertIn("cup_delegate_invoke(0x02f002a0u",c)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_arm11_null_skips_and_multicast_uses_zero_argument_adapters_in_order(self):
        records,opts=fixture()
        body=aot.emit_c(records,[proof.GROUND],ground_action_proof=SHAPE,**opts)
        cc=shlex.split(os.environ["ARM11_CC"])
        n=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); obj=root/"landing.o"; elf=root/"fixture.elf"; ld=root/"entry.ld"; c=root/"main.c"
            aot.compile_object(body,obj,cc)
            c.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_delegate.h"
#define TAG 0x02f002a0u
static _Alignas(8) unsigned char arena[1024];
static uint32_t observed;
extern void cup_aot_06003db0(unsigned char *);
static void listen(unsigned char *target, unsigned char *no_argument) {
    if (no_argument) { observed=9999; return; }
    observed=observed*10u+target[0];
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *m=cup_rt_new(0x02000a1fu,4);
    unsigned char *a=cup_rt_new(0x0200043cu,4),*b=cup_rt_new(0x0200043cu,4),*combo=0;
    if (!m || !a || !b) return 2;
    a[0]=2; b[0]=7;
    cup_aot_06003db0(m);
    if (observed) return 3;
    unsigned char *x=cup_delegate_bind(TAG,a,listen),*y=cup_delegate_bind(TAG,b,listen);
    if (!x || !y || !cup_delegate_combine(TAG,x,y,&combo) || !cup_rt_store_ref(m,combo,TAG)) return 4;
    cup_aot_06003db0(m);
    return observed==27 ? 0 : 5;
}
""",encoding="ascii")
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-O2",f"-I{n}",f"-Wl,-e,main,-T,{ld}",str(c),str(obj),
                            str(n/"cuphead_delegate.c"),str(n/"cuphead_object_arena.c"),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)

    def test_fresh_original_parameterless_action_if_supplied(self):
        audit,dll=(os.getenv(k) for k in ("CUPHEAD_PRIVATE_AUDIT","CUPHEAD_ORIGINAL_GAME_ASSEMBLY"))
        if not (audit and dll):
            self.skipTest("fresh original managed audit and raw DLL required")
        log=Path(audit)/"CUPHEAD-MANAGED-METHODS.jsonl"
        game=aot.read_methods(log,"Assembly-CSharp.dll")
        result=proof.prove_ground_action(Path(dll),game[proof.GROUND])
        self.assertEqual(len(result["field_offsets"]),2)
        self.assertLess(result["field_offsets"][1],result["invoke_offset"])
