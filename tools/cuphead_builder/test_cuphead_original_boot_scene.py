from types import SimpleNamespace as Row
import unittest

from tools.cuphead_builder import cuphead_original_boot_scene as boot


def edge(field,pid,kind,status="resolved_local",**extra):
    return dict(field=field,path_id=pid,status=status,target_type=kind,**extra)


def fake_scene():
    return {"scene":{"build_index":0,"serialized_level":"level0"},"serialized_file":"level0",
            "graph_issues":[],"objects":[
        dict(type="GameObject",path_id=4,fields={"m_IsActive":False},
             references=[edge("/m_Component/1/component",10,"MonoBehaviour")]),
        dict(type="MonoBehaviour",path_id=10,fields={"m_Enabled":0},status="script_header",
             references=[edge("/m_GameObject",4,"GameObject"),
                         edge("/m_Script",99,"MonoScript","resolved_external",target_file="sharedassets0.assets")])]}


def table(name,entries):
    return Row(name=name,rows=entries)


def index(name,record):
    return Row(table=table(name,[]),row=record)


def method(name,signature=b"\x20\x00\x01",static=False):
    return Row(Name=name,Signature=signature,Flags=Row(mdStatic=static,mdAbstract=False),
               ImplFlags=Row(miManaged=True,miIL=True),Rva=1)


