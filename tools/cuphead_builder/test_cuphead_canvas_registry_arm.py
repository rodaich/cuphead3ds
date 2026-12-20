import os
import unittest

from . import cuphead_canvas_registry_arm as registry


class CanvasRegistryTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_ordered_registration_duplicate_busy_and_generation(self):
        source=registry.emit((0x02a0004e,24,"test {0}"))
        registry.verify_arm11(source,os.environ["ARM11_CC"])
