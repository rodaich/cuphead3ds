import os
import unittest

from . import cuphead_scene_loader_awake_arm as awake
from . import cuphead_scene_loader_prefab_arm as prefab
from .test_cuphead_scene_loader_prefab_arm import CANVAS, COMPONENTS, ROWS


class SceneLoaderAwakeTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("ARM11_CC"), "needs ARM11 compiler")
    def test_awake_order_through_original_managed_import(self):
        source = prefab.emit((ROWS, 4, COMPONENTS, CANVAS, [], 1, (), (), (), (), ()))
        awake.verify_arm11(source, "test", os.environ["ARM11_CC"])
