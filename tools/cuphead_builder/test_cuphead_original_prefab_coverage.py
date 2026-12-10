"""Check partition and privacy of the original-plan inventory."""
import contextlib
import io
import unittest

try:
    from . import cuphead_original_prefab_coverage as coverage
    from .cuphead_player_template import plan_private_player_template
    from .test_player_template import fixture
    from .test_cuphead_original_player_prefab_registry import proof, DIGEST
except ImportError:
    import cuphead_original_prefab_coverage as coverage
    from cuphead_player_template import plan_private_player_template
    from test_player_template import fixture
    from test_cuphead_original_player_prefab_registry import proof, DIGEST


class OriginalPrefabCoverageTests(unittest.TestCase):
    def setUp(self):
        self.plan=plan_private_player_template(fixture()[0])
        layout=[proof(token,name) for token,name in zip(coverage.registry.IDENTITIES,coverage.registry.NAMES)]
        self.proof=coverage.registry.OriginalPlayerRegistry(DIGEST,*layout)

    def test_eight_exact_managed_proofs_and_explicit_native_sizes(self):
        result=coverage.inventory(self.plan,self.proof,engine_sizes={"GameObject":4,"Transform":8})
        report=result.safe_summary()
        self.assertEqual(report["managed_verified_rows"],8)
        self.assertEqual(report["native_verified_rows"],4)
        self.assertEqual(report["total_rows"],sum(len(o["components"])+1 for o in self.plan["owners"]))
        self.assertEqual(report["total_rows"],sum(report[k] for k in
            ("managed_verified_rows","native_verified_rows","missing_managed_rows","missing_native_rows")))
        self.assertFalse(report["covers_runtime_instantiation"])
        self.assertNotIn("PlayerStatsManager",repr(result)+str(report))
        self.assertNotIn(("Assembly-CSharp.dll","","PlayerStatsManager"),[k for k,_ in result.missing_managed])

    def test_spoofed_scope_does_not_get_credit(self):
        root=self.plan["owners"][0]
        target=next(c for c in root["components"] if c.get("script") and c["script"][2]=="PlayerInput")
        target["script"]=("AnotherAssembly",*target["script"][1:])
        result=coverage.inventory(self.plan,self.proof)
        self.assertEqual(result.managed_verified_rows,7)
        self.assertEqual(result.native_verified_rows,0)
        self.assertIn(("AnotherAssembly","","PlayerInput"),[k for k,_ in result.missing_managed])
        self.assertNotIn("AnotherAssembly",repr(result)+str(result.safe_summary()))

    def test_missing_inputs_print_only_fixed_status(self):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(coverage.main(["/not/real/private-plan","/not/real/index","/not/real/dll"]),1)
        self.assertEqual(out.getvalue(),'{"status":"original_prefab_abi_inventory_unverified"}\n')

    def test_arm11_failure_prints_only_fixed_stage_labels(self):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(coverage.main(["/private/sensitive-plan","/private/index",
                                           "/private/dll","--verify-scalar-arm11","unavailable"]),1)
        self.assertEqual(out.getvalue(),
                         '{"status":"original_prefab_abi_inventory_unverified","stage":"input"}\n')
