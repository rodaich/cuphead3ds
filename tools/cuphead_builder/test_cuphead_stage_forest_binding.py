from dataclasses import replace
import os
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest

from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11

from tools.cuphead_builder import cuphead_stage_forest_binding as b
from tools.cuphead_builder.cuphead_prefab_binding import PrefabBindingError
from tools.cuphead_builder.cuphead_stage_world_plan import build_plan, WorldPlanError
from tools.cuphead_builder.test_cuphead_stage_world_plan import fixture
from tools.cuphead_builder.test_cuphead_stats_level_events_proof import veggies_layout_fixture


def sample():
    g=fixture()
    src=next(row for row in g["objects"] if row["path_id"]==1)
    src["status"]="script_generated"
    src["references"] += [
        {"field":"/m_Script","file_id":1,"path_id":30,"target_type":"MonoScript",
         "target_file":"resources.assets","status":"resolved_external"},
        {"field":"/linked","file_id":0,"path_id":64,"target_type":"Transform","status":"resolved_local"},
        {"field":"/blank","file_id":0,"path_id":0,"status":"null"},
    ]
    sha="f"*64
    m={"assembly":"Assembly-CSharp.dll","assembly_sha256":sha,"class":"Authored",
       "namespace":"Game","abi":"cuphead-arm32-source-component-v1","typedef_token":0x02001234,
       "inherits_verified_engine_monobehaviour":True,"instance_payload_bytes":8}
    options={"mono_scripts":{("resources.assets",30):("Assembly-CSharp","Game","Authored")},
             "managed_capabilities":(m,),"assembly_sha256":sha,
             "engine_sizes":{"GameObject":4,"Transform":4,"RectTransform":4},
             "reference_contracts":((0x02001234,"/linked",0,0x02fffffe),
                                    (0x02001234,"/blank",4,0x02fffffe))}
    return g,src,options


