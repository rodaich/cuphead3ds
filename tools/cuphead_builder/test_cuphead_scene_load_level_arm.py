import os
import unittest

from . import cuphead_scene_load_level_arm as lowering


class SceneLoadLevelArmTests(unittest.TestCase):
    def test_rejects_changed_call_order_argument_and_unverified_call(self):
        for index,replacement in ((1,("call",0x06004424)),(4,("ldarg.0",None)),
                                  (7,("ldc.i4.0",None)),(8,("call",0x060012c4))):
            with self.subTest(index=index):
                changed=list(lowering.SHAPE)
                changed[index]=replacement
                with self.assertRaisesRegex(ValueError,"original_scene_load_level_unverified"):
                    lowering.emit(tuple(changed))

    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_typed_handoff_runs_in_arm11_without_scene_provider(self):
        lowering.verify_arm11(lowering.emit(lowering.SHAPE),os.environ["ARM11_CC"])
