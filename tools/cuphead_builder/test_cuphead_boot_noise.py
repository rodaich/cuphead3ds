import os
from types import SimpleNamespace
from pathlib import Path
import unittest

from tools.cuphead_builder.cuphead_boot_noise_source import noise_slot,source_noise_prefab
from tools.cuphead_builder.cuphead_boot_noise_probe_fixture import verify_noise_clone

class BootNoiseTests(unittest.TestCase):
    def test_typed_source_and_slot_never_accept_unrelated_components(self):
        from tools.cuphead_builder.test_cuphead_startup_prefab_source import ref
        base=("a.assets",1)
        target=("b.assets",2)
        script=("b.assets",8)
        rows={base:{"status":"script_generated","references":[
                        ref("/noiseHandler",2,"MonoBehaviour","b.assets")]},
              target:{"status":"script_header","references":[ref("/m_GameObject",3,"GameObject"),
                                                            ref("/m_Script",8,"MonoScript")]},
              ("b.assets",3):{"type":"GameObject","references":[ref("/m_Component/0/component",2,"MonoBehaviour")]}}
        meta={"m_AssemblyName":"Assembly-CSharp.dll","m_Namespace":"","m_ClassName":"AudioNoiseHandler"}
        api=SimpleNamespace(resolver=SimpleNamespace(load_node=lambda *location:rows[location]),
                            read=lambda key:meta if key==script else {})
        self.assertEqual(source_noise_prefab(api,base),
                         {"component":target,"owner":("b.assets",3),"type_tag":0x020003ce})
        meta["m_Namespace"]="Other"
        with self.assertRaisesRegex(ValueError,"wrong_prefab_script"):
            source_noise_prefab(api,base)
        field={"owner_token":"0x020003ed","symbol":"Cuphead::noiseHandler",
               "object_size":16,"offset":8,"signature_hex":"06128f38"}
        layout={"fields":{"0x0400170b":field},"object_sizes":{"0x020003ed":16}}
        self.assertEqual(noise_slot(layout),(16,8))
        field["offset"]=9
        with self.assertRaisesRegex(ValueError,"wrong_native_slot"):
            noise_slot(layout)

    def test_original_leaf_intake_requires_exact_owners_and_root(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from tools.cuphead_builder.cuphead_boot_noise_structure import authored_audio,authored_leaf,CURVES,inventory_summary,source_topology,topology_summary
        from tools.cuphead_builder.cuphead_stage_audio_source_state import FLAGS,FLOATS,SINT
        from tools.cuphead_builder.test_cuphead_startup_prefab_source import ref
        with TemporaryDirectory() as tmp:
            data=Path(tmp)
            source=data/"resources.assets"
            source.write_bytes(b"controlled")
            scope=lambda pid:(source.name,pid)
            build=lambda kind,edges:dict(type=kind,status="decoded",references=edges)
            slots=[ref(f"/m_Component/{i}/component",i+2,k)
                   for i,k in enumerate(("Transform","AudioSource","MonoBehaviour"))]
            owner=ref("/m_GameObject",1,"GameObject")
            null=lambda key:dict(field=key,file_id=0,path_id=0,status="null")
            nodes={scope(1):build("GameObject",slots),scope(2):build("Transform",[owner,null("/m_Father")]),
                   scope(3):build("AudioSource",[owner,null("/m_audioClip"),null("/OutputAudioMixerGroup")]),
                   scope(4):build("MonoBehaviour",[owner])}
            transform={"m_Father":{"m_FileID":0,"m_PathID":0},"m_Children":[],
                       "m_LocalPosition":{"x":-0.0,"y":0.0,"z":0.0},
                       "m_LocalRotation":{"x":0.0,"y":0.0,"z":0.0,"w":1.0},
                       "m_LocalScale":{"x":1.0,"y":1.0,"z":1.0}}
            curve={"m_Curve":[],"m_PreInfinity":0,"m_PostInfinity":0,"m_RotationOrder":0}
            audio={**dict.fromkeys(FLAGS,False),**dict.fromkeys(SINT,0),**dict.fromkeys(FLOATS,0.0),
                   **dict.fromkeys(CURVES,curve)}
            trees={scope(1):{"m_Name":"Fixture","m_Layer":1,"m_Tag":0,"m_IsActive":True},scope(2):transform,scope(3):audio}
            api=SimpleNamespace(resolver=SimpleNamespace(load_node=lambda *loc:nodes[loc]),
                                read=lambda key:trees[key],reader=lambda key:(source,object()))
            receipt={"owner":scope(1),"component":scope(4)}
            with patch("tools.cuphead_builder.cuphead_boot_noise_structure.script_header",
                       return_value={"m_Enabled":True}):
                self.assertEqual(inventory_summary(api,receipt,[{"scope":scope(1)}]),
                                 (3,1,1,0,1,1,0,0,0,0,0))
                slots.append(ref("/m_Component/3/component",5,"OtherEngineType"))
                nodes[scope(5)]=build("OtherEngineType",[owner])
                self.assertEqual(inventory_summary(api,receipt,[]),(4,0,1,0,1,1,0,0,1,0,0))
                with self.assertRaisesRegex(ValueError,"noise_leaf_unverified_component_inventory"):
                    authored_leaf(api,data,receipt)
                slots[-1]=ref("/m_Component/3/component",3,"AudioSource")
                with self.assertRaisesRegex(ValueError,"noise_leaf_unverified_component_inventory"):
                    inventory_summary(api,receipt,[])
                slots.pop()
                result=authored_leaf(api,data,receipt)
                self.assertEqual(result["spatial"][0]["pose"][0][0],0x80000000)
                self.assertEqual(result["audio"][0]["links"]["clip"]["status"],"authored_null")
                transform["m_Children"]=[{}]
                with self.assertRaisesRegex(ValueError,"noise_leaf_unverified_root_transform"):
                    authored_leaf(api,data,receipt)
                transform["m_Children"]=[{"m_FileID":0,"m_PathID":7}]
                slots.append(ref("/m_Component/3/component",5,"AudioSource"))
                nodes[scope(2)]["references"].append(ref("/m_Children/0",7,"Transform"))
                nodes[scope(5)]=nodes[scope(3)].copy()
                nodes[scope(6)]=build("GameObject",[ref("/m_Component/0/component",7,"Transform")])
                nodes[scope(7)]=build("Transform",[ref("/m_GameObject",6,"GameObject"),ref("/m_Father",2,"Transform")])
                trees.update({scope(5):audio,scope(6):trees[scope(1)],scope(7):{**transform,"m_Children":[]}})
                subtree=authored_leaf(api,data,receipt)
                self.assertEqual(subtree["spatial"][1]["parent"],0)
                self.assertEqual([row["slot"] for row in subtree["audio"]],[1,3])
                # Unsupported child is not materialized; its exact stock class
                # can be reported without names/paths or discarding the two audio rows.
                nodes[scope(6)]["references"].append(ref("/m_Component/1/component",8,"AudioListener"))
                nodes[scope(8)]=build("AudioListener",[ref("/m_GameObject",6,"GameObject")])
                evidence=source_topology(api,data,receipt)
                self.assertEqual(topology_summary(evidence),[[4,82,114,82],[4,81]])
                self.assertEqual([r["slot"] for r in authored_audio(api,data,evidence)],[1,3])
                with self.assertRaisesRegex(ValueError,"noise_leaf_unverified_component_inventory"):
                    authored_leaf(api,data,receipt)
                nodes[scope(6)]["references"].pop()
                # Source-scoped manager class, not a generic second script.
                nodes[scope(6)]["references"].append(ref("/m_Component/1/component",8,"MonoBehaviour"))
                nodes[scope(8)]=build("MonoBehaviour",[ref("/m_GameObject",6,"GameObject"),
                                                       ref("/m_Script",9,"MonoScript")])
                nodes[scope(9)]=build("MonoScript",[])
                trees[scope(9)]={"m_AssemblyName":"Assembly-CSharp.dll","m_Namespace":"",
                                 "m_ClassName":"AudioManagerComponent"}
                manager=authored_leaf(api,data,receipt)
                self.assertEqual(manager["manager"],{"slot":5,"enabled":1})
                self.assertEqual(manager["kinds"][1],["Transform","AudioManagerComponent"])
                trees[scope(9)]["m_AssemblyName"]="Wrong.dll"
                with self.assertRaisesRegex(ValueError,"noise_leaf_unverified_component_inventory"):
                    authored_leaf(api,data,receipt)
                nodes[scope(6)]["references"].pop()
                nodes[scope(7)]["references"][1]=ref("/m_Father",11,"Transform")
                with self.assertRaisesRegex(ValueError,"noise_leaf_unverified_root_transform"):
                    authored_leaf(api,data,receipt)
                nodes[scope(7)]["references"][1]=ref("/m_Father",2,"Transform")
                nodes[scope(3)]["references"][0]=ref("/m_GameObject",9,"GameObject")
                with self.assertRaisesRegex(ValueError,"noise_leaf_unverified_component_owner"):
                    authored_leaf(api,data,receipt)

    def test_private_boot_audio_plan_refuses_wrong_asset_kind_or_slot(self):
        from tools.cuphead_builder.cuphead_boot_noise_structure import native_audio_asset_plan
        structure={"kinds":[["Transform","AudioSource","MonoBehaviour"]],
                   "audio":[{"slot":1,"scalars":[0]*9,"curves":[[0]*4]*4}]}
        manifest={"sources":[[0,1,1,2]],"assets":[["private.assets",3,"AudioClip"],
                                                ["private.assets",4,"AudioMixerGroupController"]]}
        generated=native_audio_asset_plan(structure,manifest)
        self.assertIn("cup_boot_noise_audio_restore_plan",generated)
        self.assertNotIn("private.assets",generated)
        with self.assertRaisesRegex(ValueError,"noise_asset_unresolved_source"):
            native_audio_asset_plan(structure,{**manifest,"sources":[[0,1,2,1]]})
        with self.assertRaisesRegex(ValueError,"noise_asset_unverified_source_slots"):
            native_audio_asset_plan(structure,{**manifest,"sources":[[0,2,1,2]]})

    def test_manager_authored_lists_preserve_order_nulls_and_raw_values(self):
        from tools.cuphead_builder.cuphead_boot_noise_manager import authored_lists
        null={"m_FileID":0,"m_PathID":0}
        sound={"m_FileID":0,"m_PathID":9}
        def bind(pointer,kind):
            if pointer==null: return None
            if pointer==sound and kind=="AudioSource": return 12
            raise ValueError("wrong controlled source")
        row={"audio":sound,"noLoop":False,"originalVolume":-0.0}
        blank={"audio":null,"noLoop":True}
        group={"sources":[row,blank,row],"trigger":0,"key":"MiXeD","activatedManually":False,
               "emissionTransform":null,"volume":-0.0}
        tree={"channel":1,"autoplayBGM":True,"autoplayBGMPlaylist":False,
              "bgmSources":[blank,row],"bgmAlternates":[],"sounds":[group],"bgmPlaylist":[]}
        got=authored_lists(tree,bind)
        self.assertEqual(got["bgmAlternates"],[])
        self.assertEqual([v["audio_slot"] for v in got["bgmSources"]],[None,12])
        self.assertEqual([v["audio_slot"] for v in got["sounds"][0]["sources"]],[12,None,12])
        self.assertEqual(got["sounds"][0]["key"],"MiXeD")
        self.assertEqual(got["sounds"][0]["volume"],0x80000000)
        self.assertIsNone(got["sounds"][0]["emission_slot"])
        with self.assertRaisesRegex(ValueError,"wrong controlled source"):
            authored_lists({**tree,"bgmSources":[{**row,"audio":{"m_FileID":1,"m_PathID":9}}]},bind)
        with self.assertRaisesRegex(ValueError,"boot_noise_manager_wrong_list"):
            authored_lists({**tree,"bgmAlternates":None},bind)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_leaf_materializes_authored_order_pose_flags_and_all_curves(self):
        from tools.cuphead_builder.cuphead_boot_noise_structure import native_plan,verify_arm11
        spatial={"parent":None,"rect":False,"transform_slot":2,"active":1,"layer":1,"name":"Fixture",
                 "pose":[[0x80000000,0,0],[0,0,0,0x3f800000],[0x3f800000]*3]}
        audio={"slot":1,"scalars":(2,32,0,0x80000000,0x3f800000,0,0,0,0),
               "curves":[[1,0,0,0,0,0x80000000,0x7f800000,0xff800000],*([[0,0,0,0]]*3)]}
        record={"schema":"cuphead-boot-noise-tree-v2",
                "kinds":[["MonoBehaviour","AudioSource","Transform","AudioSource"],["Transform","AudioSource"]],
                "enabled":0,"actor_slot":0,
                "spatial":[spatial,{**spatial,"parent":0,"transform_slot":0,"name":"Child"}],
                "audio":[audio,{**audio,"slot":3,"scalars":(1,33,0,0,0x3f800000,0,0,0,0)},
                               {**audio,"slot":5,"curves":[[0,0,0,0]]*4}]}
        with self.assertRaisesRegex(ValueError,"noise_leaf_wrong_structure"):
            native_plan({**record,"kinds":[["MonoBehaviour","Transform","Transform"],["Transform"]]},4,4,12)
        with self.assertRaisesRegex(ValueError,"noise_leaf_wrong_state"):
            native_plan({**record,"audio":list(reversed(record["audio"]))},4,4,12)
        verify_arm11(native_plan(record,4,4,12),os.environ["ARM11_CC"])
        if os.getenv("CUPHEAD_PRIVATE_AUDIT"):
            from tools.cuphead_builder.cuphead_arm11_aot import read_methods
            from tools.cuphead_builder.cuphead_boot_noise_awake import emit
            from tools.cuphead_builder.cuphead_boot_noise_selection_native import verify_native_selection
            root=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])
            source=next(p for p in (root/"CUPHEAD-MANAGED-METHODS.jsonl",root/"methods.jsonl") if p.is_file())
            methods=read_methods(source,"Assembly-CSharp.dll")
            for slot in (1,3):
                verify_native_selection(emit(methods)+native_plan(record,4,4,12),record,slot,
                                        os.environ["ARM11_CC"])
            with self.assertRaisesRegex(ValueError,"boot_audio_original_slot_unverified"):
                verify_native_selection(emit(methods)+native_plan(record,4,4,12),record,5,
                                        os.environ["ARM11_CC"])
        group_record={**record,"manager":{"slot":6,"enabled":1},
                      "kinds":[record["kinds"][0],[*record["kinds"][1],"AudioManagerComponent"]]}
        with self.assertRaisesRegex(ValueError,"noise_leaf_wrong_manager_abi"):
            native_plan(group_record,4,4,12)
        with self.assertRaisesRegex(ValueError,"noise_leaf_wrong_manager_slot"):
            native_plan({**group_record,"manager":{"slot":4,"enabled":1}},4,4,12,80)
        verify_arm11(native_plan(group_record,4,4,12,80),os.environ["ARM11_CC"])
        from tools.cuphead_builder.cuphead_boot_noise_manager import compile_group_plan,emit_group_plan,emit_source_storage
        authored={"channel":-2,"autoplayBGM":0,"autoplayBGMPlaylist":1,"bgmSources":[],"bgmAlternates":[],
                  "bgmPlaylist":[{"sources":[],"key":"","trigger":0,"emission_slot":None}],
                  "sounds":[{"sources":[{"audio_slot":3,"noLoop":1,"originalVolume":0x80000000},
                                        {"audio_slot":None,"noLoop":0},{"audio_slot":3,"noLoop":0}],
                             "key":"M💡", "trigger":-1,"emission_slot":4,"volume":0x80000000}]}
        spans,channel,a,b,src,groups,keys=compile_group_plan(group_record,authored)
        self.assertEqual((spans,channel,a,b),(((0,0),(0,0),(0,1),(1,1)),0xfffffffe,0,1))
        self.assertEqual(src,((3,1,1,0x80000000,0,0),(0xffffffff,0,0,0,0,0),(3,0,0,0,0,0)))
        self.assertEqual(groups,(((0,3),(0,3),0xffffffff,17,4,0,0,0,0x80000000),
                                 ((3,0),(3,0),0,1,0xffffffff,0,0,0,0)))
        self.assertEqual(keys,(ord("M"),0xd83d,0xdca1))
        bad={**authored,"bgmSources":[{"audio_slot":4,"noLoop":1}]}
        with self.assertRaisesRegex(ValueError,"boot_noise_manager_bad_native_plan"):
            compile_group_plan(group_record,bad)
        native=native_plan(group_record,4,4,12,80)
        layout=emit_source_storage((12,0,4,8,9,10))
        verify_arm11(native+emit_group_plan(group_record,authored)+layout,
                     os.environ["ARM11_CC"],group_plan=True,source_storage=True)
        empty={**authored,"sounds":[],"bgmPlaylist":[]}
        verify_arm11(native+emit_group_plan(group_record,empty)+layout,
                     os.environ["ARM11_CC"],group_plan=True,source_storage=True)
        if os.getenv("CUPHEAD_PRIVATE_AUDIT"):
            from tools.cuphead_builder.cuphead_boot_noise_selection_native import emit_source_lists
            tests=[
                {"path":("bgmSources",),"size":0,"capacity":0,"version_bits":3,"backing_identity":1,"shared_empty":True},
                {"path":("bgmAlternates",),"size":0,"capacity":0,"version_bits":8,"backing_identity":1,"shared_empty":True},
                {"path":("sounds",0,"sources"),"size":3,"capacity":4,"version_bits":9,"backing_identity":2,"shared_empty":False},
                {"path":("bgmPlaylist",0,"sources"),"size":0,"capacity":0,"version_bits":0,"backing_identity":3,"shared_empty":False},
            ]
            list_proof=emit_source_lists(tests,group_record,authored)
            verify_native_selection(emit(methods)+native+emit_group_plan(group_record,authored)+layout,
                                    group_record,3,os.environ["ARM11_CC"],list_proof=list_proof)
            with self.assertRaisesRegex(ValueError,"boot_audio_source_list_plan_unverified"):
                emit_source_lists(tests[:-1],group_record,authored)
            from tools.cuphead_builder.cuphead_boot_noise_selection_native import emit_manager_snapshot
            from tools.cuphead_builder.cuphead_boot_noise_manager import emit_manager_snapshot_layout
            manager_tests=tests[:2]+[
                {"path":(k,),"size":1,"capacity":4,"version_bits":0,"backing_identity":i,"shared_empty":False}
                for k,i in (("sounds",4),("bgmPlaylist",5))]+tests[2:]
            no_emission={**authored,"sounds":[{**authored["sounds"][0],"emission_slot":None}]}
            meta=emit_manager_snapshot_layout(((80,28,32,36,40,44,48,49),(28,0,4,8,12,16,20,21,24)))
            prepared=emit(methods)+native+emit_group_plan(group_record,no_emission)+layout+meta
            snapshot=emit_manager_snapshot(manager_tests,group_record,no_emission)
            verify_native_selection(prepared,group_record,3,os.environ["ARM11_CC"],list_proof=snapshot)
            from tools.cuphead_builder.cuphead_boot_audio_set_channels import emit as emit_channels,routes
            group_refs=[("resources.assets",i+10,"AudioMixerGroupController") for i in range(17)]
            mixer_ref={"status":"resolved_local","identity":group_refs[9]}
            mix_rows=[{"slot":1,"mixer":mixer_ref},{"slot":3,"mixer":{"status":"explicit_null","identity":None}},
                      {"slot":5,"mixer":mixer_ref}]
            for channel,expected in ((-2,8),(1,9)):
                manager={**no_emission,"channel":channel}
                _,_,_,writes=routes(group_refs,mix_rows,group_record,manager)
                self.assertEqual(writes,((3,expected),))
                channel_snapshot=emit_manager_snapshot(manager_tests,group_record,manager)
                channel_code=emit_channels(group_refs,mix_rows,group_record,manager)
                channel_base=emit(methods)+native+emit_group_plan(group_record,manager)+layout+meta
                verify_native_selection(channel_base,group_record,3,os.environ["ARM11_CC"],
                                        list_proof=channel_snapshot+channel_code)
            from tools.cuphead_builder.cuphead_boot_noise_source_init import emit_observed_true_profile
            from tools.cuphead_builder.cuphead_boot_noise_source_init import emit as emit_init
            for has_clip in (0,1):
                verify_native_selection(prepared+emit_init(methods),group_record,3,os.environ["ARM11_CC"],
                                        list_proof=snapshot+emit_observed_true_profile({3:(0,has_clip)}))
            with self.assertRaisesRegex(ValueError,"boot_audio_source_init_live_profile_unverified"):
                emit_observed_true_profile({3:(1,1)})
            from tools.cuphead_builder.cuphead_boot_noise_group_init import ascii_case_identity,verify_bodies
            from tools.cuphead_builder.cuphead_boot_noise_group_init import emit as emit_group_init
            verify_bodies(methods)
            self.assertTrue(ascii_case_identity("a_1"))
            self.assertFalse(ascii_case_identity("A_1"))
            self.assertFalse(ascii_case_identity("é"))
            ascii_auth={**no_emission,"sounds":[{**no_emission["sounds"][0],"key":"scoped"}],
                        "bgmPlaylist":[{**no_emission["bgmPlaylist"][0],"key":"scoped"}]}
            ascii_plan=emit(methods)+native+emit_group_plan(group_record,ascii_auth)+layout+meta+emit_init(methods)
            group_body=emit_manager_snapshot(manager_tests,group_record,ascii_auth)
            verify_native_selection(ascii_plan,group_record,3,os.environ["ARM11_CC"],
                                    list_proof=group_body+emit_observed_true_profile({3:(0,1)})+emit_group_init())
            from tools.cuphead_builder.cuphead_boot_audio_awake_prefix import (
                connect_group_hooks,emit as emit_awake_prefix,emit_base_entry,expected_entries,verify_awake_archive)
            verify_awake_archive(methods)
            self.assertEqual(expected_entries(ascii_auth),((0,1),))
            self.assertEqual(expected_entries({**ascii_auth,"sounds":[]}),((0,0),))
            with self.assertRaisesRegex(ValueError,"boot_audio_dict_keys_unverified"):
                expected_entries(no_emission)
            hooked=connect_group_hooks(emit_group_init(),emit_awake_prefix(ascii_auth,52)+emit_base_entry(methods))
            base=methods[0x0600095f]
            with self.assertRaisesRegex(ValueError,"boot_prefab_exact_base_awake_unverified"):
                emit_base_entry({**methods,0x0600095f:{**base,"is_virtual":False}})
            verify_native_selection(ascii_plan,group_record,3,os.environ["ARM11_CC"],
                list_proof=group_body+emit_channels(group_refs,mix_rows,group_record,ascii_auth)+
                           emit_observed_true_profile({3:(0,1)})+hooked)
            from tools.cuphead_builder.cuphead_boot_audio_event_sites import (
                original_routes,emit_registration,emit_completion_contract_test,verify_loader_completion_archive)
            verify_loader_completion_archive(methods)
            original_tail=methods[0x06008665]
            edited=list(original_tail["instructions"])
            edited[102]={**edited[102],"operand":edited[107]["offset"]}
            with self.assertRaisesRegex(ValueError,"boot_audio_loader_completion_unverified"):
                verify_loader_completion_archive({**methods,0x06008665:{**original_tail,"instructions":edited}})
            test_completion=emit_completion_contract_test()
            sites=[]
            for index,(method,_,accessor) in enumerate(original_routes(methods)):
                callback=methods[0x06000000|method]
                if index==3:
                    sites.append((0x04001574,0x06000000|method,callback["signature_hex"],
                                  "predicate_list",0x02f002b1))
                    continue
                add=methods[0x06000000|accessor]["instructions"]
                field=0x04000000|add[0]["operand"]["rid"]
                cast=add[8]["operand"]
                tag=0x02f002b2 if cast["table"]=="TypeRef" else 0x02000000|cast["rid"]
                sites.append((field,0x06000000|method,callback["signature_hex"],
                              "audio" if index<25 else "scene",tag))
            empty_scope=[(0,1)]*26
            self.assertEqual((ascii_auth["autoplayBGM"],ascii_auth["autoplayBGMPlaylist"]),(0,1))
            registration=emit_registration(sites,ascii_auth,empty_scope)
            with self.assertRaisesRegex(ValueError,"boot_audio_event_registration_unverified"):
                emit_registration(sites,ascii_auth,[(1,1)]+empty_scope[1:])
            verify_native_selection(ascii_plan,group_record,3,os.environ["ARM11_CC"],
                list_proof=group_body+emit_channels(group_refs,mix_rows,group_record,ascii_auth)+
                           emit_observed_true_profile({3:(0,1)})+hooked+registration+test_completion)
            both={**ascii_auth,"autoplayBGM":1}
            both_snapshot=emit_manager_snapshot(manager_tests,group_record,both)
            both_source=emit(methods)+native+emit_group_plan(group_record,both)+layout+meta+emit_init(methods)
            both_reg=emit_registration(sites,both,[(0,1)]*25+[(0,2)])
            verify_native_selection(both_source,group_record,3,os.environ["ARM11_CC"],
                list_proof=both_snapshot+emit_channels(group_refs,mix_rows,group_record,both)+
                           emit_observed_true_profile({3:(0,1)})+hooked+both_reg+test_completion)
            from tools.cuphead_builder.cuphead_boot_audio_bgm import emit as emit_bgm,emit_test as test_bgm
            bgm=emit_bgm(methods)
            verify_native_selection(both_source,group_record,3,os.environ["ARM11_CC"],
                list_proof=both_snapshot+emit_channels(group_refs,mix_rows,group_record,both)+
                           emit_observed_true_profile({3:(0,1)})+hooked+both_reg+bgm+test_bgm(both))
            manual={**both,"bgmPlaylist":[{**both["bgmPlaylist"][0],"activatedManually":1}]}
            manual_source=emit(methods)+native+emit_group_plan(group_record,manual)+layout+meta+emit_init(methods)
            verify_native_selection(manual_source,group_record,3,os.environ["ARM11_CC"],
                list_proof=emit_manager_snapshot(manager_tests,group_record,manual)+
                           emit_channels(group_refs,mix_rows,group_record,manual)+
                           emit_observed_true_profile({3:(0,1)})+hooked+both_reg+bgm+test_bgm(manual))
        from tools.cuphead_builder.cuphead_boot_noise_structure import verify_authored_audio
        import json
        # Startup passes through a private JSON receipt on the real CI path.
        verify_authored_audio(json.loads(json.dumps(record["audio"])),os.environ["ARM11_CC"])

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_sound_group_constructor_uses_two_independent_mono_source_lists(self):
        from tools.cuphead_builder.cuphead_boot_noise_manager import (
            emit_sound_group_constructor,verify_sound_group_constructor)
        ctor=emit_sound_group_constructor(28,(12,0,4,8,9,10))
        verify_sound_group_constructor(ctor,28,12,os.environ["ARM11_CC"])

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_manager_constructor_publishes_distinct_empty_group_lists(self):
        from tools.cuphead_builder.cuphead_boot_noise_manager import emit_manager_constructor,verify_manager_constructor
        shape=(64,36,40,44,45)
        with self.assertRaisesRegex(ValueError,"boot_noise_manager_ctor_layout_unverified"):
            emit_manager_constructor((64,36,36,44,45))
        verify_manager_constructor(emit_manager_constructor(shape),shape,os.environ["ARM11_CC"])

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_noise_clone_updates_field_and_retains_world_pose_and_membership(self):
        verify_noise_clone("",os.environ["ARM11_CC"])

    @unittest.skipUnless(os.getenv("ARM11_CC") and os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires ARM11 compiler and private original body")
    def test_actual_archived_noise_awake_runs_before_reparent(self):
        from tools.cuphead_builder.cuphead_boot_noise_awake import emit
        from tools.cuphead_builder.cuphead_arm11_aot import read_methods
        root=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])
        candidates=(root/"CUPHEAD-MANAGED-METHODS.jsonl",root/"methods.jsonl")
        source=next((p for p in candidates if p.is_file()),None)
        self.assertIsNotNone(source)
        verify_noise_clone("#define ORIGINAL_NOISE_AWAKE 1\n"+emit(read_methods(source,"Assembly-CSharp.dll")),os.environ["ARM11_CC"])


class OriginalSourceInitializationTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("ARM11_CC") and os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires archived original and ARM11 compiler")
    def test_original_nondeferred_path_preserves_clip_gate_and_volume_bits(self):
        from tools.cuphead_builder.cuphead_arm11_aot import read_methods
        from tools.cuphead_builder.cuphead_boot_noise_source_init import INIT,verify_body,verify_nondeferred
        root=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])
        src=next(p for p in (root/"methods.jsonl",root/"CUPHEAD-MANAGED-METHODS.jsonl") if p.is_file())
        game=read_methods(src,"Assembly-CSharp.dll")
        with self.assertRaisesRegex(ValueError,"boot_audio_source_init_body_unverified"):
            verify_body({**game,INIT:{**game[INIT],"signature_hex":"200001"}})
        verify_nondeferred(game,(12,0,4,8,9,10),os.environ["ARM11_CC"])



class OriginalSourceListRemoveTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("ARM11_CC") and os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires archived original Mono and ARM11 compiler")
    def test_original_remove_at_shifts_exclusively_owned_source_backing(self):
        from tools.cuphead_builder.cuphead_arm11_aot import read_methods
        from tools.cuphead_builder.cuphead_boot_noise_source_remove import verify_native,verify_archived_mono
        root=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])
        src=next(p for p in (root/"methods.jsonl",root/"CUPHEAD-MANAGED-METHODS.jsonl") if p.is_file())
        original=read_methods(src,"mscorlib.dll")
        method=0x06000d4e
        with self.assertRaisesRegex(ValueError,"boot_audio_source_remove_mono_unverified"):
            verify_archived_mono({**original,method:{**original[method],"signature_hex":"200001"}})
        verify_native(original,os.environ["ARM11_CC"])


