from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from . import cuphead_boot_core_awake_observation as probe


class CoreAwakeObservationTests(unittest.TestCase):
    def test_authenticates_only_a_complete_five_receiver_slice(self):
        with TemporaryDirectory() as temp:
            root=Path(temp)
            receipt=root/probe.LEAF
            identity=root/"identity.private.txt"
            identity.write_text("prepatch_managed_sha256="+probe.GAME_SHA+
                "\nloaded_engine_sha256="+"a"*64+"\nmanager_complete=false\n",encoding="ascii")
            self.assertEqual(probe.classify(root),"not_observed")
            entered=receipt.with_name(receipt.name+".entered")
            entered.touch()
            self.assertEqual(probe.classify(root),"refused")
            for bad in ("13253","1234","12346","12345 trailing"):
                receipt.write_text("cuphead-boot-core-awake-slice-v1 "+bad+"\nend\n",encoding="ascii")
                self.assertEqual(probe.classify(root),"refused")
            receipt.write_text("cuphead-boot-core-awake-slice-v1 34215\nend\n",encoding="ascii")
            self.assertEqual(probe.observed(root),(3,4,2,1,5))
            self.assertEqual(probe.classify(root),"observed_slice")
            duplicate=receipt.with_name(receipt.name+".duplicate")
            duplicate.touch()
            self.assertEqual(probe.classify(root),"refused")
            duplicate.unlink()
            identity.write_text("prepatch_managed_sha256="+"b"*64+
                "\nloaded_engine_sha256="+"a"*64+"\nmanager_complete=true\n",encoding="ascii")
            self.assertEqual(probe.classify(root),"refused")
