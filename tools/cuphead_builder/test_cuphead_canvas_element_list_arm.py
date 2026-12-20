import os
import unittest

from . import cuphead_canvas_element_list_arm as arm
from . import cuphead_canvas_registry_arm as registry


class CanvasElementListTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_mono_growth_and_canvas_integration(self):
        compiler=os.environ["ARM11_CC"]
        proof=(0x02a0004e,32,"test {0}")
        source=arm.emit(proof)
        arm.verify_arm11(source,compiler)
        registry.verify_arm11(registry.emit(proof),compiler,list_source=source)
