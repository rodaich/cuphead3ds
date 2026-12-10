"""Verify the scoped controller ARM32 prefix ABI and optional original DLL."""
import hashlib
import json
import os
from pathlib import Path
import unittest

try:
    from . import cuphead_player_controller_layout as layout
except ImportError:
    import cuphead_player_controller_layout as layout


class PlayerControllerLayoutTests(unittest.TestCase):
    def test_verified_mode_remains_scalar_and_base_prefix_is_preserved(self):
        r=layout.assemble([
            ("base","Base",[("a","valid",b"\x06\x02")]),
            ("controller","Controller",[("b","mode",b"\x06\x11\xab\x40"),
                                         ("c","target",b"\x06\x12\x08")])
        ],lambda coded: "exact",lambda coded:self.assertEqual(coded,layout.PLAYER_MODE))
        self.assertEqual(r["object_sizes"],{"base":4,"controller":12})
        self.assertEqual(r["inherited_prefixes"],{"controller":"base"})
        self.assertEqual(r["fields"]["b"]["offset"],4)
        self.assertEqual(r["reference_slot_shapes"],{"c":dict(shape="class",raw_type_token="exact",width=4)})

    def test_unknown_value_is_not_misclassified(self):
        with self.assertRaisesRegex(ValueError,"unverified_inline_enum"):
            layout.assemble([("base","Base",[("a","value",b"\x06\x11\xab\x44")])],
                            lambda c: self.fail("not class"),lambda c: self.fail("not approved enum"))

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT"),"set original archive path")
    def test_archived_controller_field_shapes_but_no_binding(self):
        folder=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])
        file=folder/"types.json"
        if not file.is_file():
            self.skipTest("archived shape fixture unavailable")
        data=json.loads(file.read_text())
        types={c["metadata_token"]:c for c in data["classes"] if c.get("assembly")==layout.GAME}
        chain=[]
        for rid,name in layout.CHAIN:
            token=f"0x{0x02000000+rid:08x}"
            row=types[token]
            self.assertEqual(row["full_name"],name)
            chain.append((token,name,[(f["metadata_token"],f["name"],bytes.fromhex(f["signature_hex"]))
                                     for f in row["field_metadata"] if not f["static"]]))
        r=layout.assemble(chain,lambda t:t,lambda t:self.assertIn(t,(0xfc4,0x2b20,0x2b40)))
        self.assertEqual(len(r["fields"]),32)
        self.assertEqual(len(r["reference_slot_shapes"]),21)
        self.assertNotIn("authoritative_component",r)

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),"set original DLL")
    def test_original_metadata_enrolls_exact_controller(self):
        path=Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"])
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        r=layout.private_player_controller_layout(path,digest)
        c=r["authoritative_component"]
        self.assertEqual((c["typedef_token"],c["assembly_sha256"]),(0x02000a1d,digest))
        self.assertFalse(r["covers_runtime_instantiation"])
        self.assertEqual(len(r["fields"]),32)
