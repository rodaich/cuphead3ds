"""Compile and execute scoped original Color payload without faking Debug.DrawLine."""
import copy
import json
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

GAME, CORE = "Assembly-CSharp.dll", "UnityEngine.CoreModule.dll"
TOKEN, OWNER = 0x06003dae, "0x02000a1f"


def synthetic_color_index():
    return {"classes":[dict(assembly=CORE,metadata_token="0x02000122",full_name="UnityEngine.Color",
                           layout_kind="sequential",base_type="System.ValueType",
                           field_metadata=[dict(name=k,signature_hex="060c",static=False,
                                                metadata_token=f"0x040003{n:02x}")
                                           for n,k in enumerate("rgba",0x1d)])],
            "type_references":[dict(assembly=GAME,metadata_token=aot.RAYCAST_COLOR,
                                    full_name="UnityEngine.Color",scope_assembly="UnityEngine.CoreModule")]}


class RaycastColorTests(unittest.TestCase):
    def test_actual_audited_red_bodies_and_arm11_payload(self):
        audit,cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"),os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("requires original private method audit and ARM11_CC")
        folder=Path(audit)
        logs=folder/"CUPHEAD-MANAGED-METHODS.jsonl"
        if logs.is_file():
            index=json.loads((folder/"CUPHEAD-MANAGED-TYPE-INDEX.json").read_text())
        else:
            # Legacy audit contains the original helper bodies but omits
            # layout/scope records. Use an explicitly mock schema for this
            # structural test; never supply it to original-source CI.
            logs=folder/"methods.jsonl"
            index=synthetic_color_index()
        core=aot.read_methods(logs,CORE)
        game=aot.read_methods(logs,GAME)
        bits=aot.audit_raycast_color(index,core)
        self.assertEqual(bits,(0x3f800000,0,0,0x3f800000))
        bad=copy.deepcopy(core[0x06001322])
        bad["instructions"][3]["operand"]["rid"]=0x320
        with self.assertRaisesRegex(aot.Unsupported,"constructor field order"):
            aot.audit_raycast_color(index,{**core,0x06001322:bad})
        bad=copy.deepcopy(core[0x06001335])
        bad["instructions"][4]["bytes"]="2200000000"
        with self.assertRaisesRegex(aot.Unsupported,"constants changed"):
            aot.audit_raycast_color(index,{**core,0x06001335:bad})
        operand=next(i["operand"] for i in game[TOKEN]["instructions"] if isinstance(i["operand"],dict)
                     and i["operand"].get("symbol")=="UnityEngine.Color::get_red")
        field=dict(kind="metadata_token",table="Field",rid=0xffee,
                   symbol="LevelPlayerMotor::fixtureColor",declaring_type_token=OWNER)
        records={TOKEN:dict(game[TOKEN],local_signature_hex="",instructions=[
            dict(opcode=op,operand=o,offset=i) for i,(op,o) in enumerate(
               (("ldarg.0",None),("call",operand),("stfld",field),("ret",None)))])}
        fields={"0x0400ffee":dict(owner="LevelPlayerMotor",owner_token=OWNER,symbol=field["symbol"],
                                  offset=0,object_size=16,signature_hex="061165")}
        source=aot.emit_c(records,[TOKEN],fields=fields,raycast_color_proof=bits)
        with self.assertRaises(aot.Unsupported):
            aot.emit_c(records,[TOKEN],fields=fields)
        unrelated=copy.deepcopy(records)
        unrelated[TOKEN]["instructions"][1]["operand"]["symbol"]="UnityEngine.Color::get_blue"
        with self.assertRaises(aot.Unsupported):
            aot.emit_c(unrelated,[TOKEN],fields=fields,raycast_color_proof=bits)
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            obj,main,ld,elf=(work/i for i in ("color.o","main.c","test.ld","color.elf"))
            aot.compile_object(source,obj,shlex.split(cc))
            main.write_text("""
extern void cup_aot_06003dae(unsigned char *);
int main(void) {
    unsigned words[4]={1u,2u,3u,4u};
    cup_aot_06003dae((unsigned char *)words);
    return !(words[0]==0x3f800000u && words[1]==0u && words[2]==0u && words[3]==0x3f800000u);
}
""")
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-nostdlib","-O2",f"-Wl,-e,main,-T,{ld}",str(main),
                            str(obj),"-o",str(elf)],check=True,capture_output=True)
            arm.FixedTimeTests.run_elf(self,elf)
