"""Original startup query proof checks. No scene result is generated."""
import copy
import os
from pathlib import Path
import unittest

try:
    from . import cuphead_player_find_binding as bind
except ImportError:
    import cuphead_player_find_binding as bind


class PlayerFindBindingTests(unittest.TestCase):
    def test_requires_fresh_source(self):
        with self.assertRaisesRegex(bind.PlayerFindProofError,"fresh_canonical"):
            bind.prove_player_find_binding("/unused",Path("/missing"))

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT"),"set CUPHEAD_PRIVATE_AUDIT")
    def test_actual_original_shapes_and_branch_targets(self):
        folder=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])
        log=folder/"CUPHEAD-MANAGED-METHODS.jsonl"
        if not log.is_file():
            log=folder/"methods.jsonl"
        game=bind.aot.read_methods(log,bind.GAME)
        core=bind.aot.read_methods(log,bind.CORE)
        raw=[game[bind.ROOT]["instructions"],core[bind.WRAPPER]["instructions"],core[bind.CONVERT]["instructions"]]
        bind.check_shapes(*raw)
        changed=copy.deepcopy(raw)
        changed[2][29]["operand"]=changed[2][30]["offset"]
        with self.assertRaisesRegex(bind.PlayerFindProofError,"array_conversion_changed"):
            bind.check_shapes(*changed)
        changed=copy.deepcopy(raw)
        changed[0][10]["opcode"]="ldelem.i4"
        with self.assertRaisesRegex(bind.PlayerFindProofError,"array_consumer_changed"):
            bind.check_shapes(*changed)

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires original raw DLL and fresh canonical audit")
    def test_exact_original_raw_binding(self):
        out=bind.prove_player_find_binding(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"],
                                           os.environ["CUPHEAD_PRIVATE_AUDIT"])
        self.assertTrue(out["original_find_player_controllers_verified"])
        self.assertFalse(out["opaque_world_query_bound"])

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires original raw DLL and fresh canonical audit")
    def test_original_startup_packed_boolean_property(self):
        out=bind.prove_player_find_binding(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"],
                                           os.environ["CUPHEAD_PRIVATE_AUDIT"],verify_arrays=True)
        self.assertEqual(out["chalice_accessors"],{"field":0x1c11,"getter":0x0600129d,"setter":0x0600129e})
        self.assertEqual(out["multiplayer_read"],{"offset":0x4b79d,"field":0x040048c2,"solo_branch":0x4b8b1})
        self.assertEqual(out["random_range"],{"offset":0x7dd74,"member":0x0a000172})
        self.assertEqual(out["factory_retro_cast"],{"offset":0x211cc4,"type":0x02000251})
        self.assertEqual(out["factory_instantiate"],{0x211c9a:(0x282,0x02000a1d),
                                                    0x211cb4:(0x283,0x02000a99),0x211cce:(0x284,0x020009dd)})
        self.assertEqual(out["level_current"],{"getter":0x06001269,"setter":0x0600126a,"field":0x04001bda})
        self.assertEqual(out["factory_spawn_position"]["offset"],0x211ce5)
        self.assertEqual(out["factory_levelinit"]["targets"][0x02000a1d],0x06003d63)
        self.assertFalse(out["covers_runtime_instantiation"])
