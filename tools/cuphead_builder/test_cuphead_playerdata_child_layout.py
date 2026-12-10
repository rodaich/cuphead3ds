"""Validate PlayerData child ARM32 layouts without accessing save files."""
import os
from pathlib import Path
import unittest

try:
    from . import cuphead_playerdata_child_layout as child
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_playerdata_child_layout as child
    from cuphead_collision_layout import Metadata


class ChildLayoutTests(unittest.TestCase):
    def test_class_reference_slots_and_abi_alignment(self):
        rows = [("0x04001830","dummy",bytes.fromhex("0608")),
                ("0x04001831","playerOne",bytes.fromhex("0612906c")),
                ("0x04001832","playerTwo",bytes.fromhex("0612906c"))]
        size, fields, refs = child.payload(0x41a, rows, self.fail)
        self.assertEqual(size,12)
        self.assertEqual([f["offset"] for f in fields.values()], [0,4,8])
        self.assertEqual(refs,{"0x04001831":"0x0200041b","0x04001832":"0x0200041b"})
        rows[2] = (rows[2][0],rows[2][1],bytes.fromhex("0612906d"))
        with self.assertRaisesRegex(child.ChildLayoutError,"field_order_changed"):
            child.payload(0x41a, rows, self.fail)

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "needs untouched linked original assemblies")
    def test_raw_child_types_and_constructor_ownership(self):
        md = Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            proof = child.prove_playerdata_child_layouts(md,md.game.net.mdtables)
        finally:
            md.close()
        self.assertEqual(proof["object_sizes"],
                         {"0x0200040e":8,"0x0200040f":20,"0x0200041a":12,"0x0200041b":8})
        self.assertEqual(len(proof["reference_slots"]),4)
        self.assertEqual(len(proof["fields"]),15)


if __name__=="__main__":
    unittest.main()
