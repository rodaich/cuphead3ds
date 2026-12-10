"""Checked original Mathf.Abs forwarding and signed-zero/NaN behavior."""
import copy
import json
import os
from pathlib import Path
import tempfile
import shlex
import subprocess
import unittest

try:
    from . import cuphead_arm11_aot as aot
    from . import test_cuphead_fixed_time as arm
    from .test_cuphead_raycast_owner_math import GAME, CORE, CLR, ROOT
except ImportError:
    import cuphead_arm11_aot as aot
    import test_cuphead_fixed_time as arm
    from test_cuphead_raycast_owner_math import GAME, CORE, CLR, ROOT


class RaycastMathfAbsTests(unittest.TestCase):
    def test_exact_original_wrapper_on_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        log = folder / "CUPHEAD-MANAGED-METHODS.jsonl"
        canonical = log.is_file()
        if not canonical:
            log = folder / "methods.jsonl"
        game, core, clr = (aot.read_methods(log, name) for name in (GAME, CORE, CLR))
        index = json.loads((folder / ("CUPHEAD-MANAGED-TYPE-INDEX.json" if canonical else "types.json")).read_text())
        proof = aot.audit_raycast_owner_math(index, core, clr)
        self.assertEqual(proof, (0x06000360, 0x06003efe, 0x060009ba))
        corrupt = dict(core)
        corrupt[0x060009ba] = copy.deepcopy(core[0x060009ba])
        corrupt[0x060009ba]["instructions"][2]["operand"]["scope_public_key_token"] = ""
        with self.assertRaisesRegex(aot.Unsupported, "scoped System.Math.Abs"):
            aot.audit_raycast_owner_math(index, corrupt, clr)
        original = game[ROOT]
        call = next(i for i in original["instructions"] if isinstance(i["operand"], dict)
                    and i["operand"].get("symbol") == "UnityEngine.Mathf::Abs")
        field = dict(kind="metadata_token", table="Field", rid=0xff00,
                     symbol="LevelPlayerMotor::fixtureValue", declaring_type_token="0x02000a1f")
        ops = [("ldarg.0",None),("ldarg.0",None),("ldfld",field),
               (call["opcode"],call["operand"]),("stfld",field),("ret",None)]
        fixture = dict(original, local_signature_hex="",
                       instructions=[dict(opcode=o, operand=v, offset=i) for i,(o,v) in enumerate(ops)])
        ext = {"0x01000016": "UnityEngine.Collider2D", "0x01000012": "UnityEngine.GameObject"}
        fields = {"0x0400ff00": dict(owner="LevelPlayerMotor",owner_token="0x02000a1f",
                                    symbol=field["symbol"],offset=0,object_size=4,signature_hex="060c")}
        kwargs = dict(fields=fields, unity_registry=True, ref_types=ext, external_types=ext)
        generated = aot.emit_c({ROOT: fixture}, [ROOT], raycast_owner_math_proof=proof, **kwargs)
        self.assertIn("magnitude <= 0x7f800000u", generated)
        with self.assertRaises(aot.Unsupported):
            aot.emit_c({ROOT: fixture}, [ROOT], raycast_owner_math_proof=proof[:2], **kwargs)
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            source = work / "aot.c"
            source.write_text(generated)
            main = work / "main.c"
            main.write_text("""
typedef unsigned u32;
extern void cup_aot_06003dae(unsigned char *);
int main(void) {
    const u32 cases[][2] = {{0xc0600000u,0x40600000u},{0x80000000u,0u|0x80000000u},
        {0xffc12345u,0xffc12345u},{0u,0u},{0x80000001u,1u},{0xff800000u,0x7f800000u}};
    for (unsigned i=0; i<sizeof cases/sizeof cases[0]; i++) {
        u32 sample=cases[i][0];
        cup_aot_06003dae((unsigned char *)&sample);
        if (sample != cases[i][1]) return i+1;
    }
    return 0;
}
""")
            ld = work / "test.ld"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            exe = work / "test.elf"
            subprocess.run([*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-nostdlib","-O2",f"-Wl,-e,main,-T,{ld}",
                            str(source),str(main),"-o",str(exe)],check=True)
            arm.FixedTimeTests.run_elf(self, exe)
