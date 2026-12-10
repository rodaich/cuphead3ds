import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from .cuphead_arm11_aot import Unsupported, class_token_at, compile_object, emit_c, read_methods
    from .test_cuphead_fixed_time import FixedTimeTests as ArmFixture
except ImportError:
    from cuphead_arm11_aot import Unsupported, class_token_at, compile_object, emit_c, read_methods
    import test_cuphead_fixed_time as fixture
    ArmFixture = fixture.FixedTimeTests

# Do not expose the imported TestCase as a module member for discovery.
run_elf = ArmFixture.run_elf
del ArmFixture

GAME = "Assembly-CSharp.dll"


class BoundsSwitchTests(unittest.TestCase):
    def test_reject_bad_or_ill_typed_jump_tables(self):
        root = 0x06000001
        def method(operand, marker="08"):
            return {"signature_hex": "000108" + marker, "body_status": "decoded", "exception_handlers": [],
                    "instructions": [{"offset": 0, "opcode": "ldarg.0"},
                                     {"offset": 1, "opcode": "switch", "operand": operand},
                                     {"offset": 2, "opcode": "ldc.i4.0"},
                                     {"offset": 3, "opcode": "ret"},
                                     {"offset": 4, "opcode": "ldc.i4.1"},
                                     {"offset": 5, "opcode": "ret"}]}
        self.assertIn("case 0u: goto L4", emit_c({root: method(["4"])}, [root]))
        for operand in (["-1"], ["04"], [True], [6], {"0": 4}, [4] * 4097):
            with self.subTest(bad=type(operand)), self.assertRaisesRegex(Unsupported, "invalid switch target"):
                emit_c({root: method(operand)}, [root])
        with self.assertRaisesRegex(Unsupported, "requires an int32 selector"):
            emit_c({root: method([4], marker="0c")}, [root])

    def test_original_bounds_active_switch_on_arm11(self):
        path, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not path or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        root = Path(path)
        raw = root / "CUPHEAD-MANAGED-METHODS.jsonl"
        source = raw if raw.is_file() else root / "methods.jsonl"
        methods = read_methods(source, GAME)
        index = json.loads((root / "types.json").read_text())
        cls = next(x for x in index["classes"] if x["assembly"] == GAME and x["full_name"] == "Bounds")
        roots = [token for token, m in methods.items() if m.get("declaring_type_token") == cls["metadata_token"]
                 and m.get("name") == "GetEnabled"]
        self.assertEqual(len(roots), 1)
        method = methods[roots[0]]
        signature = bytes.fromhex(method["signature_hex"])
        self.assertEqual(signature[:4], b"\x20\x01\x02\x11")
        flag, end = class_token_at(signature, 4)
        self.assertEqual(end, len(signature))
        enum = next(x for x in index["classes"] if x["assembly"] == GAME and x["metadata_token"] == flag)
        self.assertEqual(enum["base_type"], "System.Enum")
        self.assertEqual(next(f for f in enum["field_metadata"] if f["name"] == "value__")["signature_hex"], "0608")
        fields = {}
        for offset, name in enumerate(("leftEnabled", "rightEnabled", "topEnabled", "bottomEnabled")):
            f = next(x for x in cls["field_metadata"] if x["name"] == name)
            self.assertEqual(f["signature_hex"], "0602")
            fields[f["metadata_token"]] = {"owner": cls["full_name"], "owner_token": cls["metadata_token"],
                "symbol": "Bounds::" + name, "offset": offset, "object_size": 4, "signature_hex": "0602"}
        generated = emit_c(methods, roots, enum32={flag: "08"}, fields=fields)
        api = f"cup_aot_{roots[0]:08x}"
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            compiler = shlex.split(cc)
            compile_object(generated, target / "bounds.o", compiler)
            (target / "check.c").write_text(f"""
extern unsigned int {api}(unsigned char *, unsigned int);
int main(void) {{
    unsigned char flags[4];
    for (unsigned a = 0; a < 4; ++a) {{
        for (unsigned b = 0; b < 4; ++b) flags[b] = a == b;
        for (unsigned k = 0; k < 4; ++k)
            if ({api}(flags,k) != (a == k)) return 11 + k;
        if ({api}(flags,0xffffffffu) != (a == 3) || {api}(flags,4) != (a == 3)) return 21;
    }}
    return 0;
}}
""")
            (target / "mem.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-fno-sanitize=all", "-nostdlib", "-O2",
                            f"-Wl,-e,main,-T,{target/'mem.ld'}", str(target/"bounds.o"),
                            str(target/"check.c"), "-o", str(target/"check.elf")], check=True)
            run_elf(self, target/"check.elf")
