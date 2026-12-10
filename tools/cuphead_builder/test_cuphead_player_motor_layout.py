"""Validate exact engine-gated motor payload shapes without a fixture enrollment."""
import copy
import hashlib
import json
import os
from pathlib import Path
import unittest

try:
    from . import cuphead_player_motor_layout as motor
except ImportError:
    import cuphead_player_motor_layout as motor


def checked_shapes(name):
    if name in ("Trilean2","UnityEngine.Vector2"):
        return 8,4,None,None
    if name.endswith("[]"):
        return 4,4,"0x01000040","mapped_szarray"
    if name=="List<CollisionChild>":
        return 4,4,"0x02000b23","closed_list_ref"
    return 4,4,None,None


class PlayerMotorLayoutTests(unittest.TestCase):
    def test_named_shape_changed_is_rejected_without_widening(self):
        rows=[("0x02000a1f","LevelPlayerMotor",
               [("t", "hitBuffer", b"\x06\x1c")])]
        with self.assertRaisesRegex(ValueError,"changed_named_slot"):
            motor.assemble(rows,lambda c:c,lambda c:None,checked_shapes)

    def test_archive_uses_exact_value_and_reference_shapes(self):
        folder=os.getenv("CUPHEAD_PRIVATE_AUDIT")
        if not folder or not (Path(folder)/"types.json").is_file():
            self.skipTest("private archived type index unavailable")
        archive=json.loads((Path(folder)/"types.json").read_text())
        types={c["metadata_token"]:c for c in archive["classes"] if c.get("assembly")==motor.GAME}
        chain=[]
        for rid,name in motor.CHAIN:
            token=f"0x{0x02000000+rid:08x}"
            self.assertEqual(types[token]["full_name"],name)
            chain.append((token,name,[(f["metadata_token"],f["name"],bytes.fromhex(f["signature_hex"]))
                                     for f in types[token]["field_metadata"] if not f["static"]]))
        r=motor.assemble(chain,lambda c:c,lambda c:self.assertEqual(c,0x0fc4),checked_shapes)
        self.assertEqual(len(r["fields"]),58)
        self.assertEqual(r["object_sizes"][motor.MOTOR],220)
        for name,kind in (("collisionChildren","closed_list_ref"),("hitBuffer","mapped_szarray")):
            token=next(k for k,v in r["fields"].items() if v["symbol"].endswith("::"+name))
            self.assertEqual(r["reference_slot_shapes"][token]["shape"],kind)
        self.assertNotIn("authoritative_component",r)
        broken=copy.deepcopy(chain)
        broken[-1][2][:]=[v for v in broken[-1][2] if v[1]!="lastPosition"]
        with self.assertRaisesRegex(ValueError,"missing_named_slot"):
            motor.assemble(broken,lambda c:c,lambda c:None,checked_shapes)

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),"set linked original DLL")
    def test_original_motor_payload_and_hit_buffer(self):
        path=Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"])
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        r=motor.private_player_motor_layout(path,digest)
        cap=r["authoritative_component"]
        self.assertEqual((cap["typedef_token"],cap["assembly_sha256"]),(0x02000a1f,digest))
        self.assertEqual(cap["instance_payload_bytes"],220)
        hit=r["hit_buffer_abi"]
        self.assertEqual((hit["stride"],hit["reference_offset"],hit["length"]),(36,32,25))
        self.assertFalse(r["covers_runtime_instantiation"])
