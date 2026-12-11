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

    def test_rgba_writes_all_authored_bits_only_for_proved_color(self):
        from tools.cuphead_builder.cuphead_prefab_scalar_source import source_rgba
        data,abi=fixture()
        source=data["strict_ui_scalars"][0]
        rgba={"r":-0.0,"g":1.25,"b":0.5,"a":1.0}
        source["rgba"]=source_rgba({"tint":rgba,"notExact":{**rgba,"a":0.1},
                                     "decoy":{**rgba,"extra":1},"wrongType":{**rgba,"r":0}},
                                    ("tint","notExact","decoy","wrongType"))
        expected=(0x80000000,0x3fa00000,0x3f000000,0x3f800000)
        self.assertEqual(source["rgba"],{"tint":expected})
        self.assertEqual(bind(data,abi).unbound_word_count,6)
        layout=abi["linked_ui"]["layouts"][0]
        layout["authoritative_component"]["instance_payload_bytes"]=36
        layout["object_sizes"]["0x02000009"]=36
        layout["fields"]["0x04000006"]={"owner_token":"0x02000009","signature_hex":"06110d",
            "symbol":"UnityEngine.UI.FixtureControl::tint","offset":20}
        layout["verified_rgba_fields"]=["0x04000006"]
        abi["components"][1]=(0,0x02a00009,36)
        rows=bind(data,abi)
        self.assertEqual(rows.unbound_word_count,2)
        self.assertEqual([s[2:] for s in rows.slots[-4:]],[(20,3),(24,3),(28,3),(32,3)])
        self.assertEqual(tuple(w[2] for w in rows.writes[-4:]),expected)
        if os.getenv("ARM11_CC"):
            self.assertEqual(execute_scalar_writes_arm11(rows,os.environ["ARM11_CC"]),7)
        source["rgba"]["tint"]=(0,0,0,0x7f800000)
        with self.assertRaisesRegex(ValueError,"boot_ui_scalar_rgba_word"):
            bind(data,abi)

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

    def test_authored_reference_uses_file_scope_then_new_clone_pointer(self):
        from tools.cuphead_builder.cuphead_boot_prefab_ui_state import bind_links,emit_links
        from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
        data,abi=fixture()
        first=data["owners"][0]
        first["scope"]=["level0",9]
        data["owners"].append({"scope":["shared.assets",9],"components":[
            {"scope":["shared.assets",10],"kind":"Transform","status":"decoded"}]})
        abi["owner_count"]=2
        abi["components"].append((1,0x02fffffe,4))
        ui=abi["linked_ui"]
        ui["runtime_storage_tags"][0]["image_sha256"]=ui["linked_image_sha256"]
        c=first["components"][1]
        c["strict_ui_pointers"]=[{"field":"/linked","file_id":0,"path_id":9,
                                   "target_type":"GameObject","status":"resolved_local"}]
        control=ui["layouts"][0]
        control["fields"]["0x04000006"]={"owner_token":"0x02000009","symbol":"UnityEngine.UI.FixtureControl::linked",
                                         "signature_hex":"061205","offset":16}
        control["reference_slot_shapes"]={"0x04000006":{"shape":"class","width":4,"raw_type_token":"0x01000001"}}
        control["external_types"]={"0x01000001":"UnityEngine.GameObject"}
        # The same pathID exists in both files; the selected local file
        # matches the source component's (not the first owner's) namespace.
        bound=bind_links(data,abi)
        self.assertEqual(bound,(((0x02a00009,20,16,0x02fffff9),),((3,0,1),),0))
        bad=copy.deepcopy(data)
        bad["owners"][0]["components"][1]["strict_ui_pointers"][0].update(
            status="resolved_external",target_file="some-other.assets",file_id=2)
        self.assertEqual(bind_links(bad,abi),((),(),1))
        null=copy.deepcopy(data)
        null["owners"][0]["components"][1]["strict_ui_pointers"][0].update(status="null",path_id=0)
        self.assertEqual(bind_links(null,abi)[1][0][2],0xffffffff)
        null["owners"][0]["components"][1]["strict_ui_pointers"][0]["file_id"]=1
        self.assertEqual(bind_links(null,abi),((),(),1))
        if not os.getenv("ARM11_CC"):
            return
        run_private_arm11(emit_links(bound)+r'''
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char arena[256];
static const CupPrefabOwnerSpec owners[]={
    {4,UINT32_MAX,1,CUP_U_TRANSFORM_PLAIN,0,{{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}}},
    {4,0,1,CUP_U_TRANSFORM_PLAIN,0,{{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}}}};
static const CupPrefabComponentSpec components[]={{0,CUP_NATIVE_TRANSFORM,4},{0,0x02a00009,20},
                                                  {1,CUP_NATIVE_TRANSFORM,4}};
int main(void){
    unsigned char *out_owner[2],*out[3];
    if(!cup_rt_bind_arena(arena,sizeof arena) ||
       !cup_u_materialize_prefab_with_fixups(cup_rt_generation(),owners,2,components,3,
                                            cup_boot_prefab_ui_ref_slots,cup_boot_prefab_ui_ref_slot_count,
                                            cup_boot_prefab_ui_ref_writes,cup_boot_prefab_ui_ref_write_count,
                                            out_owner,out)) return 1;
    const unsigned char *p=out[1]+16;
    uint32_t target=(uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
    if(target!=(uint32_t)(uintptr_t)out_owner[1] || target==(uint32_t)(uintptr_t)out_owner[0]) return 2;
    return 0;
}
''',os.environ["ARM11_CC"],extra_sources=("cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c"))

    def test_writes_enum_only_when_raw_signed_layout_was_proved(self):
        data,abi=fixture()
        layout=abi["linked_ui"]["layouts"][0]
        layout["fields"]["0x04000002"]["signature_hex"]="061109"
        self.assertEqual(len(bind(data,abi).writes),2)
        layout["verified_i32_enum_fields"]=["0x04000002"]
        rows=bind(data,abi)
        self.assertEqual(rows.writes[0],(2,0,0xfffffffe))
        if os.getenv("ARM11_CC"):
            self.assertEqual(execute_scalar_writes_arm11(rows,os.environ["ARM11_CC"]),3)
