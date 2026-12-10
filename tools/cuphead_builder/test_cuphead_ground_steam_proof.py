"""Original guarded Steam boundary tests: no network, initialization or gameplay."""
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

try:
    from . import cuphead_ground_steam_proof as steam
    from .cuphead_transform_list_proof import check_opcodes, TransformListProofError
except ImportError:
    import cuphead_ground_steam_proof as steam
    from cuphead_transform_list_proof import check_opcodes, TransformListProofError


class GroundSteamProofTests(unittest.TestCase):
    def test_refuses_missing_canonical_audit(self):
        with self.assertRaisesRegex(steam.GroundSteamProofError,"needs_canonical"):
            steam.prove_ground_steam_guard("/unused","/missing")

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT"),"set CUPHEAD_PRIVATE_AUDIT")
    def test_exact_original_archive_guard_and_lazy_side_effect_order(self):
        folder=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])
        log=folder/"CUPHEAD-MANAGED-METHODS.jsonl"
        if not log.is_file():
            log=folder/"methods.jsonl"
        methods=steam.aot.read_methods(log,steam.GAME)
        def raw(token):
            code=[]
            for row in methods[token]["instructions"]:
                arg=row["operand"]
                if isinstance(arg,dict):
                    kind={"Field":4,"MethodDef":6,"MemberRef":10,"MethodSpec":43}.get(arg.get("table"))
                    arg=NS(value=kind<<24|arg["rid"]) if kind is not None else None
                code.append(NS(opcode=NS(name=row["opcode"]),offset=row["offset"],operand=arg))
            return code
        override=raw(0x06003ac9)
        check_opcodes(override,steam.GUARD_OPS,steam.GUARD_EDGES,{1:3})
        check_opcodes(raw(0x06004ecd),steam.INITIALIZED_OPS,steam.INITIALIZED_EDGES)
        check_opcodes(raw(0x06004ecc),steam.STEAM_INSTANCE_OPS,{0:0x040051fa,5:0x0a00042e,6:0x2b00027d},{2:7})
        check_opcodes(raw(0x06003ad6),steam.ONLINE_INSTANCE_OPS,
                      {0:0x0400429f,2:0x06003ad5,3:0x0400429f,4:0x0400429f},{1:4})
        check_opcodes(raw(0x06003ad9),"ldarg.0 newobj call ldarg.0 call callvirt ret",
                      {1:0x06003ab0,2:0x06003ad8,4:0x06003ad7,5:0x06003a97})
        override[1].operand=override[2].offset
        with self.assertRaisesRegex(TransformListProofError,"wrong_original_branch"):
            check_opcodes(override,steam.GUARD_OPS,steam.GUARD_EDGES,{1:3})

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires original source and fresh canonical audit")
    def test_bound_raw_source_guard(self):
        result=steam.prove_ground_steam_guard(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"],
                                             os.environ["CUPHEAD_PRIVATE_AUDIT"])
        self.assertTrue(result["original_steam_float_guard_authenticated"])
        self.assertTrue(result["false_branch_returns_after_lazy_guard"])
        self.assertFalse(result["true_branch_stats_service_bound"])
        self.assertFalse(result["runtime_offline_state_proven"])