class OriginalBootSceneTests(unittest.TestCase):
    def test_boot_uses_exact_scene_and_bidirectional_component_slot(self):
        graph=fake_scene()
        script=("Assembly-CSharp","Example","Bootstrap")
        sources={("sharedassets0.assets",99):script,("level0",99):("Other","Wrong","Wrong")}
        (item,)=boot.script_rows(graph,sources)
        self.assertEqual(item["script"],script)
        self.assertEqual(item["enabled"],0)
        self.assertIs(item["owner_active"],False)
        graph["scene"]["build_index"]=12
        with self.assertRaisesRegex(boot.BootSceneError,"boot_scene_wrong_player_build_index"):
            boot.script_rows(graph,sources)
        graph["scene"]["build_index"]=0
        graph["objects"][0]["references"].clear()
        with self.assertRaisesRegex(boot.BootSceneError,"boot_scene_unbound_script_slot"):
            boot.script_rows(graph,sources)

    def test_missing_script_scope_stays_unbound_rather_than_using_local_id(self):
        graph=fake_scene()
        script_edge=graph["objects"][1]["references"][1]
        script_edge.pop("target_type")
        script_edge["status"]="unresolved_external"
        (item,)=boot.script_rows(graph,{("level0",99):("Assembly-CSharp","Example","Bootstrap")})
        self.assertIsNone(item["script"])

    def test_lifecycle_candidates_pin_raw_methods_without_faking_dispatch(self):
        base_awake=method("Awake")
        derived_awake=method("Awake")
        coroutine=method("Start",b"\x20\x00\x12\x05")
        base=Row(TypeNamespace="Example",TypeName="Base",MethodList=[Row(row=base_awake)],Extends=None)
        derived=Row(TypeNamespace="Example",TypeName="Bootstrap",MethodList=[Row(row=derived_awake),Row(row=coroutine)],
                    Extends=index("TypeDef",base))
        types=Row(TypeDef=table("TypeDef",[base,derived]),MethodDef=table("MethodDef",[base_awake,derived_awake,coroutine]))
        resolve=boot.type_methods(types)
        status,items=resolve(("Assembly-CSharp","Example","Bootstrap"))
        self.assertEqual(status,"game_type_found")
        self.assertEqual([x["method"] for x in items],[0x06000002,0x06000003,0x06000001])
        self.assertEqual([x["plain_instance_void"] for x in items],[True,False,True])
        self.assertEqual(resolve(("Other.dll","Example","Bootstrap")),("external_assembly",[]))

    def test_runtime_init_candidate_requires_exact_unity_scope_and_static_void(self):
        hook=method("Initialize",b"\x00\x00\x01",True)
        ref=Row(TypeNamespace="UnityEngine",TypeName="RuntimeInitializeOnLoadMethodAttribute")
        ctor=Row(Class=index("TypeRef",ref),Name=".ctor",Signature=b"\x20\x00\x01")
        attr=Row(Parent=index("MethodDef",hook),Type=index("MemberRef",ctor),Value=b"\x01\x00\x00\x00")
        types=Row(MethodDef=table("MethodDef",[hook]),CustomAttribute=table("CustomAttribute",[attr]))
        resolver=lambda *_:(None,None,"UnityEngine.CoreModule")
        self.assertEqual(boot.managed_startup_hooks(types,resolver)[0]["method"],0x06000001)
        with self.assertRaisesRegex(boot.BootSceneError,"boot_scene_runtime_init_wrong_scope"):
            boot.managed_startup_hooks(types,lambda *_:(None,None,"Other.Module"))
        hook.Flags.mdStatic=False
        with self.assertRaisesRegex(boot.BootSceneError,"boot_scene_runtime_init_wrong_method"):
            boot.managed_startup_hooks(types,resolver)

    def test_private_boot_forest_materializes_exact_native_receiver(self):
        import copy
        import os
        from tools.cuphead_builder.cuphead_first_awake_proof import AWAKE,OWNER,START
        from tools.cuphead_builder.cuphead_prefab_engine_abi import probe_native_prefab_engine_sizes
        from tools.cuphead_builder.cuphead_stage_forest_binding import render_private_forest_source,verify_scene_forest_arm11
        from tools.cuphead_builder.test_cuphead_stage_world_plan import fixture

        graph=fixture()
        graph.update(serialized_file="level0",scene={"build_index":0,"serialized_level":"level0"})
        script=next(row for row in graph["objects"] if row["type"]=="MonoBehaviour")
        script["fields"]["m_Enabled"]=1
        script["references"].append(edge("/m_Script",99,"MonoScript","resolved_external",
                                         file_id=1,target_file="sharedassets0.assets"))
        sources={("sharedassets0.assets",99):("Assembly-CSharp.dll","","CupheadStartScene")}
        item,=boot.script_rows(graph,sources)
        item.update(lookup="game_type_found",candidate_methods=[
            dict(message=event,method=token,declaring_type=OWNER,plain_instance_void=True)
            for event,token in (("Awake",AWAKE),("Start",START))])
        digest="a"*64
        receipt={"schema":"cuphead-original-boot-scene-v1","scene":graph["scene"],
            "scripts":[item],"runtime_init_candidates":[],"original_assembly_sha256":digest}
        layout={"assembly_sha256":digest,"authoritative_component":{
            "abi":"cuphead-arm32-source-component-v1","assembly":"Assembly-CSharp.dll",
            "assembly_sha256":digest,"inherits_verified_engine_monobehaviour":True,
            "namespace":"","class":"CupheadStartScene","typedef_token":OWNER,"instance_payload_bytes":16}}
        sizes=probe_native_prefab_engine_sizes()
        batch,receiver=boot.bind_native_boot_scene(graph,sources,receipt,layout,engine_sizes=sizes)
        self.assertEqual((batch.roots,len(batch.owners),len(batch.components),receiver),(2,4,5,1))
        self.assertEqual(batch.components[receiver],(0,OWNER,16))
        source=render_private_forest_source(batch,boot_receiver=receiver)
        self.assertIn(b"cup_boot_scene_forest_contract = {0u,",source)
        self.assertNotIn(b"cup_root_pack_forest_contract",source)
        self.assertNotIn(b"cup_aot_",source)
        owner=next(row for row in graph["objects"] if row["path_id"]==20)
        for slot,key,pid,enabled in ((2,"GUILayer",80,1),(3,"FlareLayer",81,0)):
            owner["references"].append(edge(f"/m_Component/{slot}/component",pid,key,file_id=0))
            graph["objects"].append(dict(type=key,path_id=pid,status="decoded",
                fields={"m_Enabled":enabled},references=[edge("/m_GameObject",20,"GameObject",file_id=0)]))
        legacy,first=boot.bind_native_boot_scene(graph,sources,receipt,layout,engine_sizes=sizes)
        self.assertEqual(legacy.legacy_layers,((2,0x02ffffec,1),(3,0x02ffffed,0)))
        self.assertEqual(first,receiver)
        if os.getenv("ARM11_CC"):
            verify_scene_forest_arm11(legacy,os.environ["ARM11_CC"],boot_receiver=first)
        with self.assertRaisesRegex(ValueError,"unverified_native_receiver"):
            render_private_forest_source(batch,boot_receiver=0)
        if os.getenv("ARM11_CC"):
            verify_scene_forest_arm11(batch,os.environ["ARM11_CC"],boot_receiver=receiver)
        authored={"m_Enabled":1,"orthographic":True,"orthographic size":5.0,"field of view":60.0,
                  "near clip plane":0.25,"far clip plane":1024.0,"m_Depth":-0.0,
                  "m_CullingMask":{"m_Bits":0xffffffff},"m_ClearFlags":2,"m_TargetDisplay":0,
                  "m_BackGroundColor":{"r":0.25,"g":0.5,"b":0.75,"a":1.0},
                  "m_NormalizedViewPortRect":{"x":0.0,"y":0.0,"width":1.0,"height":1.0},
                  "m_TargetTexture":{"m_FileID":0,"m_PathID":0}}
        for slot,key,pid,fields in ((4,"Camera",82,authored),(5,"AudioListener",83,{"m_Enabled":0})):
            owner["references"].append(edge(f"/m_Component/{slot}/component",pid,key,file_id=0))
            graph["objects"].append(dict(type=key,path_id=pid,status="decoded",fields=fields,
                references=[edge("/m_GameObject",20,"GameObject",file_id=0)]))
        from tools.cuphead_builder.cuphead_opening_camera_forest import render_words
        private={("level0",82):render_words(authored)}
        with self.assertRaisesRegex(ValueError,"boot_camera_source_missing"):
            boot.bind_native_boot_scene(graph,sources,receipt,layout,engine_sizes=sizes)
        view,first=boot.bind_native_boot_scene(graph,sources,receipt,layout,engine_sizes=sizes,private_camera=private)
        self.assertEqual(view.camera_rows,((4,(1,1,0x40a00000,0x42700000,0x3e800000,
                                                0x44800000,0x80000000,0xffffffff)),))
        self.assertEqual(view.listener_rows,((5,0),))
        self.assertEqual(view.boot_camera_render,(4,(2,0,0,0,0,
            (0x3e800000,0x3f000000,0x3f400000,0x3f800000),(0,0,0x3f800000,0x3f800000))))
        authored["m_TargetTexture"]["m_FileID"]=1
        with self.assertRaisesRegex(ValueError,"camera_render_target"):
            render_words(authored)
        authored["m_TargetTexture"]["m_FileID"]=0
        emitted=render_private_forest_source(view,boot_receiver=first)
        self.assertIn(b"const CupBootCameraRenderSource cup_boot_camera_render_source",emitted)
        self.assertIn(b"cup_u_publish_camera_state",emitted)
        self.assertIn(b"cup_u_publish_audio_listener_enabled",emitted)
        if os.getenv("ARM11_CC"):
            verify_scene_forest_arm11(view,os.environ["ARM11_CC"],boot_receiver=first)
        authored["near clip plane"]=float("nan")
        with self.assertRaisesRegex(ValueError,"scene_view_not_finite_float"):
            boot.bind_native_boot_scene(graph,sources,receipt,layout,engine_sizes=sizes)
        authored["near clip plane"]=0.25
        item["enabled"]=0
        with self.assertRaisesRegex(ValueError,"start_not_enabled"):
            boot.bind_native_boot_scene(graph,sources,receipt,layout,engine_sizes=sizes)
        item["enabled"]=1
        inactive=copy.deepcopy(graph)
        inactive["objects"][0]["fields"]["m_IsActive"]=False
        with self.assertRaisesRegex(ValueError,"start_not_active"):
            boot.bind_native_boot_scene(inactive,sources,receipt,layout,engine_sizes=sizes)
        with self.assertRaisesRegex(ValueError,"wrong_native_receiver_layout"):
            boot.bind_native_boot_scene(graph,sources,receipt,dict(layout,assembly_sha256="b"*64),
                                        engine_sizes=sizes)
