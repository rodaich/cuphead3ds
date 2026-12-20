import os
import unittest

from . import cuphead_start_fx_resources_arm as arm


class OpeningResourcesTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_support_material_reuse_and_original_disable_order(self):
        compiler=os.environ["ARM11_CC"]
        arm.verify_arm11(arm.emit(),arm.init._source(),compiler)
        arm.init.verify_arm11(arm.init._source(),compiler)


    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_blur_has_separate_fields_and_disable_callback(self):
        arm.verify_arm11(arm.emit(),arm.init._source(),os.environ["ARM11_CC"],blur=True)
