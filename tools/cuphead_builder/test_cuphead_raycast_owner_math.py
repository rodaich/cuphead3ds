"""Original raycast Math.Abs and Collider→GameObject native owner fragments."""
import copy
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

try:
    from . import cuphead_arm11_aot as aot
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import cuphead_arm11_aot as aot
    import test_cuphead_fixed_time as arm

GAME, CORE, CLR = "Assembly-CSharp.dll", "UnityEngine.CoreModule.dll", "mscorlib.dll"
NATIVE = Path(__file__).resolve().with_name("native")
ROOT = 0x06003dae


class RaycastOwnerMathTests(unittest.TestCase):
    def test_requires_exact_original_owner_and_math_metadata(self):
        with self.assertRaisesRegex(aot.Unsupported,"exact original Component"):
            aot.audit_raycast_owner_math({"classes":[]},{},{})

    def test_original_owner_and_signed_zero_nan_policy_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        log = folder/"CUPHEAD-MANAGED-METHODS.jsonl"
        canonical = log.is_file()
        if not canonical:
            log = folder/"methods.jsonl"
        game, core, mscorlib = (aot.read_methods(log,a) for a in (GAME,CORE,CLR))
        type_path = folder/("CUPHEAD-MANAGED-TYPE-INDEX.json" if canonical else "types.json")
        raw = json.loads(type_path.read_text())
        local = {"0x02000a1f":"LevelPlayerMotor","0x02000a2e":"Hit"}
        ext = {"0x01000016":"UnityEngine.Collider2D","0x01000012":"UnityEngine.GameObject"}
        classes = [c for c in raw["classes"] if (c["assembly"]==GAME and c["metadata_token"] in local)
                   or (c["assembly"],c["full_name"]) in ((CORE,"UnityEngine.Component"),(CORE,"UnityEngine.GameObject"),
                                                         (CLR,"System.Math"))]
        refs = ([r for r in raw["type_references"] if r["assembly"]==GAME and r["metadata_token"] in ext]
                if canonical or "type_references" in raw else
                [dict(assembly=GAME,metadata_token=t,full_name=n,scope_assembly=aot.EXTERNAL_SCOPES[n])
                 for t,n in ext.items()])
        index = dict(classes=classes,type_references=refs)
        self.assertEqual(aot.audit_raycast_owner_math(index,core,mscorlib),(0x06000360,0x06003efe))
        broken = dict(mscorlib)
        broken[0x06003efe] = copy.deepcopy(mscorlib[0x06003efe])
        broken[0x06003efe]["instructions"][2]["opcode"] = "bge"
        with self.assertRaisesRegex(aot.Unsupported,"unordered"):
            aot.audit_raycast_owner_math(index,core,broken)
        original = game[ROOT]
        abs_call = next(i for i in original["instructions"] if isinstance(i.get("operand"),dict)
                        and i["operand"].get("symbol")=="System.Math::Abs")
        owner_at = next(j for j,i in enumerate(original["instructions"]) if isinstance(i.get("operand"),dict)
                        and i["operand"].get("symbol")=="UnityEngine.Component::get_gameObject")
        owner_call = original["instructions"][owner_at]
        store = original["instructions"][owner_at+1]
        self.assertEqual(store["operand"]["symbol"],"Hit::gameObject")
        fields = {}
        def fixture_field(rid,name,off,sig):
            symbol = "LevelPlayerMotor::"+name
            fields[f"0x04{rid:06x}"] = dict(owner="LevelPlayerMotor",owner_token="0x02000a1f",symbol=symbol,
                                          offset=off,object_size=12,signature_hex=sig)
            return dict(kind="metadata_token",table="Field",rid=rid,symbol=symbol,declaring_type_token="0x02000a1f")
        value = fixture_field(0xff00,"fixtureValue",0,"060c")
        collider = fixture_field(0xff01,"fixtureCollider",4,"061259")
        hit = fixture_field(0xff02,"fixtureHit",8,"0612a8b8")
        fields["0x04004546"] = dict(owner="Hit",owner_token="0x02000a2e",symbol="Hit::gameObject",
                                    offset=8,object_size=16,signature_hex="061249")
        def op(code, operand=None):
            return dict(opcode=code,operand=operand)
        # Isolated exact original Math.Abs and owner/store instructions;
        # fixture fields only supply controlled inputs and read back results.
        ops = [op("ldarg.0"),op("ldarg.0"),op("ldfld",value),abs_call,op("stfld",value),
               op("ldarg.0"),op("ldfld",hit),op("ldarg.0"),op("ldfld",collider),
               owner_call,store,op("ret")]
        fixture = dict(original,local_signature_hex="",instructions=[dict(o,offset=n) for n,o in enumerate(ops)])
        layout = dict(assembly=GAME,fields=fields,ref_types={**local,**ext},external_types=ext,
                      arena_ref_writes=True,unity_registry=True,raycast_owner_math=True)
        records = [fixture,core[0x06000360],mscorlib[0x06003efe]]
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work/"types.json").write_text(json.dumps(index))
            (work/"layout.json").write_text(json.dumps(layout))
            (work/"methods.jsonl").write_text("".join(json.dumps(r)+"\n" for r in records))
            subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/"builder_cli.py"),"cuphead","arm11-aot",
                            str(work/"methods.jsonl"),"--layout",str(work/"layout.json"),"--type-index",str(work/"types.json"),
                            "--method",hex(ROOT),"--cc",cc,"--output",str(work/"owner.o")],check=True)
            (work/"main.c").write_text("""
#include <stdint.h>
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
#define GO 0x02fffff9u
#define BOX 0x02fffffcu
static _Alignas(8) unsigned char arena[1024];
extern void cup_aot_06003dae(unsigned char *);
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *motor=cup_rt_new(0x02000a1fu,12), *hit=cup_rt_new(0x02000a2eu,16);
    unsigned char *owner=cup_rt_new(GO,4), *box=cup_rt_new(BOX,4);
    CHECK(motor && hit && owner && box);
    CHECK(cup_u_register(owner,owner) && cup_u_register(box,owner)
          && cup_rt_store_ref(motor+4,box,BOX) && cup_rt_store_ref(motor+8,hit,0x02000a2eu));
    uint32_t *input=(uint32_t *)motor, *observed=(uint32_t *)hit;
    static const uint32_t tests[][2]={
        {0xc0600000u,0x40600000u}, {0x40600000u,0x40600000u}, {0x80000000u,0x80000000u},
        {0u,0u}, {0x80000001u,1u}, {0xff800000u,0x7f800000u}, {0xffc12345u,0xffc12345u},
        {0x7fc54321u,0x7fc54321u},
    };
    for (unsigned i=0;i<sizeof(tests)/sizeof(tests[0]);++i) {
        input[0]=tests[i][0]; cup_aot_06003dae(motor);
        CHECK(input[0]==tests[i][1] && observed[2]==(uint32_t)(uintptr_t)owner);
    }
    if (REJECT) {
        CHECK(cup_u_finalize_destroy(box) && cup_u_equal(box,0));
        cup_aot_06003dae(motor);
        return 99;
    }
    return 0;
}
""")
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            cmd = [*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                   "-fno-sanitize=all","-nostdlib","-O2",f"-I{NATIVE}",f"-Wl,-e,main,-T,{work/'test.ld'}",
                   str(work/"owner.o"),str(work/"main.c"),
                   *[str(NATIVE/n) for n in ("cuphead_object_arena.c","cuphead_unity_objects.c")]]
            from unicorn import UcError, UC_ERR_INSN_INVALID
            for reject in (0,1):
                exe = work/f"test{reject}.elf"
                subprocess.run([*cmd,f"-DREJECT={reject}","-o",str(exe)],check=True)
                if reject:
                    with self.assertRaises(UcError) as trapped:
                        arm.FixedTimeTests.run_elf(self,exe)
                    self.assertEqual(trapped.exception.errno,UC_ERR_INSN_INVALID)
                else:
                    arm.FixedTimeTests.run_elf(self,exe)
