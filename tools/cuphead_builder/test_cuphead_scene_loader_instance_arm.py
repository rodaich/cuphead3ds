import os
import unittest

from . import cuphead_scene_loader_instance_arm as arm


class SceneLoaderInstanceTests(unittest.TestCase):
    def test_non_ascii_resource_key_is_rejected(self):
        with self.assertRaisesRegex(ValueError,"scene_loader_instance_unverified"):
            arm.emit("prefab/ç")

    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_clone_and_cache_invalidation_on_arm11(self):
        arm.verify_arm11(arm.emit("test/native_loader"),os.environ["ARM11_CC"])