class StageForestBindingTests(unittest.TestCase):
    def test_title_materializer_cannot_rebrand_root_pack_and_runs_on_arm11(self):
        g,_,opts=sample()
        with self.assertRaisesRegex(WorldPlanError,"stage_forest_wrong_source_variant"):
            b.render_private_forest_source(b.bind_forest(g,**opts),title=True)
        g["serialized_file"]="level1"
        g["scene"]={"build_index":1,"scene_path":"Assets/scene_title.unity","serialized_level":"level1"}
        batch=b.bind_forest(g,title=True,**opts)
        out=b.render_private_forest_source(batch,title=True)
        self.assertIn(b"cup_title_scene_forest_contract = {1u,",out)
        self.assertNotIn(b"cup_root_pack",out)
        with self.assertRaisesRegex(WorldPlanError,"stage_forest_wrong_source_variant"):
            b.render_private_forest_source(batch)
        if os.getenv("ARM11_CC"):
            b.verify_scene_forest_arm11(batch,os.environ["ARM11_CC"],title=True)

    def test_title_mono_behaviour_restores_authored_enable_word_on_arm11(self):
        g,src,opts=sample()
        g["serialized_file"]="level1"
        g["scene"]={"build_index":1,"scene_path":"Assets/scene_title.unity","serialized_level":"level1"}
        full=b.bind_forest(g,title=True,**opts)
        with self.assertRaisesRegex(WorldPlanError,"title_behaviour_source_unverified"):
            b.bind_title_behaviours(g,full)
        for enabled in (False,True):
            src["fields"]["m_Enabled"]=enabled
            prepared=b.bind_title_behaviours(g,full)
            self.assertEqual(prepared.behaviour_rows,((1,0x02001234,int(enabled)),))
            if os.getenv("ARM11_CC"):
                b.verify_scene_forest_arm11(prepared,os.environ["ARM11_CC"],title=True)
        bad=replace(prepared,behaviour_rows=((0,0x02001234,1),))
        with self.assertRaisesRegex(WorldPlanError,"title_behaviour_scope_unverified"):
            b.render_private_forest_source(bad,title=True)

    def test_title_camera_and_listener_use_exact_serialized_slots(self):
        g,_,opts=sample()
        g["serialized_file"]="level1"
        g["scene"]={"build_index":1,"scene_path":"Assets/scene_title.unity","serialized_level":"level1"}
        for pid,kind,owner,slot,fields in [
            (90,"Camera",23,1,{"m_Enabled":1,"orthographic":1,"orthographic size":-0.0,
                               "field of view":50.0,"near clip plane":0.5,"far clip plane":100.0,
                               "m_Depth":-1.0,"m_CullingMask":{"m_Bits":0xff00ff00}}),
            (91,"AudioListener",20,2,{"m_Enabled":0})]:
            next(n for n in g["objects"] if n["path_id"]==owner)["references"].append(
                {"field":f"/m_Component/{slot}/component","file_id":0,"path_id":pid,
                 "target_type":kind,"status":"resolved_local"})
            g["objects"].append({"path_id":pid,"type":kind,"status":"decoded","fields":fields,
                                 "references":[{"field":"/m_GameObject","file_id":0,"path_id":owner,
                                                "target_type":"GameObject","status":"resolved_local"}]})
        opts["engine_sizes"].update(Camera=28,AudioListener=4)
        batch=b.bind_forest(g,title=True,**opts)
        views=b.bind_title_view_state(g,batch)
        self.assertEqual(views.listener_rows,((2,0),))
        slot,words=views.camera_rows[0]
        self.assertEqual((slot,words[:3],words[-1]),(6,(1,1,0x80000000),0xff00ff00))
        if os.getenv("ARM11_CC"):
            b.verify_scene_forest_arm11(views,os.environ["ARM11_CC"],title=True)
        g["objects"][-2]["fields"]["m_CullingMask"]["m_Bits"]=-1
        with self.assertRaisesRegex(ValueError,"scene_view_bad_culling_mask"):
            b.bind_title_view_state(g,batch)

    def test_title_canvas_is_required_by_native_and_exact_rows_restore_it(self):
        from tools.cuphead_builder.cuphead_boot_prefab_spatial import (
            CANVAS_FLAGS,CANVAS_FLOATS,CANVAS_SIGNED,RECT_FIELDS,
        )
        g,_,opts=sample()
        g["serialized_file"]="level1"
        g["scene"]={"build_index":1,"scene_path":"Assets/scene_title.unity","serialized_level":"level1"}
        opts["engine_sizes"].update(Canvas=56,CanvasGroup=8,CanvasRenderer=4,Camera=28)
        def edge(field,pid,kind,status="resolved_local"):
            return {"field":field,"file_id":0,"path_id":pid,"target_type":kind,"status":status}
        def raw(pid):
            return {"m_FileID":0,"m_PathID":pid}
        def append(pid,kind,owner,slot,fields,extras=()):
            next(n for n in g["objects"] if n["path_id"]==owner)["references"].append(
                edge(f"/m_Component/{slot}/component",pid,kind))
            g["objects"].append({"path_id":pid,"type":kind,"status":"decoded",
                "fields":{"m_GameObject":raw(owner),**fields},
                "references":[edge("/m_GameObject",owner,"GameObject"),*extras]})
        append(90,"Camera",23,1,{})
        words={**dict.fromkeys(CANVAS_FLAGS,1),**dict.fromkeys(CANVAS_FLOATS,-0.0),
               **dict.fromkeys([k for k,_ in CANVAS_SIGNED],-1),"m_Camera":raw(90)}
        append(91,"Canvas",22,1,words,(edge("/m_Camera",90,"Camera"),))
        append(92,"CanvasGroup",22,2,{"m_Enabled":0,"m_Alpha":-0.0,"m_Interactable":1,
                                     "m_BlocksRaycasts":0,"m_IgnoreParentGroups":1})
        append(93,"CanvasRenderer",22,3,{})
        rect=next(n for n in g["objects"] if n["type"]=="RectTransform")
        for name in RECT_FIELDS:
            rect["fields"][name]={"x":-0.0,"y":1.0}
        raw_batch=b.bind_forest(g,title=True,**opts)
        batch=b.bind_title_canvas(g,raw_batch)
        self.assertEqual(len(batch.canvas_rows),1)
        self.assertEqual(tuple(batch.canvas_rows[0][12:]),(0x80000000,)*2)
        self.assertEqual(batch.canvas_groups[0][1],(0,0x80000000,1,0,1))
        self.assertEqual(batch.rect_rows,((1,((0x80000000,0x3f800000),)*5),))
        self.assertEqual(len(batch.canvas_renderers),1)
        if os.getenv("ARM11_CC"):
            cc=os.environ["ARM11_CC"]
            with self.assertRaisesRegex(ValueError,"private_player_arm11_execution_failed") as err:
                b.verify_scene_forest_arm11(raw_batch,cc,title=True)
            self.assertEqual(err.exception.fixture_exit,1)
            b.verify_scene_forest_arm11(batch,cc,title=True)
        canvas=next(n for n in g["objects"] if n["path_id"]==91)
        canvas["fields"]["m_Camera"]=raw(0)
        with self.assertRaisesRegex(WorldPlanError,"title_ui_pointer_lineage"):
            b.bind_title_canvas(g,raw_batch)
        canvas["references"][-1]=edge("/m_Camera",0,None,"null")
        self.assertEqual(b.bind_title_canvas(g,raw_batch).canvas_rows[0][1],0xffffffff)

    def test_title_ui_requires_linked_image_and_disjoint_native_type_tag(self):
        g,_,opts=sample()
        g["serialized_file"]="level1"
        g["scene"]={"build_index":1,"scene_path":"Assets/scene_title.unity","serialized_level":"level1"}
        opts["mono_scripts"]={("resources.assets",30):("UnityEngine.UI","UnityEngine.UI","Image")}
        opts.pop("reference_contracts")
        digest,token="a"*64,0x02001234
        cap={"assembly":"UnityEngine.UI.dll","assembly_sha256":digest,"class":"Image",
             "namespace":"UnityEngine.UI","abi":"cuphead-arm32-source-component-v1",
             "inherits_verified_engine_monobehaviour":True,"typedef_token":token,"instance_payload_bytes":8}
        proof={"assembly":"UnityEngine.UI.dll","assembly_sha256":digest,"authoritative_component":cap,
               "object_sizes":{"0x02001234":8},"ref_types":{"0x02001234":"UnityEngine.UI.Image"}}
        with self.assertRaisesRegex(WorldPlanError,"stage_forest_unmapped_managed_type"):
            b.bind_forest(g,title=True,**opts)
        result=b.bind_forest(g,title=True,linked_ui=(digest,(proof,)),**opts)
        self.assertEqual(result.components[1],(0,0x02a01234,8))
        proof["assembly_sha256"]="b"*64
        with self.assertRaisesRegex(ValueError,"boot_ui_scoped_layout"):
            b.bind_forest(g,title=True,linked_ui=(digest,(proof,)),**opts)

    def test_maps_cross_root_and_null_to_atomic_forest_abi(self):
        g,_,o=sample()
        x=b.bind_forest(g,**o)
        self.assertEqual(x.roots,2)
        self.assertEqual([r[1] for r in x.owners], [0xffffffff,0,0,0xffffffff])
        self.assertEqual([r[3] for r in x.owners], [1,2,1,1])
        self.assertEqual(x.member_paths, (20,22,21,23,61,1,63,62,64))
        self.assertEqual(x.components[1], (0,0x02001234,8))
        self.assertEqual(x.fixups,((5,0,8),(5,1,0xffffffff)))
        self.assertEqual(x.slots,((0x02001234,8,0,0x02fffffe),(0x02001234,8,4,0x02fffffe)))
        self.assertNotIn("resources.assets",repr(x))

    def test_derives_reference_only_from_exact_layout_and_local_source_pointer(self):
        g,src,opt=sample()
        opt.pop("reference_contracts")
        structural=b.bind_forest(g,**opt)
        cap=opt["managed_capabilities"][0]
        proof={"assembly_sha256":opt["assembly_sha256"],"authoritative_component":cap,
               "external_types":{"0x01000118":"UnityEngine.Transform"},
               "reference_slot_shapes":{"0x04000088":{"shape":"class","width":4,"raw_type_token":"0x01000118"}},
               "fields":{"0x04000088":{"owner_token":"0x02001234","symbol":"Game.Authored::linked",
                                       "offset":0,"object_size":8}}}
        contracts=lambda:b.source_direct_reference_contracts(g,structural,(proof,),opt["assembly_sha256"])
        self.assertEqual(contracts(),((0x02001234,"/linked",0,0x02fffffe),))
        self.assertEqual(b.bind_forest(g,**opt,reference_contracts=contracts()).fixups,((5,0,8),))
        src["references"][-2].update(file_id=1,status="resolved_external")
        self.assertEqual(contracts(),())
        src["references"][-2].update(file_id=0,status="resolved_local")
        proof["external_types"]["0x01000118"]="UnityEngine.RectTransform"
        self.assertEqual(contracts(),()) # Same wrapper tag does not imply the source type.
        proof["external_types"]["0x01000118"]="UnityEngine.Transform"
        proof["assembly_sha256"]="0"*64
        self.assertEqual(contracts(),())

    def test_applies_exact_modeled_scalars_in_the_same_native_forest_transaction(self):
        g,src,opt=sample()
        opt.pop("reference_contracts")
        structural=b.bind_forest(g,**opt)
        src["fields"].update(enabledFlag=True,groundHeight=-0.0,decoy=7)
        sha=opt["assembly_sha256"]
        cap=opt["managed_capabilities"][0]
        base={"offset":0,"symbol":"Authored::enabledFlag","signature_hex":"0602"}
        z={"offset":4,"symbol":"Authored::groundHeight","signature_hex":"060c"}
        proof={"assembly_sha256":sha,"authoritative_component":cap,"fields":{"f":base,"z":z}}
        result=b.bind_source_scalars(g,structural,(proof,),sha)
        self.assertEqual(result.scalar_slots,((0x02001234,8,0,1),(0x02001234,8,4,3)))
        self.assertEqual(result.scalar_writes,((5,0,1),(5,1,0x80000000)))
        if os.getenv("ARM11_CC"):
            b.verify_scene_forest_arm11(result,os.environ["ARM11_CC"])
        proof["fields"]["shadow"]={"offset":1,"symbol":"OtherBase::enabledFlag","signature_hex":"060e"}
        self.assertEqual(b.bind_source_scalars(g,structural,(proof,),sha).scalar_writes,((5,0,0x80000000),))
        src["fields"]["groundHeight"]=0  # Integer is not binary32 evidence for this field.
        self.assertEqual(b.bind_source_scalars(g,structural,(proof,),sha).scalar_writes,())
        src["status"]="script_header"
        src["fields"]["groundHeight"]=-0.0
        self.assertEqual(b.bind_source_scalars(g,structural,(proof,),sha).scalar_writes,())

    def test_resolves_exact_managed_script_across_roots_and_checks_arm11_readback(self):
        g,src,opt=sample()
        opt.pop("reference_contracts")
        other=next(row for row in g["objects"] if row["path_id"]==23)
        other["references"].append(dict(field="/m_Component/1/component",file_id=0,path_id=7,
                                        target_type="MonoBehaviour",status="resolved_local"))
        m=dict(opt["managed_capabilities"][0])
        m.update({"class":"Peer","typedef_token":0x02001235})
        opt["managed_capabilities"]+=(m,)
        opt["mono_scripts"][("resources.assets",31)]=("Assembly-CSharp","Game","Peer")
        g["objects"].append(dict(path_id=7,type="MonoBehaviour",status="script_generated",fields={},references=[
            dict(field="/m_GameObject",file_id=0,path_id=23,target_type="GameObject",status="resolved_local"),
            dict(field="/m_Script",file_id=1,path_id=31,target_type="MonoScript",
                 target_file="resources.assets",status="resolved_external")]))
        src["references"][-2].update(path_id=7,target_type="MonoBehaviour")
        src_layout={"assembly_sha256":opt["assembly_sha256"],
                    "authoritative_component":opt["managed_capabilities"][0],
                    "ref_types":{"0x02001235":"Game.Peer","0x02001234":"Game.Authored"},
                    "reference_slot_shapes":{"0x04000088":{"shape":"class","width":4,"raw_type_token":"0x02001235"}},
                    "fields":{"0x04000088":{"owner_token":"0x02001234","symbol":"Game.Authored::linked",
                                            "offset":0,"object_size":8}}}
        structural=b.bind_forest(g,**opt)
        make=lambda:b.source_direct_reference_contracts(g,structural,(src_layout,),opt["assembly_sha256"])
        self.assertEqual(make(),((0x02001234,"/linked",0,0x02001235),))
        bound=b.bind_forest(g,**opt,reference_contracts=make())
        self.assertEqual(bound.fixups,((5,0,9),))
        if os.getenv("ARM11_CC"):
            b.verify_scene_forest_arm11(bound,os.environ["ARM11_CC"])
        src_layout["reference_slot_shapes"]["0x04000088"]["raw_type_token"]="0x02001234"
        self.assertEqual(make(),()) # The MonoBehaviour’s script identity differs.
        src_layout["reference_slot_shapes"]["0x04000088"]["raw_type_token"]="0x02001235"
        src["references"][-2].update(file_id=1,status="resolved_external")
        self.assertEqual(make(),()) # A lookalike ID in another file is never admitted.

    def test_refuses_namespace_alias_derived_tag_and_undecoded_field(self):
        for cause, change in (
            ("unverified_script_metadata", lambda s,o:s["references"][-3].update(target_file="other.assets")),
            ("unverified_script_payload", lambda s,o:s.update(status="script_header")),
            ("incompatible_reference_target",lambda s,o:s["references"][-2].update(path_id=23,target_type="GameObject")),
            ("bad_serialized_reference",lambda s,o:s["references"][-1].update(file_id=False)),
        ):
            g,s,o=sample()
            change(s,o)
            with self.subTest(cause=cause),self.assertRaisesRegex(WorldPlanError,cause):
                b.bind_forest(g,**o)
        g,s,o=sample()
        o["managed_capabilities"][0]["assembly_sha256"]="0"*64
        with self.assertRaisesRegex(PrefabBindingError,"bad_managed_registry"):
            b.bind_forest(g,**o)

    @unittest.skipUnless(os.environ.get("ARM11_CC"),"set ARM11_CC")
    def test_source_bound_rows_execute_native_scene_forest_transaction(self):
        g,_,o=sample()
        next(x for x in g["objects"] if x["path_id"]==20)["fields"]["m_Name"]="A\u00e9\U0001f31f"
        batch=b.bind_forest(g,**o)
        self.assertEqual(batch.owner_names[0],(0x41,0xe9,0xd83c,0xdf1f))
        b.verify_scene_forest_arm11(batch,os.environ["ARM11_CC"])
        generated=b.render_private_forest_source(batch).decode("ascii")
        run_private_arm11(generated+r"""
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char arena[8192];
static unsigned char *roots[4],*parts[5];
static uint32_t load(const unsigned char *p) {
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}
int main(void) {
    if (cup_root_pack_source_info.root_count!=2 || cup_root_pack_source_info.owner_count!=4 ||
        cup_root_pack_source_info.component_count!=5 || !cup_rt_bind_arena(arena,sizeof arena)) return 1;
    uint32_t generation = cup_rt_generation();
    if (cup_root_pack_materialize_structure(generation,roots,3,parts,5) ||
        cup_root_pack_materialize_structure(generation+1,roots,4,parts,5) || roots[0] || parts[0]) return 2;
    if (!cup_root_pack_materialize_structure(generation,roots,4,parts,5)) return 3;
    if (cup_rt_typeof(parts[1])!=0x02001234u ||
        load(parts[1])!=(uintptr_t)parts[4] || load(parts[1]+4)!=0) return 4;
    const unsigned char *name;
    uint16_t unit;
    uint32_t count;
    if (!cup_u_read_named_gameobject(roots[0],&name) ||
        !cup_rt_string_length(name,&count) || count!=4 ||
        !cup_rt_string_char_at(name,2,&unit) || unit!=0xd83c ||
        !cup_rt_string_char_at(name,3,&unit) || unit!=0xdf1f) return 5;
    return 0;
}
""",os.environ["ARM11_CC"],
            extra_sources=("cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c",
                           "cuphead_managed_string.c"))

    def test_private_event_descriptor_requires_one_exact_component_and_proof(self):
        g,_,o=sample()
        o.pop("reference_contracts")
        batch=b.bind_forest(g,**o)
        sha,layout=veggies_layout_fixture()
        self.assertFalse(b.bind_level_stats_payload(batch,(layout,),sha).level_stats_payload)
        parts=list(batch.components)
        parts[1]=(0,0x020002ed,64)
        batch=replace(batch,components=tuple(parts))
        bound=b.bind_level_stats_payload(batch,(layout,),sha)
        self.assertEqual(bound.level_stats_payload,(0x020002ed,64,12,20))
        source=b.render_private_forest_source(bound)
        self.assertIn(b"cup_root_pack_level_stats_payload = &level_stats_payload",source)
        self.assertIn(b"cup_root_pack_level_stats_payload = 0;",b.render_private_forest_source(batch))
        self.assertNotIn(sha.encode(),source)
        if os.getenv("ARM11_CC"):
            b.verify_scene_forest_arm11(bound,os.environ["ARM11_CC"])
        self.assertFalse(b.bind_level_stats_payload(batch,(layout,layout),sha).level_stats_payload)
        self.assertFalse(b.bind_level_stats_payload(batch,(layout,),"0"*64).level_stats_payload)
        for wrong in ((0x020002ed,68,12,20),(0x020002ed,64,12,12),(0x020002ed,64,12,22)):
            with self.assertRaisesRegex(WorldPlanError,"invalid_event_layout"):
                b.render_private_forest_source(replace(bound,level_stats_payload=wrong))

    def test_private_export_refuses_overwrite_and_has_no_original_identities(self):
        g,_,o=sample()
        batch=b.bind_forest(g,**o)
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"private.c"
            with patch.object(b,"bind_original_root_pack",return_value=batch):
                self.assertIs(b.generate_private_forest_source(Path("fixture"),out),batch)
                before=out.read_bytes()
                self.assertIn(b"cup_root_pack_materialize_structure",before)
                self.assertNotIn(b"resources.assets",before)
                self.assertNotIn(b"Authored",before)
                with self.assertRaises(FileExistsError):
                    b.generate_private_forest_source(Path("fixture"),out)
                self.assertEqual(out.read_bytes(),before)

    def test_transform_failure_labels_are_distinct(self):
        for issue,change in (
            ("transform_typetree_unverified",lambda s:s.update(status="typetree_error")),
            ("authored_root_order_missing",lambda s:s["fields"].pop("m_RootOrder")),
            ("authored_root_order_not_int32",lambda s:s["fields"].update(m_RootOrder=False)),
        ):
            g=fixture()
            change(next(r for r in g["objects"] if r["path_id"]==61))
            with self.subTest(issue=issue),self.assertRaisesRegex(WorldPlanError,issue):
                build_plan(g)