class OriginalMixerGroupLinksTests(unittest.TestCase):
    def test_preserves_order_and_nulls_and_refuses_wrong_mixer(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from tools.cuphead_builder import cuphead_boot_audio_mixer_resource as audio
        from tools.cuphead_builder.cuphead_prefab_sprite_links import Link

        mixer=("resources.assets",5,"AudioMixerController")
        master=("resources.assets",6,"AudioMixerGroupController")
        other=("resources.assets",7,"AudioMixerController")
        root=object()
        resources=SimpleNamespace(resolver=object(),reader=lambda node:(root,None),
                                  read=lambda node:{"m_AudioMixer":mixer})
        def typed(path,pointer,classes,resolver):
            self.assertIs(root,path)
            self.assertIs(resolver,resources.resolver)
            if pointer is None:
                return Link("explicit_null")
            if pointer[2] not in classes:
                return Link("wrong_target_class")
            return Link("resolved_local",pointer)

        groups={name:None for name in audio.GROUP_NAMES}
        groups["_master"]=master
        groups["_noise"]=master
        tree={"mixer":mixer,"audioGroups":groups}
        with patch.object(audio,"follow_serialized_mixer_class",side_effect=typed), \
             patch.object(audio,"verified_mixer_group",side_effect=lambda l,r:l):
            returned,slots=audio.group_links(resources,root,tree)
            self.assertEqual(returned,mixer)
            self.assertEqual([i for i,g in enumerate(slots) if g==master],[0,13])
            groups["_noiseShortterm"]=other
            with self.assertRaisesRegex(ValueError,"boot_mixer_group_graph_unverified"):
                audio.group_links(resources,root,tree)
            groups["_noiseShortterm"]=None
            resources.read=lambda node:{"m_AudioMixer":other}
            with self.assertRaisesRegex(ValueError,"boot_mixer_group_wrong_owner"):
                audio.group_links(resources,root,tree)
            groups.pop("_noiseShortterm")
            with self.assertRaisesRegex(ValueError,"boot_mixer_authored_group_shape_unverified"):
                audio.group_links(resources,root,tree)


class OriginalAudioPredicateListTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("ARM11_CC") and os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires archived original and ARM11 compiler")
    def test_original_predicate_buffer_doubles_and_preserves_entries(self):
        from tools.cuphead_builder.cuphead_arm11_aot import read_methods
        from tools.cuphead_builder.cuphead_boot_audio_predicate_list import verify_archive,verify_native
        root=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])
        audit=next(p for p in (root/"CUPHEAD-MANAGED-METHODS.jsonl",root/"methods.jsonl") if p.is_file())
        verify_archive(read_methods(audit,"Assembly-CSharp.dll"))
        verify_native(os.environ["ARM11_CC"])


class OriginalAudioEventSitesTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT"),"requires archived original")
    def test_original_audio_routes_include_predicate_before_multicast_and_conditional_scene(self):
        from tools.cuphead_builder.cuphead_arm11_aot import read_methods
        from tools.cuphead_builder.cuphead_boot_audio_event_sites import ADD_EVENTS,original_routes
        root=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])
        audit=next(p for p in (root/"CUPHEAD-MANAGED-METHODS.jsonl",root/"methods.jsonl") if p.is_file())
        game=read_methods(audit,"Assembly-CSharp.dll")
        actual=original_routes(game)
        self.assertEqual(actual[:2],((0xc54,0x151,0xbe5),(0xc5f,0x151,0xbe7)))
        self.assertEqual(actual[3],(0xc69,0x5eb,0x5ec))
        self.assertEqual(actual[-2:],((0xc54,0x151,0x443a),(0xc5f,0x151,0x443a)))
        with self.assertRaisesRegex(ValueError,"boot_audio_events_body_unverified"):
            original_routes({**game,ADD_EVENTS:{**game[ADD_EVENTS],"is_static":True}})
