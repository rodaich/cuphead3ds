import os
from pathlib import Path
import unittest

from tools.cuphead_builder import cuphead_boot_manager_instances as managers
from tools.cuphead_builder import cuphead_boot_plm as plm
from tools.cuphead_builder.cuphead_arm11_aot import read_methods


class BootPlmTests(unittest.TestCase):
    def test_exact_plm_init_and_four_original_subscriptions(self):
        root=os.environ.get("CUPHEAD_PRIVATE_AUDIT")
        if not root:
            self.skipTest("requires authorized audit")
        path=Path(root)
        game=read_methods(next(p for p in (path/"CUPHEAD-MANAGED-METHODS.jsonl",path/"methods.jsonl") if p.is_file()),plm.GAME)
        source=managers.emit(game)+plm.emit(game)
        changed=dict(game)
        changed[0x06004338]=dict(changed[0x06004338],signature_hex="000001")
        with self.assertRaises(ValueError):
            plm.emit(changed)
        compiler=os.environ.get("ARM11_CC")
        if compiler:
            plm.verify_arm11(source,compiler)
