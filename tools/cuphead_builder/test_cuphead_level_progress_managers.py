"""Scope and layout tests for the original progression manager storage."""
import os
from pathlib import Path
import unittest

try:
    from . import cuphead_level_progress_managers as p
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_level_progress_managers as p
    from cuphead_collision_layout import Metadata


class ProgressManagerTests(unittest.TestCase):
    def test_map_uses_distinct_class_list_reference(self):
        rows = [(0x1821,"currentMap",bytes.fromhex("06118be0")),
                (0x1822,"mapData",bytes.fromhex("0615120501129054"))]
        seen=[]
        width,_,refs=p.pack(0x417,rows,lambda ref,arg:seen.append((ref,arg)),
                            lambda:seen.append("scenes"))
        self.assertEqual(width,8)
        self.assertEqual(seen,["scenes",(1,0x415)])
        self.assertEqual(refs["0x04001822"]["element"],"0x02000415")
        rows.reverse()
        with self.assertRaisesRegex(p.ProgressManagerError,"field_order_changed"):
            p.pack(0x417,rows,self.fail,self.fail)

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),"needs linked original")
    def test_raw_original_manager_layouts_and_typed_lists(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            result=p.prove_managers(md,md.game.net.mdtables)
        finally:
            md.close()
        self.assertEqual(result["object_sizes"],{"0x02000412":16,"0x02000417":8,"0x02000418":8})
        self.assertEqual(len(result["fields"]),8)
        self.assertEqual(len(result["closed_list_slots"]),4)
