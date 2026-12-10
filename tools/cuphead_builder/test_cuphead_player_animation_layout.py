"""Protect the animation payload spans without executing original scripts."""
import hashlib
import json
import os
from pathlib import Path
import unittest

try:
    from . import cuphead_player_animation_layout as anim, cuphead_player_motor_layout as motor
except ImportError:
    import cuphead_player_animation_layout as anim
    import cuphead_player_motor_layout as motor


def shape(name):
    if name in ("Trilean2","UnityEngine.Vector2"):
        return 8,4,None,None
    if name=="UnityEngine.Vector3[]":
        return 4,4,"0x01000008","szarray"
    return 4,4,None,None


class PlayerAnimationLayoutTests(unittest.TestCase):
    def test_unsafe_special_is_rejected_without_publishing_slots(self):
        result={k:{} for k in ("fields","object_sizes","reference_slot_shapes","inherited_prefixes")}
        result["object_sizes"][anim.PARENT]=4
        with self.assertRaisesRegex(ValueError,"changed_special_field"):
            anim.append_fields(result,[("a","paladinShadowScale",bytes.fromhex("061d120d"))],
                               lambda c:c,shape)
        self.assertEqual(result["object_sizes"],{anim.PARENT:4})
        self.assertFalse(result["fields"])

    def test_original_archive_append_preserves_common_prefix(self):
        folder=os.getenv("CUPHEAD_PRIVATE_AUDIT")
        if not folder or not (Path(folder)/"types.json").is_file():
            self.skipTest("private archived type index unavailable")
        z=json.loads((Path(folder)/"types.json").read_text())["classes"]
        types={c["metadata_token"]:c for c in z if c.get("assembly")==anim.GAME}

        def members(token):
            return [(f["metadata_token"],f["name"],bytes.fromhex(f["signature_hex"]))
                    for f in types[token]["field_metadata"] if not f["static"]]

        chain=[(f"0x{0x02000000+rid:08x}",name,members(f"0x{0x02000000+rid:08x}"))
               for rid,name in motor.CHAIN]
        result=motor.assemble(chain,lambda c:c,lambda c:self.assertEqual(c,0xfc4),shape)
        before=dict(result["fields"])
        self.assertEqual(result["object_sizes"][anim.PARENT],52)
        self.assertEqual(anim.append_fields(result,members(anim.ANIMATION),lambda c:c,shape),268)
        self.assertEqual(result["inherited_prefixes"][anim.ANIMATION],anim.PARENT)
        self.assertEqual(len(result["fields"])-len(before),58)
        self.assertTrue(all(result["fields"][f]==v for f,v in before.items()))
        self.assertNotIn("authoritative_component",result)

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),"set linked original DLL")
    def test_linked_original_animation_enrollment(self):
        path=Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"])
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        result=anim.private_player_animation_layout(path,digest)
        row=result["authoritative_component"]
        self.assertEqual((row["typedef_token"],row["instance_payload_bytes"],row["assembly_sha256"]),
                         (0x02000a11,268,digest))
        self.assertEqual(len(result["fields"]),71)
        self.assertEqual(result["vector3_array_storage"]["stride"],12)
        self.assertFalse(result["covers_runtime_instantiation"])
