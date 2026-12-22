from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.cuphead_builder import cuphead_prepare_local_title as local


class LocalTitleTests(unittest.TestCase):
    def setUp(self):
        temporary=TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root=Path(temporary.name).resolve()
        self.game=root/"game"
        self.data=self.game/"Cuphead_Data"
        (self.data/"Managed").mkdir(parents=True)
        (self.data/"globalgamemanagers").write_bytes(b"test")
        (self.data/"Managed/Assembly-CSharp.dll").write_bytes(b"test")
        self.bundles=root/"separate-bundles"
        self.bundles.mkdir()
        self.output=root/"output"
        self.methods=root/"methods.jsonl"
        self.assembly=self.data/"Managed/Assembly-CSharp.dll"
        self.method={"assembly":self.assembly.name,"assembly_sha256":local.file_sha(self.assembly),
                     "metadata_token":"0x06000001"}
        self.methods.write_text(json.dumps(self.method)+"\n",encoding="ascii")

    def title_structure(self,args):
        self.assertEqual(Path(args[0]),self.data)
        self.assertEqual(Path(args[args.index("--bundle-root")+1]),self.bundles)
        Path(args[args.index("--private-page-dir")+1]).mkdir()
        return 0

    def title_preload(self,args):
        self.assertEqual(Path(args[0]),self.data)
        self.assertEqual(Path(args[args.index("--bundle-root")+1]),self.bundles)
        self.assertTrue(Path(args[args.index("--private-sd-pages")+1]).is_dir())
        title=Path(args[args.index("--private-sd-title")+1])
        for name in ("bundles","music"):
            (title/name).mkdir(parents=True)
        (title/"title-pages.bin").write_bytes(b"fixture pages")
        Path(args[args.index("--private-sd-inventory")+1]).write_bytes(b"fixture inventory")
        music=Path(args[args.index("--private-music-pcm")+1])
        music.mkdir()
        (music/"music-0000.pcm16").write_bytes(b"fixture PCM")
        (music/"music-catalog.c").write_bytes(b"fixture music catalog")
        Path(args[args.index("--private-audio-clip-type")+1]).write_text(json.dumps({
            "schema":"cuphead-title-audio-clip-type-v1","method":0x06000b5d,"serialized_class":83,
            "game_element_ref":0x01000002,"clip_definition":0x02000002,"object_definition":0x02000003,
        }),encoding="ascii")
        (music/"music-0000.c").write_text("/* native inputs stay private */",encoding="ascii")
        (title/"music/music-0000.pcm16").write_bytes(b"fixture PCM")
        return 0

    def test_uses_original_local_sources_and_outputs_only_prep(self):
        with patch.object(local.structure,"main",side_effect=self.title_structure), \
             patch.object(local.preload,"main",side_effect=self.title_preload) as preload, \
             patch.object(local.scan,"scan_managed_assemblies") as scan:
            receipt=local.prepare(self.game,self.output,bundle_root=self.bundles,methods=self.methods)
        self.assertFalse(receipt["azahar_boot_verified"])
        self.assertFalse(receipt["startup_linked"])
        self.assertEqual(Path(preload.call_args.args[0][1]).name,"original-game-methods.jsonl")
        scan.assert_not_called()
        self.assertTrue((self.output/"status.json").is_file())
        self.assertTrue((self.output/"private/music/music-0000.c").is_file())
        self.assertFalse((self.output/"private/music/music-0000.pcm16").exists())
        self.assertFalse(list(self.output.rglob("*.3dsx")))

    def test_accepts_relative_parent_without_relaxing_source_boundary(self):
        with patch.object(local.Path,"cwd",return_value=self.game), \
             patch.object(local.structure,"main",side_effect=self.title_structure), \
             patch.object(local.preload,"main",side_effect=self.title_preload):
            local.prepare(self.game,Path("../output"),bundle_root=self.bundles,methods=self.methods)
            self.assertTrue((self.output/"status.json").is_file())
            for output in ("../game/forbidden","../absent/../unsafe"):
                with self.subTest(output=output), self.assertRaisesRegex(local.LocalTitleError,"local_input"):
                    local.prepare(self.game,Path(output),bundle_root=self.bundles,methods=self.methods)

    def test_output_refuses_symlink_even_before_parent_traversal(self):
        alias=self.game/"alias"
        try:
            alias.symlink_to(self.bundles,target_is_directory=True)
        except (NotImplementedError,OSError):
            self.skipTest("directory symlinks unavailable")
        with patch.object(local.Path,"cwd",return_value=self.game):
            with self.assertRaisesRegex(local.LocalTitleError,"local_input"):
                local.prepare(self.game,Path("alias/../../output"),bundle_root=self.bundles,methods=self.methods)
        self.assertFalse(self.output.exists())

    def test_refuses_legacy_wrong_or_mixed_cached_audits_before_asset_work(self):
        for rows in ([self.method | {"assembly_sha256": "0"*64}],
                     [{k:v for k,v in self.method.items() if k!="assembly_sha256"}],
                     [self.method, self.method | {"metadata_token":"0x06000002","assembly_sha256":"f"*64}],
                     [self.method,self.method]):
            with self.subTest(rows=rows), patch.object(local.structure,"main") as structure:
                self.methods.write_text("".join(json.dumps(row)+"\n" for row in rows),encoding="ascii")
                with self.assertRaisesRegex(local.LocalTitleError,"managed_methods"):
                    local.prepare(self.game,self.output,bundle_root=self.bundles,methods=self.methods)
                self.assertFalse(self.output.exists())
                structure.assert_not_called()

    def test_rolls_back_if_installed_dll_changes_during_preparation(self):
        def changed(args):
            result=self.title_preload(args)
            self.assembly.write_bytes(b"other installation")
            return result
        with patch.object(local.structure,"main",side_effect=self.title_structure), \
             patch.object(local.preload,"main",side_effect=changed):
            with self.assertRaisesRegex(local.LocalTitleError,"managed_methods"):
                local.prepare(self.game,self.output,bundle_root=self.bundles,methods=self.methods)
        self.assertFalse(self.output.exists())

    def test_scans_locally_if_missing_audit_and_rolls_back_partial_output(self):
        def scan(managed,output,*,assembly_filename):
            self.assertEqual(managed,self.data/"Managed")
            self.assertEqual(assembly_filename,self.assembly.name)
            (output/"methods.jsonl").write_text("fixture",encoding="ascii")
            return dict(dnfile_available=True,dncil_available=True,methods_with_il=1,il_dump="methods.jsonl",
                        assemblies=[{"sha256":local.file_sha(self.assembly)}])
        with patch.object(local.structure,"main",side_effect=self.title_structure), \
             patch.object(local.preload,"main",return_value=1) as preload, \
             patch.object(local.scan,"scan_managed_assemblies",side_effect=scan):
            with self.assertRaisesRegex(local.LocalTitleError,"title_preload"):
                local.prepare(self.game,self.output,bundle_root=self.bundles)
        self.assertEqual(Path(preload.call_args.args[0][1]).name,"methods.jsonl")
        self.assertFalse(self.output.exists())

    def test_existing_output_is_not_removed_and_failure_prints_no_path(self):
        self.output.mkdir()
        marker=self.output/"keep"
        marker.write_text("existing",encoding="ascii")
        with redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(local.main([str(self.game),"--output",str(self.output),
                                         "--bundle-root",str(self.bundles)]),1)
        self.assertEqual(marker.read_text(),"existing")
        self.assertIn("phase=local_output prepared=false",stdout.getvalue())
        self.assertNotIn(str(self.output),stdout.getvalue())

    def test_opening_stages_only_real_page_output_and_keeps_shader_units_private(self):
        for pages in (True,False):
            with self.subTest(pages=pages):
                self.opening_prep(pages=pages, missing_unit=False)

    def test_opening_refuses_reported_success_with_missing_shader_unit(self):
        for unit in ("pica-source","shader-identity-source","blur-shader-identity-source","blur-draw-bindings"):
            with self.subTest(unit=unit):
                self.opening_prep(pages=True,missing_unit=unit)

    def test_opening_refuses_missing_mesh_symbol_for_verified_empty_scene(self):
        self.opening_prep(pages=False,missing_unit=False,missing_mesh=True)

    def test_opening_requires_explicit_toolchain_before_writing(self):
        with self.assertRaisesRegex(local.LocalTitleError,"local_input"):
            local.prepare(self.game,self.output,bundle_root=self.bundles,methods=self.methods,
                          prepare_opening=True,arm11_cc="arm-none-eabi-gcc")
        self.assertFalse(self.output.exists())

    def test_original_start_methods_require_linked_settings_modules_before_output(self):
        managed=self.game/"Cuphead_Data"/"Managed"
        for name in local.SETTINGS_IO_MODULES[:-1]:
            (managed/name).write_bytes(b"fixture")
        with patch.object(local,"snapshot_game_methods") as scan:
            with self.assertRaisesRegex(local.LocalTitleError,"startup_settings_modules"):
                local.prepare(self.game,self.output,bundle_root=self.bundles,methods=self.methods,
                              prepare_opening=True,arm11_cc="cc",picasso="picasso",
                              link_opening_core=True,link_startup_methods=True)
            scan.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_opening_runtime_remains_an_explicit_private_relocatable(self):
        self.opening_prep(pages=False,missing_unit=False,link_core=True)

    def test_opening_runtime_cannot_claim_success_without_private_object(self):
        self.opening_prep(pages=False,missing_unit=False,link_core=True,missing_object=True)

    def test_opening_runtime_options_require_opening_link(self):
        for kwargs in ({"link_opening_core":True},{"levels_receipt":Path("unused")},{"link_startup_methods":True},
                       {"observe_original_levels":True},
                       {"prepare_opening":True,"arm11_cc":"cc","picasso":"picasso","link_opening_core":True,
                        "observe_original_levels":True,"levels_receipt":Path("unused")}):
            with self.subTest(kwargs=kwargs),self.assertRaisesRegex(local.LocalTitleError,"local_input"):
                local.prepare(self.game,self.output,bundle_root=self.bundles,methods=self.methods,**kwargs)
        self.assertFalse(self.output.exists())

    def test_levels_opt_in_reaches_the_private_link_with_same_install(self):
        self.opening_prep(pages=False,missing_unit=False,link_core=True,observe=True)

    def test_levels_observation_uses_only_a_successful_profile(self):
        from tools.cuphead_builder import cuphead_levels_mono_runtime_probe as probe

        profiles=[]
        def run(args):
            self.assertEqual(Path(args[0]),self.game)
            profiles.append(args[2])
            Path(args[4]).write_text("private fixture",encoding="ascii")
            return int(len(profiles)==1)

        with patch.object(local.sys,"platform","win32"),patch.object(local.struct,"calcsize",return_value=8), \
             patch.object(probe,"inputs",return_value=(self.game/"mono.dll",self.assembly,None)), \
             patch.object(probe,"architecture",return_value="x64"),patch.object(probe,"main",side_effect=run):
            used=local.observe_levels(self.game,self.game.parent)
        self.assertEqual(profiles,["v2.0.50727","v4.0.30319"])
        self.assertEqual(used.name,"levels-observed-1.json")

    def test_levels_refuses_unsupported_host_or_arch_before_loading_mono(self):
        from tools.cuphead_builder import cuphead_levels_mono_runtime_probe as probe

        for platform in ("linux","win32"):
            with self.subTest(platform=platform),patch.object(local.sys,"platform",platform), \
                 patch.object(local.struct,"calcsize",return_value=8), \
                 patch.object(probe,"inputs",return_value=(self.game/"mono.dll",self.assembly,None)), \
                 patch.object(probe,"architecture",return_value="x86"),patch.object(probe,"main") as run, \
                 patch.object(local.structure,"main") as structure:
                with self.assertRaisesRegex(local.LocalTitleError,"opening_levels"):
                    local.prepare(self.game,self.output,bundle_root=self.bundles,methods=self.methods,
                                  prepare_opening=True,arm11_cc="arm-none-eabi-gcc",picasso="picasso",
                                  link_opening_core=True,observe_original_levels=True)
                run.assert_not_called()
                structure.assert_not_called()
                self.assertFalse(self.output.exists())

    def test_levels_rejects_failed_or_missing_receipt_before_asset_work(self):
        from tools.cuphead_builder import cuphead_levels_mono_runtime_probe as probe

        for result in (1,0):
            with self.subTest(result=result),patch.object(local.sys,"platform","win32"), \
                 patch.object(local.struct,"calcsize",return_value=8), \
                 patch.object(probe,"inputs",return_value=(self.game/"mono.dll",self.assembly,None)), \
                 patch.object(probe,"architecture",return_value="x64"), \
                 patch.object(probe,"main",return_value=result) as run, \
                 patch.object(local.structure,"main") as structure:
                with self.assertRaisesRegex(local.LocalTitleError,"opening_levels"):
                    local.prepare(self.game,self.output,bundle_root=self.bundles,methods=self.methods,
                                  prepare_opening=True,arm11_cc="arm-none-eabi-gcc",picasso="picasso",
                                  link_opening_core=True,observe_original_levels=True)
                self.assertEqual(run.call_count,2 if result else 1)
                structure.assert_not_called()
                self.assertFalse(self.output.exists())

    def opening_prep(self,*,pages,missing_unit,missing_mesh=False,link_core=False,missing_object=False,observe=False):
        import json
        from tools.cuphead_builder import cuphead_original_boot_scene as boot
        from tools.cuphead_builder import cuphead_start_fx_shader_source as shaders
        from tools.cuphead_builder import cuphead_local_opening_link as link
        from tools.cuphead_builder import cuphead_title_update as title_update
        from tools.cuphead_builder import cuphead_stage_timing as stage_timing
        from tools.cuphead_builder import cuphead_title_audio_completion as audio_complete
        from tools.cuphead_builder import cuphead_title_audio_cache as audio_cache
        from tools.cuphead_builder import cuphead_title_audio_operations as audio_operations
        from tools.cuphead_builder import cuphead_title_audio_iterator as audio_iterator
        from tools.cuphead_builder import cuphead_boot_asset_loader as asset_loader
        from tools.cuphead_builder import cuphead_boot_asset_databases as asset_databases

        output=self.output/("with-pages" if pages else "no-pages")
        self.output.mkdir(exist_ok=True)

        def boot_source(args):
            self.assertEqual(Path(args[0]),self.data)
            self.assertEqual(Path(args[args.index("--bundle-root")+1]),self.bundles)
            for option in ("output","native-source","sprite-native-source"):
                Path(args[args.index("--private-"+option)+1]).write_bytes(b"fixture")
            root=Path(args[args.index("--private-page-dir")+1])
            root.mkdir()
            (root/"boot-page-catalog.c").write_bytes(b"private fixture")
            (root/"boot-textures.json").write_text(json.dumps({
                "build_index":0,"texture_dimensions":[["fixture",[1,1]]] if pages else [],
                "texture_links":[["fixture",None,None]] if pages else [],
            }),encoding="ascii")
            if pages:
                (root/"boot-pages.bin").write_bytes(b"fixture opening pages")
            elif not missing_mesh:
                (root/"boot-page-meshes.c").write_bytes(b"private empty mesh fixture")
            return 0

        def shader_source(args):
            self.assertEqual(Path(args[0]),self.data)
            self.assertEqual(json.loads(Path(args[1]).read_text(encoding="ascii")),self.method)
            self.assertEqual(args[args.index("--picasso")+1],"picasso")
            for option in local.OPENING_PROGRAMS:
                if option!=missing_unit:
                    Path(args[args.index("--private-"+option)+1]).write_bytes(b"private fixture")
            return 0

        def link_runtime(data,methods,units,private,cc,nm,*,screen_fx_source,levels_receipt,include_startup_methods,scene_sources,opening_empty_meshes):
            self.assertEqual(data,self.data)
            self.assertEqual(Path(methods).name,"original-game-methods.jsonl")
            self.assertEqual({u.name for u in units},{n for n in local.OPENING_PROGRAMS.values() if n.endswith(".c")})
            self.assertEqual((cc,nm),("arm-none-eabi-gcc","test-nm"))
            self.assertIsNone(screen_fx_source)
            if observe:
                self.assertEqual(levels_receipt.parent,Path(methods).parent)
                self.assertEqual(levels_receipt.read_bytes(),b"private receipt fixture")
            else:
                self.assertIsNone(levels_receipt)
            self.assertFalse(include_startup_methods)
            self.assertEqual({p.name for p in scene_sources},{
                "boot-scene.c","boot-sprites.c","boot-page-catalog.c","title-source.c","title-update.c","boot-time.c","title-clip-type.c","title-clip-completion.c","title-clip-cache.c","title-clip-operations.c","title-clip-iterator.c","boot-asset-loader.c","boot-asset-databases.c",
                "title-sprites.c","title-preload-names.c","title-bundle-catalog.c","title-page-catalog.c",
                "music-catalog.c","music-0000.c",
                *({"boot-page-meshes.c"} if not pages else set()),
            })
            self.assertEqual(opening_empty_meshes,not pages)
            if not missing_object:
                (private/link.OUTPUT).write_bytes(b"private test object")
            return {"resolved":24,"pending":[link.LEVELS,link.SAMPLERS],"system_imports":7}

        def prepare():
            return local.prepare(self.game,output,bundle_root=self.bundles,methods=self.methods,
                                 prepare_opening=True,arm11_cc="arm-none-eabi-gcc",picasso="picasso",
                                 link_opening_core=link_core,arm11_nm="test-nm",observe_original_levels=observe)

        def observe_levels(root,scratch):
            self.assertEqual(root,self.game)
            path=scratch/"levels-observed-0.json"
            path.write_bytes(b"private receipt fixture")
            return path

        with patch.object(local,"observe_levels",side_effect=observe_levels) as observer, \
             patch.object(local.structure,"main",side_effect=self.title_structure), \
             patch.object(local.preload,"main",side_effect=self.title_preload), \
             patch.object(boot,"main",side_effect=boot_source), \
             patch.object(shaders,"main",side_effect=shader_source), \
             patch.object(title_update,"source",return_value="/* fixture */"), \
             patch.object(stage_timing,"opening_time_source",return_value="/* private clock fixture */"), \
             patch.object(audio_complete,"source",return_value="/* private completion fixture */"), \
             patch.object(audio_cache,"source",return_value="/* private cache fixture */"), \
             patch.object(audio_iterator,"source",return_value="/* private iterator fixture */"), \
             patch.object(asset_loader,"source",return_value="/* private loader fixture */"), \
             patch.object(asset_databases,"source",return_value="/* private DB fixture */"), \
             patch.object(audio_operations,"source",return_value="/* private operation fixture */"), \
             patch.object(link,"build",side_effect=link_runtime):
            if missing_unit or missing_mesh or missing_object:
                phase="opening_shaders" if missing_unit else ("opening_runtime" if missing_object else "opening_scene")
                with self.assertRaisesRegex(local.LocalTitleError,phase):
                    prepare()
                self.assertFalse(output.exists())
                return
            receipt=prepare()
            self.assertEqual(observer.call_count,int(observe))
        self.assertFalse(list(output.rglob("levels-observed-*.json")))
        self.assertTrue(receipt["opening_prepared"])
        self.assertEqual(receipt["opening_pages_staged"],pages)
        self.assertFalse(receipt["startup_linked"])
        self.assertFalse(receipt["azahar_boot_verified"])
        self.assertEqual((output/"sd"/local.BOOT_PAGE_SD).exists(),pages)
        for name in ("opening-vertex.c","opening-shader-identity.c","blur-source.c",
                     "blur-render.c","blur-dxbc.json","blur-vertex.c","blur-fragment.c",
                     "blur-shader-identity.c","blur-draw.c"):
            self.assertTrue((output/"private/opening"/name).is_file(),name)
        self.assertFalse((output/"private/opening/pages/boot-pages.bin").exists())
        self.assertEqual((output/"private/opening/pages/boot-page-meshes.c").is_file(),not pages)
        self.assertFalse(list((output/"sd").rglob("*.c")))
        self.assertFalse(list((output/"sd").rglob("*.o")))
        self.assertEqual((output/"private/opening"/link.OUTPUT).exists(),link_core)
        self.assertEqual("opening_core_relocatable" in receipt,link_core)

    def test_screen_fx_observation_is_bound_to_assembly_bundle_and_exact_members(self):
        import json
        source={"source_sha":"a"*64,"bundle_sha":"b"*64,"textures":[
            ("0041",4,4,1,"CAB-test",5),("0042",4,4,1,"CAB-test",6)]}
        receipt=self.methods.with_name("screen-fx-order.private.json")
        expected=[["CAB-test",6],["CAB-test",5]]
        base={"source_sha":source["source_sha"],"bundle_sha":source["bundle_sha"],
              "ordered_cab_path_ids":expected}
        def read(**changes):
            receipt.write_text(json.dumps({**base,**changes}),encoding="ascii")
            return local.screen_fx_order_for_source(receipt,source)
        self.assertEqual(read(),(("CAB-test",6),("CAB-test",5)))
        for mismatch in ({"source_sha":"c"*64},{"bundle_sha":"d"*64},
                         {"ordered_cab_path_ids":[expected[0]]},
                         {"ordered_cab_path_ids":[expected[0],expected[0]]},
                         {"ordered_cab_path_ids":[["CAB-test",True],expected[1]]}):
            with self.subTest(mismatch=mismatch), self.assertRaises(ValueError):
                read(**mismatch)

    def test_screen_fx_requires_both_private_receipt_and_decoder(self):
        with self.assertRaisesRegex(local.LocalTitleError,"local_input"):
            local.prepare(self.game,self.output,bundle_root=self.bundles,methods=self.methods,
                          prepare_opening=True,arm11_cc="arm-none-eabi-gcc",picasso="picasso",
                          screen_fx_order=self.methods)
        self.assertFalse(self.output.exists())
