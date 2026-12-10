"""Source registry composition tests; synthetic records are never exported."""
from hashlib import sha256
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, sentinel

try:
    from . import cuphead_original_player_prefab_registry as reg
    from .cuphead_player_template import plan_private_player_template
    from .cuphead_original_prefab_coverage import inventory
    from .cuphead_prefab_scalar_source import bind_scalar_rows
    from .test_player_template import fixture
except ImportError:
    import cuphead_original_player_prefab_registry as reg
    from cuphead_player_template import plan_private_player_template
    from cuphead_original_prefab_coverage import inventory
    from cuphead_prefab_scalar_source import bind_scalar_rows
    from test_player_template import fixture


DIGEST = "ab" * 32
BASE = "0x0200035c"


def proof(token, name):
    cap = dict(assembly=reg.ASSEMBLY, assembly_sha256=DIGEST,
               abi="cuphead-arm32-source-component-v1",
               inherits_verified_engine_monobehaviour=True, typedef_token=int(token,16),
               namespace="", **{"class": name}, instance_payload_bytes=8)
    return dict(assembly=reg.ASSEMBLY, assembly_sha256=DIGEST, engine_root_payload_prefix=0,
                covers_runtime_instantiation=False, ref_types={token: name},
                object_sizes={BASE: 4, token: 8}, inherited_prefixes={token: BASE},
                fields={}, reference_slot_shapes={}, abi=reg.INPUT_ABI,
                authoritative_component=cap)


def include_nested(plan):
    """Extend the synthetic plan's child with two scoped nested components."""
    child = plan["owners"][1]
    for n, name in enumerate(reg.NAMES[-2:]):
        child["components"].append(dict(
            identity=("resources.assets", 800+n, "MonoBehaviour"),
            ordinal=len(child["components"]),
            script=(reg.ASSEMBLY, "", name, ("sharedassets12.assets", 900+n, "MonoScript")),
            metadata_status="script_generated", enabled=1,
        ))
    return plan


class LinkedOriginalRegistryTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"), "requires linked original DLLs")
    def test_combine_the_ten_original_components(self):
        path = Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"])
        registry = reg.compose_player_registry(path,sha256(path.read_bytes()).hexdigest())
        self.assertEqual((len(registry.layouts), len(registry.capabilities)), (10, 9))
        self.assertEqual(registry.camera["object_sizes"][reg.CAMERA], 64)
        self.assertEqual(registry.stats["object_sizes"][reg.STATS], 188)
        self.assertEqual(registry.recolor["object_sizes"][reg.RECOLOR], 4)
        self.assertEqual(registry.shadow["object_sizes"][reg.SHADOW], 76)
        for layout, token, name in zip(registry.layouts,
                                       reg.IDENTITIES,reg.NAMES):
            self.assertEqual(layout["ref_types"][token],name)

class OriginalPlayerRegistryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dll = Path(temp.name) / reg.ASSEMBLY
        self.dll.touch()
        self.metadata = self.mock("Metadata").return_value
        self.proofs = [proof(token,name) for token,name in zip(reg.IDENTITIES,reg.NAMES)]
        self.layout_fn = [self.mock(api,return_value=row) for api,row in
                          zip(("controller_layout","motor_layout","input_layout","animation_layout"),self.proofs)]
        by_token = lambda _md,_digest,which: self.proofs[reg.IDENTITIES.index(which)]
        self.extension_proofs={key:proof(key,reg.NESTED_CONFIG[key][0]) for key in reg.EXTENSION_CTORS}
        self.plan=include_nested(plan_private_player_template(fixture()[0]))
        self.manager_layout = self.mock("manager_layout", side_effect=by_token)
        self.support_layout = self.mock("support_layout", side_effect=by_token)
        self.nested_layout = self.mock("nested_layout", side_effect=lambda md,dgst,key:
                                       self.extension_proofs[key] if key in self.extension_proofs
                                       else by_token(md,dgst,key))

    def mock(self, name, **kwargs):
        p = patch.object(reg,name,**kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def add_extension(self,key,*,assembly=reg.ASSEMBLY,path_id=915):
        components=self.plan["owners"][1]["components"]
        components.append(dict(identity=("resources.assets",path_id,"MonoBehaviour"),
                               ordinal=len(components),metadata_status="script_generated",enabled=1,
                               script=(assembly,"",reg.NESTED_CONFIG[key][0],
                                       ("sharedassets12.assets",950+list(reg.EXTENSION_CTORS).index(key),"MonoScript"))))

    def test_present_authentic_scope_enrolled_once_for_all_ordered_rows(self):
        key=list(reg.EXTENSION_CTORS)[1]
        name=reg.NESTED_CONFIG[key][0]
        self.add_extension(key,path_id=915)
        self.add_extension(key,assembly=reg.ASSEMBLY[:-4],path_id=916)
        self.extension_proofs[key]["fields"]={"field":dict(symbol=name+"::checked",
                                                         signature_hex="0602",offset=4)}
        self.plan["private_strict_scalar_sources"]=[
            dict(identity=("resources.assets",915,"MonoBehaviour"),words={"checked":(1,1)})
        ]
        actual=reg.compose_player_registry(self.dll,DIGEST,plan=self.plan)
        self.assertEqual(tuple(k for k,_,_ in actual.extensions),(key,))
        self.assertEqual(self.nested_layout.call_count,3)
        self.nested_layout.assert_called_with(self.metadata,DIGEST,key)
        self.assertEqual(inventory(self.plan,actual).managed_verified_rows,12)
        self.assertEqual(bind_scalar_rows(self.plan,actual).slots,((int(key,16),8,4,1),))
        self.plan["private_strict_scalar_sources"].clear()
        self.assertEqual(bind_scalar_rows(self.plan,actual).writes,())
        bound=reg.bind_with_original_player_registry(self.plan,self.dll,DIGEST,
                                      engine_sizes={"GameObject":4,"Transform":8,"BoxCollider2D":48})
        self.assertEqual(bound.components.count((1,int(key,16),8)),2)

    def test_absent_or_lookalike_scopes_never_receive_layout(self):
        key=next(iter(reg.EXTENSION_CTORS))
        self.add_extension(key,assembly="OtherGame",path_id=915)
        result=reg.compose_player_registry(self.dll,DIGEST,plan=self.plan)
        self.assertEqual(result.extensions,())
        self.assertEqual(self.nested_layout.call_count,2)
        with self.assertRaisesRegex(reg.PrefabBindingError,"unmapped_managed_type"):
            reg.bind_with_original_player_registry(self.plan,self.dll,DIGEST,
                                      engine_sizes={"GameObject":4,"Transform":8,"BoxCollider2D":48})

    def test_present_extension_metadata_failure_does_not_enroll_partially(self):
        key=next(iter(reg.EXTENSION_CTORS))
        self.add_extension(key)
        old=self.nested_layout.side_effect
        def fail(md,dgst,token):
            if token==key:
                raise ValueError("private-source")
            return old(md,dgst,token)
        self.nested_layout.side_effect=fail
        binder=self.mock("bind_player_prefab")
        with self.assertRaisesRegex(reg.PrefabBindingError,
                                    "^prefab_registry_original_extension_abi_unverified$"):
            reg.bind_with_original_player_registry(self.plan,self.dll,DIGEST,engine_sizes={})
        binder.assert_not_called()

    def test_all_proofs_share_metadata_and_enroll_exact_caps(self):
        binding = self.mock("bind_player_prefab",return_value=sentinel.bound)
        out = reg.bind_with_original_player_registry(self.plan,self.dll,DIGEST,
                                                      engine_sizes=sentinel.engine)
        self.assertIs(out,sentinel.bound)
        binding.assert_called_once_with(self.plan,engine_sizes=sentinel.engine,
            managed_layouts=(self.proofs[2],),assembly_sha256=DIGEST,
            authoritative_components=tuple(p["authoritative_component"] for i,p in enumerate(self.proofs) if i!=2))
        for fn in self.layout_fn:
            fn.assert_called_once_with(self.metadata,DIGEST)
        self.assertEqual([call.args for call in self.manager_layout.call_args_list],
                         [(self.metadata,DIGEST,reg.COLLIDER),(self.metadata,DIGEST,reg.WEAPON)])
        self.assertEqual([call.args for call in self.support_layout.call_args_list],
                         [(self.metadata,DIGEST,reg.CAMERA),(self.metadata,DIGEST,reg.STATS)])
        self.assertEqual([call.args for call in self.nested_layout.call_args_list],
                         [(self.metadata,DIGEST,reg.RECOLOR),(self.metadata,DIGEST,reg.SHADOW)])
        self.metadata.close.assert_called_once_with()

    def test_refuses_disagreeing_shared_prefix(self):
        self.proofs[-1]["object_sizes"][BASE] = 12
        with self.assertRaisesRegex(reg.PrefabBindingError,"conflicting_inheritance"):
            reg.compose_player_registry(self.dll,DIGEST)

    def test_refuses_capability_token_swap_and_changed_size(self):
        c = self.proofs[0]["authoritative_component"]
        c["typedef_token"] = int(reg.IDENTITIES[1],16)
        with self.assertRaisesRegex(reg.PrefabBindingError,"bad_component"):
            reg.compose_player_registry(self.dll,DIGEST)
        c["typedef_token"] = int(reg.IDENTITIES[0],16)
        c["instance_payload_bytes"] += 4
        with self.assertRaisesRegex(reg.PrefabBindingError,"bad_component"):
            reg.compose_player_registry(self.dll,DIGEST)

    def test_fails_closed_without_revealing_raw_metadata_errors(self):
        binder = self.mock("bind_player_prefab")
        for fn, component in zip(self.layout_fn, ("controller", "motor", "input", "animation")):
            fn.side_effect = ValueError("private source")
            with self.subTest(component=component):
                label = f"^prefab_registry_original_{component}_abi_unverified$"
                with self.assertRaisesRegex(reg.PrefabBindingError,label):
                    reg.bind_with_original_player_registry({},self.dll,DIGEST,engine_sizes={})
            fn.side_effect = None
        binder.assert_not_called()
        self.assertEqual(self.metadata.close.call_count,4)

    def test_extra_component_failure_does_not_leak_or_enroll_partially(self):
        binder=self.mock("bind_player_prefab")
        for layout_fn, which,label in ((self.manager_layout,reg.COLLIDER,"collider_manager"),
                                      (self.manager_layout,reg.WEAPON,"weapon_manager"),
                                      (self.support_layout,reg.CAMERA,"camera"),
                                      (self.support_layout,reg.STATS,"stats"),
                                      (self.nested_layout,reg.RECOLOR,"recolor"),
                                      (self.nested_layout,reg.SHADOW,"shadow")):
            def fail_selectively(_md,_digest,current):
                if current==which:
                    raise ValueError("private source")
                return self.proofs[reg.IDENTITIES.index(current)]
            layout_fn.side_effect=fail_selectively
            with self.assertRaisesRegex(reg.PrefabBindingError,f"^prefab_registry_original_{label}_abi_unverified$"):
                reg.bind_with_original_player_registry({},self.dll,DIGEST,engine_sizes={})
        binder.assert_not_called()

    def test_missing_metadata_error_is_fixed(self):
        with patch.object(reg, "Metadata", side_effect=ValueError("private source")):
            with self.assertRaisesRegex(reg.PrefabBindingError,
                                        "^prefab_registry_original_metadata_unavailable$"):
                reg.compose_player_registry(self.dll,DIGEST)

    def test_real_binder_uses_all_ten_exact_payload_sizes(self):
        try:
            from .test_cuphead_prefab_binding import args
            from .test_player_template import fixture
            from .cuphead_player_template import plan_private_player_template
        except ImportError:
            from test_cuphead_prefab_binding import args
            from test_player_template import fixture
            from cuphead_player_template import plan_private_player_template

        plan = include_nested(plan_private_player_template(fixture()[0]))
        opts = args()
        engine_sizes = opts["engine_sizes"]
        bound = reg.bind_with_original_player_registry(plan,self.dll,DIGEST,engine_sizes=engine_sizes)
        for expected in reg.IDENTITIES:
            owner = int(expected in (reg.RECOLOR, reg.SHADOW))
            self.assertIn((owner,int(expected,16),8),bound.components)

    def test_raw_nested_source_cannot_be_relabelled_as_different_typedef(self):
        for i in (-2, -1):
            cap=self.proofs[i]["authoritative_component"]
            changed=dict(cap,typedef_token=0x02000900)
            with self.assertRaisesRegex(reg.PrefabBindingError,"wrong_role_typedef"):
                reg.register_authoritative_components([changed],DIGEST,{})
