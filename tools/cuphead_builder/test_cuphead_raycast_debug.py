"""Exercise the narrowly scoped original DrawLine crossing."""
import copy
import os
from pathlib import Path
import unittest

try:
    from . import cuphead_arm11_aot as aot
    from . import cuphead_raycast_debug as debug
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_raycast_debug as debug


def fixture():
    d={"kind":"metadata_token","table":"MemberRef","rid":debug.MEMBER&0xffffff,"symbol":"UnityEngine.Debug::DrawLine",
       "scope_assembly":"UnityEngine.CoreModule","scope_public_key_token":"","signature_hex":debug.PUBLIC_SIG}
    return {"assembly":debug.GAME,"type":"Debug","declaring_type_token":"0x0200041f","name":"DrawLine",
            "signature_hex":debug.PUBLIC_SIG,"is_static":True,"exception_handlers":[],"body_status":"decoded",
            "instructions":[{"opcode":op,"operand":d if op=="call" else None,"offset":i}
                            for i,op in enumerate(("ldarg.0","ldarg.1","ldarg.2","call","ret"))]}


class RaycastDebugTests(unittest.TestCase):
    def test_exact_wrapper_metadata(self):
        record=fixture()
        self.assertEqual(len(debug.exact_record(record)),5)
        for k,value in (("scope_assembly","Other.CoreModule"),("scope_public_key_token","0000"),("rid",25)):
            wrong=copy.deepcopy(record)
            wrong["instructions"][3]["operand"][k]=value
            with self.assertRaisesRegex(ValueError,"original_debug_drawline_unverified"):
                debug.exact_record(wrong)

    def test_fresh_original_wrappers(self):
        folder,dll=(os.getenv(k) for k in ("CUPHEAD_PRIVATE_AUDIT","CUPHEAD_ORIGINAL_GAME_ASSEMBLY"))
        if not (folder and dll):
            self.skipTest("fresh original managed audit and raw DLL required")
        records=aot.read_methods(Path(folder)/"CUPHEAD-MANAGED-METHODS.jsonl",debug.GAME)
        self.assertEqual(debug.prove_debug_draw_line(Path(dll),records[debug.WRAPPER]),debug.PROOF)
