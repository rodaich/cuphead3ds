"""Proof of base-prefix rules using synthetic metadata only."""
import unittest
try:
    from .cuphead_playerinput_layout import (allocate_prefixes, field_shape,
                                             PlayerInputLayoutError, BASE, PLAYER, CAMERA)
except ImportError:
    from cuphead_playerinput_layout import (allocate_prefixes, field_shape,
                                            PlayerInputLayoutError, BASE, PLAYER, CAMERA)


def resolve(coded):
    return {13:"0x01000003",225:"0x01000038"}[coded]


class PlayerInputLayoutTests(unittest.TestCase):
    def test_scope_and_prefix(self):
        plan = allocate_prefixes([
            (BASE,"AbstractMonoBehaviour",[
                ("0x04001601","small",bytes.fromhex("0602")),
                ("0x04001602","engineRef",bytes.fromhex("06120d")),
            ]),
            (PLAYER,"PlayerInput",[
                ("0x040048b9","actions",bytes.fromhex("061280e1")),
                (CAMERA,"cameraTransform",bytes.fromhex("06120d")),
            ]),
        ],resolve)
        self.assertEqual(plan["inherited_prefixes"],{PLAYER:BASE})
        self.assertEqual(plan["object_sizes"],{BASE:8,PLAYER:16})
        self.assertEqual(plan["fields"]["0x04001602"]["offset"],4)
        self.assertEqual(plan["fields"][CAMERA]["offset"],12)
        self.assertEqual(plan["reference_slot_shapes"][CAMERA],
                         {"shape":"class","raw_type_token":"0x01000003","width":4})

    def test_unsupported_values_scopes_and_noncanonical_references_fail_closed(self):
        for raw in ("06110d","0615120d010c","061280","0612800d","061207","060200"):
            with self.subTest(raw=raw), self.assertRaises(PlayerInputLayoutError):
                field_shape(bytes.fromhex(raw),resolve)
        calls=[]
        self.assertEqual(field_shape(bytes.fromhex("061d120d"),lambda n:calls.append(n)),
                         (4,4,None,"szarray"))
        self.assertEqual(calls,[13])

    def test_duplicate_instance_fields_rejected(self):
        with self.assertRaisesRegex(PlayerInputLayoutError,"duplicate_field"):
            allocate_prefixes([
                (BASE,"AbstractMonoBehaviour", [("same","one",b"\x06\x02")]),
                (PLAYER,"PlayerInput",[("same","two",b"\x06\x02")]),
            ],resolve)


if __name__=="__main__":
    unittest.main()
