import os
import unittest

from . import cuphead_scene_loader_static_arm as loader


class SceneLoaderStaticTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_arm11_class_init_defaults_oom_and_generation(self):
        source=loader.emit((6,(6,1,1,0x3ecccccd,0x3ecccccd)))
        loader.verify_arm11(source,os.environ["ARM11_CC"])
