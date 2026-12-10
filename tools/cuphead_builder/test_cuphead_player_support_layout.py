"""Validate prefab camera and stats offsets using the private archived type inventory."""
import hashlib
import json
import os
from pathlib import Path
import unittest

try:
    from . import cuphead_player_support_layout as managers
except ImportError:
    import cuphead_player_support_layout as managers


def result():
    return dict(fields={},object_sizes={managers.PARENT:48},
                inherited_prefixes={},reference_slot_shapes={})


def shape(name):
    return {"player_state":(4,4,None,None),"Trilean2":(8,4,None,None),
            "UnityEngine.Rect":(16,4,None,None)}[name]


class PlayerSupportLayoutTests(unittest.TestCase):
    def test_rect_type_mismatch_cannot_publish_partial_slots(self):
        layout=result()
        with self.assertRaisesRegex(ValueError,"changed_special_field"):
            managers.append_fields(layout,managers.CAMERA,[("a","rect",bytes.fromhex("061180fc"))],
                                   lambda c:c,shape)
        self.assertFalse(layout["fields"])

    def test_archive_append_preserves_inherited_prefix(self):
        folder=os.getenv("CUPHEAD_PRIVATE_AUDIT")
        if not folder or not (Path(folder)/"types.json").is_file():
            self.skipTest("private archived type index unavailable")
        z=json.loads((Path(folder)/"types.json").read_text())["classes"]
        types={c["metadata_token"]:c for c in z if c.get("assembly")==managers.GAME}
        for token,count,size in ((managers.STATS,34,188),(managers.CAMERA,1,64)):
            with self.subTest(token=token):
                members=[(f["metadata_token"],f["name"],bytes.fromhex(f["signature_hex"]))
                         for f in types[token]["field_metadata"] if not f["static"]]
                layout=result()
                self.assertEqual(managers.append_fields(layout,token,members,lambda c:c,shape),size)
                self.assertEqual((len(layout["fields"]),layout["inherited_prefixes"][token]),
                                 (count,managers.PARENT))
                self.assertEqual(layout["object_sizes"][managers.PARENT],48)
                self.assertNotIn("authoritative_component",layout)
                if token==managers.CAMERA:
                    self.assertFalse(layout["reference_slot_shapes"])

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),"set linked original DLL")
    def test_linked_dll_manager_enrollments(self):
        path=Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"])
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        for token,size,count in ((managers.STATS,188,46),(managers.CAMERA,64,13)):
            with self.subTest(token=token):
                r=managers.private_player_support_layout(path,digest,token)
                cap=r["authoritative_component"]
                self.assertEqual((cap["typedef_token"],cap["instance_payload_bytes"],cap["assembly_sha256"]),
                                 (int(token,16),size,digest))
                self.assertEqual(len(r["fields"]),count)
                self.assertFalse(r["covers_runtime_instantiation"])
