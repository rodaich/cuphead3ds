from pathlib import Path
import os
import unittest

from tools.cuphead_builder import cuphead_boot_manager_instances as m
from tools.cuphead_builder.cuphead_arm11_aot import read_methods


class BootManagerInstancesTests(unittest.TestCase):
    def setUp(self):
        root=os.environ.get("CUPHEAD_PRIVATE_AUDIT")
        if not root:
            self.skipTest("requires the authorized original managed audit")
        folder=Path(root)
        path=next(p for p in (folder/"CUPHEAD-MANAGED-METHODS.jsonl",folder/"methods.jsonl") if p.is_file())
        self.methods=read_methods(path,m.GAME)

    def test_exact_archive_and_refuse_changed_scope(self):
        m.verify_archive(self.methods)
        invalid=dict(self.methods)
        token=0x06003ad6
        invalid[token]=dict(invalid[token],declaring_type_token="0x020009c8")
        with self.assertRaisesRegex(ValueError,"original_manager_singletons_unverified"):
            m.emit(invalid)

    def test_original_getters_allocate_real_managed_objects_on_arm11(self):
        compiler=os.environ.get("ARM11_CC")
        if not compiler:
            self.skipTest("requires the ARM11 compiler")
        m.verify_arm11(m.emit(self.methods),compiler)
