"""Controlled fixture for the private registry-to-materializer boundary."""
import copy
import unittest
try:
    from .cuphead_player_template import plan_private_player_template, ROLES
    from .cuphead_playerinput_layout import ABI
    from .cuphead_prefab_binding import bind_player_prefab, PrefabBindingError, UINT32_MAX, ROOT_ROLE_TOKENS
    from .test_player_template import fixture
except ImportError:
    from cuphead_player_template import plan_private_player_template, ROLES
    from cuphead_playerinput_layout import ABI
    from cuphead_prefab_binding import bind_player_prefab, PrefabBindingError, UINT32_MAX, ROOT_ROLE_TOKENS
    from test_player_template import fixture

DIGEST="a"*64


def args():
    other_types=sorted(ROLES-{"PlayerInput"})
    registry=[dict(assembly="Assembly-CSharp.dll",assembly_sha256=DIGEST,
                   abi="cuphead-arm32-source-component-v1",inherits_verified_engine_monobehaviour=True,
                   typedef_token=ROOT_ROLE_TOKENS[name],namespace="",**{"class":name},instance_payload_bytes=12+i)
              for i,name in enumerate(other_types)]
    layout=dict(abi=ABI,assembly="Assembly-CSharp.dll",assembly_sha256=DIGEST,
                engine_root_payload_prefix=0,object_sizes={"0x02000ac9":72},
                ref_types={"0x02000ac9":"PlayerInput"})
    return dict(engine_sizes={"GameObject":4,"Transform":8,"BoxCollider2D":48},
                managed_layouts=[layout],assembly_sha256=DIGEST,authoritative_components=registry)


class PrefabBindingTests(unittest.TestCase):
    def setUp(self):
        self.plan=plan_private_player_template(fixture()[0])

    def test_structural_transaction_shape_and_order(self):
        opts=args()
        bound=bind_player_prefab(self.plan,**opts)
        self.assertEqual([row[:5] for row in bound.owners],
                         [(4,UINT32_MAX,1,1,7),(4,0,0,1,31)])
        self.assertEqual(bound.owners[0][5][0][0],0x80000000)
        self.assertEqual(bound.components[0],(0,0x02fffffe,8))
        self.assertEqual(bound.components[-2:],((0,0x02fffffc,48),(1,0x02fffffe,8)))
        self.assertEqual(len([x for x in bound.components if x==(0,0x02000ac9,72)]),1)
        original_order=tuple(c["identity"] for o in self.plan["owners"] for c in o["components"])
        self.assertEqual(bound.component_identities,original_order)
        self.assertNotIn("resources.assets",repr(bound))

    def test_requires_complete_production_registry_before_any_result(self):
        opts=args()
        opts["authoritative_components"]=()
        with self.assertRaisesRegex(PrefabBindingError,"unmapped_managed_type"):
            bind_player_prefab(self.plan,**opts)
        opts=args()
        del opts["engine_sizes"]["BoxCollider2D"]
        before=copy.deepcopy(self.plan)
        with self.assertRaisesRegex(PrefabBindingError,"unmapped_engine_type"):
            bind_player_prefab(self.plan,**opts)
        self.assertEqual(self.plan,before)

    def test_wrong_assembly_digest_layout_duplicate_or_size_refused(self):
        for key, bad in (("assembly_sha256","b"*64), ("instance_payload_bytes",True),
                         ("inherits_verified_engine_monobehaviour",False), ("typedef_token",0x02fffffe)):
            opts=args()
            opts["authoritative_components"][0][key]=bad
            with self.assertRaisesRegex(PrefabBindingError,"bad_managed_registry"):
                bind_player_prefab(self.plan,**opts)
        opts=args()
        opts["authoritative_components"][0]["typedef_token"]=0x02000ac9
        with self.assertRaisesRegex(PrefabBindingError,"duplicate_managed_layout"):
            bind_player_prefab(self.plan,**opts)
        opts=args()
        opts["managed_layouts"][0]["assembly_sha256"]="b"*64
        with self.assertRaisesRegex(PrefabBindingError,"bad_layout"):
            bind_player_prefab(self.plan,**opts)

    def test_tampered_parent_identity_scope_and_pose_refused(self):
        opts=args()
        for modify,label in (
            (lambda p:p["owners"][1].update(parent_transform=p["owners"][1]["transform"]),
             "parent_order"),
            (lambda p:p["owners"][0]["local_pose_words"].update(m_LocalScale=(0x7f800000,0,0)),
             "bad_pose"),
            (lambda p:p["owners"][0]["components"][-1].update(identity=p["owners"][0]["transform"]),
             "duplicate_identity"),
        ):
            adjusted=copy.deepcopy(self.plan)
            modify(adjusted)
            with self.assertRaisesRegex(PrefabBindingError,label):
                bind_player_prefab(adjusted,**opts)
        adjusted=copy.deepcopy(self.plan)
        source=next(c for c in adjusted["owners"][0]["components"] if c["script"] and c["script"][2]=="PlayerInput")
        source["script"]=("AnotherAssembly",*source["script"][1:])
        with self.assertRaisesRegex(PrefabBindingError,"unmapped_managed_type"):
            bind_player_prefab(adjusted,**opts)
