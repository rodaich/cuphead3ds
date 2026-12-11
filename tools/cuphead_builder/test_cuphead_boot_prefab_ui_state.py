"""Exercise authored linked-UI fields without including game assets."""
import copy
import os
import unittest

from tools.cuphead_builder.cuphead_boot_prefab_ui_state import bind,capture,emit
from tools.cuphead_builder.cuphead_prefab_scalar_source import execute_scalar_writes_arm11


def fixture():
    scope=["shared.assets",88]
    identity=["UnityEngine.UI","UnityEngine.UI","FixtureControl"]
    comp={"scope":scope,"kind":"MonoBehaviour","status":"script_generated","script":identity}
    owners=[{"components":[{"scope":["level0",1],"kind":"Transform","status":"decoded"},comp]}]
    raw={tuple(scope)+("MonoBehaviour",):{"enabledValue":[1,1],"count":[2,0xfffffffe],
                                            "scale":[3,0x80000000],"shadowed":[2,4],"unknown":[2,0]}}
    data={"owners":owners,"strict_ui_scalars":capture(owners,raw)}
    parent,child="0x02000007","0x02000009"
    digest="a"*64
    layout={"authoritative_component":{"typedef_token":int(child,16),"instance_payload_bytes":20,
                                        "namespace":identity[1],"class":identity[2],"assembly_sha256":digest},
        "ref_types":{parent:"Base",child:"UnityEngine.UI.FixtureControl"},
        "object_sizes":{parent:12,child:20},"fields":{
        "0x04000001":{"owner_token":parent,"symbol":"Base::enabledValue","signature_hex":"0602","offset":0},
        "0x04000002":{"owner_token":parent,"symbol":"Base::count","signature_hex":"0608","offset":4},
        "0x04000003":{"owner_token":parent,"symbol":"Base::shadowed","signature_hex":"0608","offset":8},
        "0x04000004":{"owner_token":child,"symbol":"UnityEngine.UI.FixtureControl::scale","signature_hex":"060c","offset":12},
        "0x04000005":{"owner_token":child,"symbol":"UnityEngine.UI.FixtureControl::shadowed","signature_hex":"060e","offset":16}}}
    abi={"components":[(0,0x02fffffe,4),(0,0x02a00009,20)],"owner_count":1,"linked_ui":{
        "linked_image_sha256":digest,"component_slots":[[1,0]],"layouts":[layout],
        "runtime_storage_tags":[{"typedef_token":int(child,16),"native_tag":0x02a00009}]}}
    return data,abi


class OriginalBootUiStateTests(unittest.TestCase):
    def test_preserves_bits_at_raw_layout_and_rejects_shadowed(self):
        data,abi=fixture()
        rows=bind(data,abi)
        self.assertEqual((rows.captured_component_count,rows.unbound_word_count),(1,2))
        self.assertEqual(rows.slots,((0x02a00009,20,4,2),(0x02a00009,20,0,1),(0x02a00009,20,12,3)))
        self.assertEqual(rows.writes,((2,0,0xfffffffe),(2,1,1),(2,2,0x80000000)))
        self.assertIn("0x80000000u",emit(rows))
        if os.getenv("ARM11_CC"):
            self.assertEqual(execute_scalar_writes_arm11(rows,os.environ["ARM11_CC"]),3)

    def test_refuses_same_pathid_in_different_scope_and_wrong_native_layout(self):
        data,abi=fixture()
        for problem in ("scope","layout","finite","duplicate"):
            changed=copy.deepcopy(data)
            compiled=copy.deepcopy(abi)
            source=changed["strict_ui_scalars"][0]
            if problem=="scope":
                source["scope"]=["decoy.assets",88]
            elif problem=="layout":
                compiled["components"][1]=(0,0x02000009,20)
            elif problem=="finite":
                source["words"]["scale"]=[3,0x7f800000]
            else:
                changed["strict_ui_scalars"].append(source)
            with self.subTest(problem=problem),self.assertRaisesRegex(ValueError,"boot_ui_scalar_"):
                bind(changed,compiled)

    def test_no_layout_does_not_fabricate_scalar_writes(self):
        data,abi=fixture()
        abi["linked_ui"]["component_slots"]=[]
        abi["components"][1]=None
        rows=bind(data,abi)
        self.assertEqual((rows.captured_component_count,rows.unbound_word_count),(1,5))
        self.assertEqual(rows.writes,())
        with self.assertRaisesRegex(ValueError,"boot_ui_scalar_empty"):
            emit(rows)
