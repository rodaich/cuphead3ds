import os
import unittest

from . import cuphead_scene_loader_dirty_arm as dirty
from .cuphead_scene_loader_alpha_arm import UI_NATIVE_BASE


class SceneLoaderDirtyTests(unittest.TestCase):
    def test_reject_callback_alias_with_dirty_byte(self):
        with self.assertRaisesRegex(ValueError,"original_scene_loader_alpha_unverified"):
            dirty.emit((UI_NATIVE_BASE+1,20,9,8))

    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_inactive_and_active_original_dirty_paths(self):
        dirty.verify_arm11(dirty.emit((UI_NATIVE_BASE+1,20,1,8)),os.environ["ARM11_CC"])
