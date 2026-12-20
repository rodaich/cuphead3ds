import os
import unittest

from . import cuphead_scene_loader_alpha_arm as alpha


class SceneLoaderAlphaTests(unittest.TestCase):
    def test_invalid_inline_color_range_refused(self):
        with self.assertRaisesRegex(ValueError,"original_scene_loader_alpha_unverified"):
            alpha.emit((16,0,alpha.UI_NATIVE_BASE+7,20,8))

    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_binary32_words_and_dirty_call_order(self):
        alpha.verify_words(alpha.emit((16,4,alpha.UI_NATIVE_BASE+7,32,8)),os.environ["ARM11_CC"])
