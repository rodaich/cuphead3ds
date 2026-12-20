import os
import unittest

from . import cuphead_scene_name_load_arm as arm


class SceneNameLoadTests(unittest.TestCase):
    def test_enum_is_unsigned_sorted_and_aliases_refused(self):
        self.assertEqual(arm.normalized_scenes(((0xffffffff,(65,)),(4,(97,)))),((4,(97,)),(0xffffffff,(65,))))
        for rows in (((4,(65,)),(4,(97,))),((4,(65,)),(8,(65,))),((4,(0,)),)):
            with self.subTest(rows=rows), self.assertRaisesRegex(ValueError,"scene_name_load_unverified"):
                arm.normalized_scenes(rows)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_exact_utf16_with_case_and_noninterned_identity(self):
        source=arm.emit(((0x80000001,(65,)),(5,(97,)),(8,(65,65))))
        arm.verify_arm11(source,os.environ["ARM11_CC"])
