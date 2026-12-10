import copy
import os
from pathlib import Path
import unittest

from tools.cuphead_builder import cuphead_stats_level_events_proof as p
from tools.cuphead_builder.cuphead_arm11_aot import read_methods
from tools.cuphead_builder.cuphead_collision_layout import Metadata
from tools.cuphead_builder.test_cuphead_player_camera_levelinit import audit


class StatsLevelEventsProofTests(unittest.TestCase):
    @unittest.skipUnless(audit(),"requires authorized original method audit")
    def test_archived_original_attachment_cleanup_and_signed_scope(self):
        methods=read_methods(audit(),p.GAME)
        self.assertTrue(p.prove_archive(methods))
        altered=dict(methods)
        key=0x06000000|p.STATS_INIT
        changed=copy.deepcopy(methods[key])
        changed["instructions"][3]["operand"]["scope_assembly"]="Other"
        altered[key]=changed
        with self.assertRaisesRegex(p.StatsLevelEventsError,"stats_level_event_action_scope"):
            p.prove_archive(altered)
        changed=copy.deepcopy(methods[key])
        changed["instructions"][2]["operand"]["rid"]=p.STATS_DESTROY
        altered[key]=changed
        with self.assertRaisesRegex(p.StatsLevelEventsError,"stats_level_event_operand_changed"):
            p.prove_archive(altered)

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and audit(),
                         "requires linked original assemblies")
    def test_linked_original_action_and_two_interlocked_level_event_slots(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            proof=p.prove(md,read_methods(audit(),p.GAME))
        finally:
            md.close()
        self.assertEqual(proof["verified_closed_action_subscriptions"],2)
        self.assertEqual(proof["verified_symmetric_cleanup"],2)
        self.assertFalse(proof["covers_levelinit_execution"])
