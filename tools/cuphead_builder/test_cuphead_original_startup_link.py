import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from tools.cuphead_builder import cuphead_original_startup_link as link


def elf_header(kind=1, machine=40, version=5):
    r=bytearray(52)
    r[:7]=b"\x7fELF\x01\x01\x01"
    struct.pack_into("<HHII",r,16,kind,machine,1,0x10000 if kind==2 else 0)
    struct.pack_into("<I",r,36,version<<24)
    return bytes(r)


class OriginalStartupLinkTests(unittest.TestCase):
    def inputs(self,root):
        assembly=root/"Assembly-CSharp.dll"
        assembly.write_bytes(b"synthetic original identity")
        files={}
        for role in link.ROLES:
            files[role]=root/(role+".o")
            files[role].write_bytes(elf_header())
        boot=root/"boot-scene.json"
        boot.write_text(json.dumps(dict(schema="cuphead-original-boot-scene-v1",
                                        original_assembly_sha256=link.digest(assembly),
                                        scene={"build_index":0,"serialized_level":"level0"})),encoding="utf-8")
        fx=root/link.SCREEN_FX_SD.name
        fx.write_bytes(b"synthetic BC3 catalog payload")
        title_sd={}
        for name,data in (("bundles/atlas_demo",b"atlas"),("bundles/music_demo",b"track"),
                          ("music/music-0000.pcm16",b"\0\0")):
            target=root/"title"/name
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
            title_sd[name]=[len(data),link.digest(target)]
        receipt=root/link.TITLE_SD_RECEIPT
        receipt.write_text(json.dumps(dict(schema=link.TITLE_SD_SCHEMA,assembly_sha256=link.digest(assembly),
                                           files=title_sd)),encoding="utf-8")
        manifest=dict(title_sd_sha256=link.digest(receipt),schema=link.SCHEMA,assembly_sha256=link.digest(assembly),boot_scene_sha256=link.digest(boot),
                      opening_page_archive_sha256=None,title_page_archive_sha256=None,
                      opening_screen_fx_sha256=link.digest(fx),objects={role:link.digest(obj) for role,obj in files.items()})
        (root/"original-startup.json").write_text(json.dumps(manifest),encoding="utf-8")
        return assembly,files,manifest

    def test_local_inventory_round_trip_and_no_overwrite(self):
        from tools.cuphead_builder.cuphead_prepare_startup import prepare
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            assembly,files,entry=self.inputs(root)
            target=root/"original-startup.json"
            target.unlink()
            with patch.object(link,"validate_roles") as check:
                prepare(root,assembly,"nm")
                check.assert_called_once_with(files,"nm",title_pages=False)
            self.assertEqual(json.loads(target.read_text()),entry)
            self.assertEqual(link.load_inputs(root,assembly)[0],files)
            with self.assertRaisesRegex(link.StartupLinkError,"manifest_exists"):
                prepare(root,assembly,"nm")

    def test_local_inventory_refuses_incomplete_build(self):
        from tools.cuphead_builder.cuphead_prepare_startup import prepare
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            assembly,files,_=self.inputs(root)
            target=root/"original-startup.json"
            target.unlink()
            with patch.object(link,"validate_roles",side_effect=link.StartupLinkError("bad_symbols")):
                with self.assertRaisesRegex(link.StartupLinkError,"bad_symbols"):
                    prepare(root,assembly,"nm")
            (root/"title/music/music-0000.pcm16").write_bytes(b"xx")
            with patch.object(link,"validate_roles"):
                with self.assertRaisesRegex(link.StartupLinkError,"wrong_title_sd_asset"):
                    prepare(root,assembly,"nm")
            files["runtime"].unlink()
            with self.assertRaisesRegex(link.StartupLinkError,"inputs=runtime"):
                prepare(root,assembly,"nm")
            self.assertFalse(target.exists())

    def archive_paths(self,root,assembly):
        files,archives=link.load_inputs(root,assembly)
        return files,{key:archives[key] for key in ("opening","title","screen_fx")}

    def test_title_inventory_refuses_unsafe_missing_or_wrong_edition_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            assembly,_,manifest=self.inputs(root)
            receipt=root/link.TITLE_SD_RECEIPT
            data=json.loads(receipt.read_text())
            for source,dest in (("bundles/atlas_demo","bundles/../escape"),
                                ("music/music-0000.pcm16","music/music-0001.pcm16"),
                                ("bundles/music_demo","bundles/atlas_DEMO")):
                changed={**data,"files":dict(data["files"])}
                changed["files"][dest]=changed["files"].pop(source)
                receipt.write_text(json.dumps(changed))
                with self.assertRaisesRegex(link.StartupLinkError,"invalid_title_sd_inventory"):
                    link.load_title_sd(root,link.digest(assembly),link.digest(receipt))
            receipt.write_text(json.dumps(data))
            with self.assertRaisesRegex(link.StartupLinkError,"invalid_title_sd_inventory"):
                link.load_title_sd(root,"b"*64,link.digest(receipt))
            with self.assertRaisesRegex(link.StartupLinkError,"invalid_title_sd_inventory"):
                link.load_title_sd(root,link.digest(assembly),"c"*64)

    def test_sdk_and_portable_core_partition_is_disjoint(self):
        units=link.sdk_units()
        native={p.name for p in units if p.parent==link.NATIVE}
        self.assertEqual(native,link.PLATFORM_ONLY)
        self.assertFalse(set(units)&set(link.sources(link.NATIVE)))
        self.assertNotIn(link.PRIVATE_CAMERA_UNIT,units)
        self.assertEqual(set(link.sdk_units(private=True))-set(units),{link.PRIVATE_PIPELINE_UNIT,link.PRIVATE_STARTUP_CAMERA_UNIT,link.PRIVATE_CAMERA_UNIT,link.PRIVATE_EFFECTS_UNIT,link.PRIVATE_EFFECT_TARGETS_UNIT,link.PLATFORM/"cuphead_opening_targets_3ds.c"})
        self.assertIn(link.PLATFORM/"cuphead_title_pica_session.c",units)
        self.assertIn(link.PLATFORM/"cuphead_title_offscreen_3ds.c",units)
        self.assertIn(link.PLATFORM/"cuphead_original_startup_adapter_3ds.c",units)
        self.assertIn(link.PLATFORM/"cuphead_startup_platform_owner_3ds.c",units)
        self.assertIn(link.PLATFORM/"cuphead_start_fx_file_3ds.c",units)
        self.assertNotIn(link.NATIVE/"cuphead_boot_camera_reset.c",units)
        self.assertNotIn(link.NATIVE/"cuphead_boot_renderer_setup.c",units)
        self.assertNotIn(link.NATIVE/"cuphead_title_preload_names.c",units)

    def test_sdk_control_compiles_production_sources_without_linking_private_entries(self):
        ctru,portlibs,output=map(Path,("ctru","portlibs","output"))
        args=("arm-none-eabi-gcc",("-march=armv6k",),ctru,portlibs,output,{})
        with patch.object(link.subprocess,"run") as cc:
            control=link.compile_sdk_units(*args,diagnostic=True,test_entry=True)
        compiled=[call.args[0][-3] for call in cc.call_args_list]
        self.assertEqual(compiled,list(link.sdk_units(private=True)))
        self.assertTrue(all("-D__3DS__" in call.args[0] for call in cc.call_args_list))
        with patch.object(link,"invoke") as cc:
            production=link.compile_sdk_units(*args)
        self.assertEqual([call.args[0][-3] for call in cc.call_args_list],compiled)
        omitted={link.PRIVATE_PIPELINE_UNIT.stem,link.PRIVATE_STARTUP_CAMERA_UNIT.stem,link.PRIVATE_CAMERA_UNIT.stem,link.PRIVATE_EFFECTS_UNIT.stem,link.PRIVATE_EFFECT_TARGETS_UNIT.stem,"cuphead_opening_targets_3ds","cuphead_opening_rt_state_3ds",
                 "cuphead_original_startup_adapter_3ds"}
        self.assertEqual(set(production)-set(control),{output/(x+".o") for x in omitted})

    def test_missing_inputs_cannot_produce_fallback_or_touch_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            output=root/"private"
            with self.assertRaisesRegex(link.StartupLinkError,"startup_missing_or_invalid_private_manifest"):
                link.build(root,root/"Assembly-CSharp.dll",output,root)
            self.assertFalse(output.exists())

    def test_screen_fx_is_mandatory_before_sdk_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            assembly,_,manifest=self.inputs(root)
            fx=root/link.SCREEN_FX_SD.name
            fx.unlink()
            with self.assertRaisesRegex(link.StartupLinkError,"startup_missing_opening_screen_fx"):
                link.load_inputs(root,assembly)
            manifest["opening_screen_fx_sha256"]=None
            (root/"original-startup.json").write_text(json.dumps(manifest),encoding="utf-8")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_invalid_opening_screen_fx_receipt"):
                link.load_inputs(root,assembly)

    def test_private_opening_page_archive_is_manifest_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            assembly,files,manifest=self.inputs(root)
            pages=root/link.BOOT_PAGE_ARCHIVE
            pages.write_bytes(b"synthetic archive")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_unlisted_opening_page_archive"):
                link.load_inputs(root,assembly)
            expected=link.digest(pages)
            manifest["opening_page_archive_sha256"]=expected
            (root/"original-startup.json").write_text(json.dumps(manifest),encoding="utf-8")
            self.assertEqual(self.archive_paths(root,assembly),(files,{"opening":expected,"title":None,"screen_fx":manifest["opening_screen_fx_sha256"]}))
            staged=root/"staged"
            link.stage_boot_page_archive(pages,expected,staged)
            self.assertEqual(staged.read_bytes(),pages.read_bytes())
            staged.unlink()
            pages.write_bytes(b"wrong archive")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_wrong_opening_page_archive"):
                link.stage_boot_page_archive(pages,expected,staged)
            self.assertFalse(staged.exists())
            pages.unlink()
            pages.symlink_to(assembly)
            with self.assertRaisesRegex(link.StartupLinkError,"startup_missing_opening_page_archive"):
                link.load_inputs(root,assembly)

    def test_builder_stages_archive_at_original_sd_path_and_receipts_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Hosted Windows TEMP can use the 8.3 profile spelling. Use the
            # canonical staged root, as prepare-opening does, not the alias.
            root=Path(tmp).resolve()
            assembly,_,manifest=self.inputs(root)
            archive=root/link.BOOT_PAGE_ARCHIVE
            archive.write_bytes(b"synthetic private page payload")
            title=root/link.TITLE_PAGE_ARCHIVE
            title.write_bytes(b"synthetic title page payload")
            manifest["opening_page_archive_sha256"]=link.digest(archive)
            manifest["title_page_archive_sha256"]=link.digest(title)
            (root/"original-startup.json").write_text(json.dumps(manifest),encoding="utf-8")
            for rel in ("devkitARM/bin/arm-none-eabi-gcc","devkitARM/bin/arm-none-eabi-nm",
                        "tools/bin/3dsxtool","libctru/lib/libctru.a"):
                path=root/rel
                path.parent.mkdir(parents=True,exist_ok=True)
                path.touch()
                path.chmod(0o700)

            def output(command,kind,env):
                if kind=="startup_original_link_failed":
                    Path(command[-1]).write_bytes(b"synthetic test executable")
                    option=next(x for x in command if str(x).startswith("-Wl,-Map,"))
                    Path(option.split(",")[2]).write_text("test map")
                else:
                    self.assertEqual(kind,"startup_3dsx_conversion_failed")
                    Path(command[-1]).write_bytes(b"3DSX"+bytes(64))
            with patch.object(link,"validate_roles"), patch.object(link,"compile_sdk_units",return_value=[]), \
                 patch.object(link,"check_link"), patch.object(link,"invoke",side_effect=output):
                result=root/"private"
                link.build(root,assembly,result,root)
            self.assertEqual((result/"sd"/link.BOOT_PAGE_SD).read_bytes(),archive.read_bytes())
            self.assertEqual((result/"sd"/link.TITLE_PAGE_SD).read_bytes(),title.read_bytes())
            receipt=json.loads((result/(link.EXE+".json")).read_text())
            self.assertEqual(receipt["title_page_archive_sha256"],manifest["title_page_archive_sha256"])
            self.assertEqual(receipt["opening_page_archive_sha256"],manifest["opening_page_archive_sha256"])
            self.assertEqual((result/"sd"/link.SCREEN_FX_SD).read_bytes(),(root/link.SCREEN_FX_SD.name).read_bytes())
            self.assertEqual(receipt["opening_screen_fx_sha256"],manifest["opening_screen_fx_sha256"])
            self.assertFalse(receipt["azahar_boot_verified"])
            self.assertEqual(receipt["title_sd_files"],3)
            self.assertEqual(receipt["title_sd_sha256"],manifest["title_sd_sha256"])
            for path in ("bundles/atlas_demo","bundles/music_demo","music/music-0000.pcm16"):
                self.assertEqual((result/"sd"/link.TITLE_PAGE_SD.parent/path).read_bytes(),
                                 (root/"title"/path).read_bytes())
            result2=root/"changed"
            def change_after_load(command,kind,env):
                output(command,kind,env)
                if kind=="startup_3dsx_conversion_failed":
                    (root/link.SCREEN_FX_SD.name).write_bytes(b"modified after validation")
            with patch.object(link,"validate_roles"), patch.object(link,"compile_sdk_units",return_value=[]), \
                 patch.object(link,"check_link"), patch.object(link,"invoke",side_effect=change_after_load):
                with self.assertRaisesRegex(link.StartupLinkError,"startup_wrong_opening_screen_fx"):
                    link.build(root,assembly,result2,root)
            self.assertFalse(result2.exists())
            (root/link.SCREEN_FX_SD.name).write_bytes(b"synthetic BC3 catalog payload")
            (root/"title/music/music-0000.pcm16").write_bytes(b"\1\0")
            with patch.object(link,"validate_roles"), patch.object(link,"compile_sdk_units",return_value=[]), \
                 patch.object(link,"check_link"), patch.object(link,"invoke",side_effect=output):
                with self.assertRaisesRegex(link.StartupLinkError,"startup_wrong_title_sd_asset"):
                    link.build(root,assembly,result2,root)
            self.assertFalse(result2.exists())

    def test_title_archive_needs_manifest_and_build_uses_the_title_role(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            assembly,files,manifest=self.inputs(root)
            title=root/link.TITLE_PAGE_ARCHIVE
            title.write_bytes(b"title fixture")
            with self.assertRaisesRegex(link.StartupLinkError,"unlisted_title_page_archive"):
                link.load_inputs(root,assembly)
            manifest["title_page_archive_sha256"]=link.digest(title)
            (root/"original-startup.json").write_text(json.dumps(manifest),encoding="utf-8")
            self.assertEqual(self.archive_paths(root,assembly),(files,{"opening":None,"title":link.digest(title),"screen_fx":manifest["opening_screen_fx_sha256"]}))
            title.write_bytes(b"title changed")
            with self.assertRaisesRegex(link.StartupLinkError,"wrong_title_page_archive"):
                link.load_inputs(root,assembly)
        roles={role:Path(role) for role in link.ROLES}
        def table(command,_):
            role=command[-1].name
            defs,refs=link.ROLES[role]
            if role=="original-data":
                defs=defs | link.TITLE_PAGE_EXPORTS
            return ("\n".join(f"00000000 T {x}" for x in defs)+"\n"+
                    "\n".join(f"         U {x}" for x in refs)).encode("ascii")
        with patch.object(link,"invoke",side_effect=table):
            link.validate_roles(roles,"nm")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_provider_incomplete"):
                link.validate_roles(roles,"nm",title_pages=True)

    def test_gpu_lifetimes_must_come_from_the_linked_sdk(self):
        roles={role:Path(role) for role in link.ROLES}
        omitted=set()
        extra=set()
        def table(command,_):
            role=command[-1].name
            defs,refs=link.ROLES[role]
            if role=="original-data":
                defs=defs | link.TITLE_PAGE_EXPORTS
            if role=="startup-provider":
                defs=defs | extra
                refs=(refs | link.TITLE_PROVIDER_REFS)-omitted
            return ("\n".join(f"00000000 T {x}" for x in defs)+"\n"+
                    "\n".join(f"         U {x}" for x in refs)).encode("ascii")
        with patch.object(link,"invoke",side_effect=table):
            link.validate_roles(roles,"nm",title_pages=True)
            for symbol in link.TITLE_DISPLAY | link.OPENING_PIPELINE:
                with self.subTest(symbol=symbol):
                    omitted.add(symbol)
                    with self.assertRaisesRegex(link.StartupLinkError,"startup_provider_incomplete"):
                        link.validate_roles(roles,"nm",title_pages=True)
                    omitted.clear()
            for symbol in link.TITLE_DISPLAY | link.OPENING_PRESENT | link.OPENING_PRESENT_CORE | link.OPENING_RETIRE | link.RT_BANK | link.OPENING_PIPELINE | {link.STARTUP_CAMERA_UNMOUNT}:
                with self.subTest(shadow=symbol):
                    extra.add(symbol)
                    with self.assertRaisesRegex(link.StartupLinkError,"startup_sdk_mount_shadowed"):
                        link.validate_roles(roles,"nm",title_pages=True)
                    extra.clear()

    def test_title_pages_cannot_enter_a_link_with_discarded_title_renderer(self):
        with tempfile.TemporaryDirectory() as tmp:
            elf,link_map=Path(tmp)/"startup.elf",Path(tmp)/"startup.map"
            elf.write_bytes(elf_header(2))
            required=link.LINK_REQUIRED | link.TITLE_PAGE_EXPORTS | link.TITLE_DRAW_EXPORTS
            symbols="\n".join(f"00010000 T {name}" for name in required).encode("ascii")
            lines={name:f" 0x00010000 {name}" for name in required}
            with patch.object(link,"invoke",return_value=symbols):
                link_map.write_text("\n".join(lines.values()),encoding="ascii")
                link.check_link(elf,link_map,"nm",title_pages=True)
                for nested in link.RT_BANK | link.OPENING_PRESENT_CORE | {link.STARTUP_CAMERA_MOUNT,link.STARTUP_CAMERA_UNMOUNT,
                                              link.EFFECTS_MOUNT,link.EFFECT_TARGETS}:
                    with self.subTest(nested=nested):
                        link_map.write_text("\n".join(v for k,v in lines.items() if k!=nested),encoding="ascii")
                        with self.assertRaisesRegex(link.StartupLinkError,"startup_original_symbol_missing_from_link_map"):
                            link.check_link(elf,link_map,"nm",title_pages=True)
                del lines["cup_original_title_page_meshes"]
                link_map.write_text("\n".join(lines.values()),encoding="ascii")
                with self.assertRaisesRegex(link.StartupLinkError,"startup_original_symbol_missing_from_link_map"):
                    link.check_link(elf,link_map,"nm",title_pages=True)

    def test_wrong_assembly_stale_file_and_non_arm_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            assembly,files,manifest=self.inputs(root)
            self.assertEqual(self.archive_paths(root,assembly),(files,{"opening":None,"title":None,"screen_fx":manifest["opening_screen_fx_sha256"]}))
            other=root/"Other.dll"
            other.write_bytes(b"other assembly")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_wrong_original_assembly"):
                link.load_inputs(root,other)
            files["original-methods"].write_bytes(elf_header(machine=62))
            with self.assertRaisesRegex(link.StartupLinkError,"startup_wrong_original_methods_object"):
                link.load_inputs(root,assembly)
            manifest["objects"]["original-methods"]=link.digest(files["original-methods"])
            (root/"original-startup.json").write_text(json.dumps(manifest),encoding="utf-8")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_wrong_arm_elf_type"):
                link.load_inputs(root,assembly)

    def test_cannot_prepare_root_pack_directly_instead_of_original_first_scene(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            assembly,_,manifest=self.inputs(root)
            boot=root/"boot-scene.json"
            wrong=json.loads(boot.read_text())
            wrong["scene"]={"build_index":12,"serialized_level":"level12"}
            boot.write_text(json.dumps(wrong),encoding="utf-8")
            manifest["boot_scene_sha256"]=link.digest(boot)
            (root/"original-startup.json").write_text(json.dumps(manifest),encoding="utf-8")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_unverified_original_boot_scene_plan"):
                link.load_inputs(root,assembly)

    def test_role_check_rejects_disconnected_exports_and_preview_main(self):
        roles={role:Path(role) for role in link.ROLES}
        def table(role):
            defs,refs=link.ROLES[role]
            return ("\n".join(f"00000000 T {x}" for x in defs)+"\n"+
                    "\n".join(f"         U {x}" for x in refs)+"\n").encode("ascii")
        symbols={role:table(role) for role in roles}
        with patch.object(link,"invoke",side_effect=lambda command,_:symbols[command[-1].name]):
            link.validate_roles(roles,"nm")
            symbols["startup-provider"]=symbols["startup-provider"].replace(b"         U cup_aot_06004426\n",b"")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_startup_provider_incomplete"):
                link.validate_roles(roles,"nm")
            symbols["startup-provider"]=table("startup-provider").replace(
                b"00000000 T cup_original_startup_provider_prepare\n",b"")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_startup_provider_incomplete"):
                link.validate_roles(roles,"nm")
            symbols["startup-provider"]=table("startup-provider").replace(
                b"00000000 T cup_original_startup_provider_release\n",b"")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_startup_provider_incomplete"):
                link.validate_roles(roles,"nm")
            symbols["startup-provider"]=table("startup-provider").replace(
                b"         U cup_boot_settings_session_get\n",b"")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_startup_provider_incomplete"):
                link.validate_roles(roles,"nm")
            symbols["startup-provider"]=table("startup-provider").replace(
                b"         U cup_device_core_prefab_bind\n",b"")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_startup_provider_incomplete"):
                link.validate_roles(roles,"nm")
            symbols["startup-provider"]=table("startup-provider").replace(
                b"         U cup_startup_provider_mount_3ds_close\n",b"")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_startup_provider_incomplete"):
                link.validate_roles(roles,"nm")
            symbols["startup-provider"]=table("startup-provider").replace(
                b"         U cup_opening_surfaces_3ds_open\n",b"")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_startup_provider_incomplete"):
                link.validate_roles(roles,"nm")
            symbols["startup-provider"]=table("startup-provider")+b"00000000 T cup_startup_provider_mount_3ds_open\n"
            with self.assertRaisesRegex(link.StartupLinkError,"startup_sdk_mount_shadowed"):
                link.validate_roles(roles,"nm")
            symbols["startup-provider"]=table("startup-provider")+b"00000000 T cup_original_startup_tick\n"
            with self.assertRaisesRegex(link.StartupLinkError,"startup_entry_adapter_shadowed"):
                link.validate_roles(roles,"nm")
            symbols["startup-provider"]=table("startup-provider")
            symbols["original-data"]=table("original-data").replace(
                b"00000000 T cup_title_scene_materialize_structure\n",b"")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_original_data_incomplete"):
                link.validate_roles(roles,"nm")
            symbols["original-data"]=symbols["original-data"].replace(
                b"         U cup_u_materialize_scene_forest_with_names\n",b"")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_original_data_incomplete"):
                link.validate_roles(roles,"nm")
            symbols["original-data"]=table("original-data")
            symbols["startup-provider"]=table("startup-provider")+b"00000000 T main\n"
            with self.assertRaisesRegex(link.StartupLinkError,"startup_startup_provider_incomplete"):
                link.validate_roles(roles,"nm")


    def test_requires_the_title_frame_schedule_and_generated_dispatch(self):
        roles={role:Path(role) for role in link.ROLES}
        symbols={role:("\n".join(f"00000000 T {x}" for x in sorted(defs))+"\n"+
                       "\n".join(f"         U {x}" for x in sorted(refs))+"\n").encode("ascii")
                 for role,(defs,refs) in link.ROLES.items()}
        with patch.object(link,"invoke",side_effect=lambda command,_:symbols[command[-1].name]):
            link.validate_roles(roles,"nm")
            for role,symbol,kind in (("startup-provider",link.TITLE_FRAME_DISPATCH,"         U "),
                                     ("startup-provider","cup_device_opening_clock_3ds_mount","         U "),
                                     ("startup-provider","cup_device_opening_clock_3ds_unmount","         U "),
                                     ("startup-provider","cup_device_title_music_3ds_mount","         U "),
                                     ("startup-provider","cup_device_title_music_3ds_unmount","         U "),
                                     ("startup-provider",link.DEVICE_CORE_PREFAB,"         U "),
                                     ("original-data",link.BOOT_ASSET_DATABASES,"00000000 T "),
                                     ("original-methods","cup_aot_boot_music_loader_current","00000000 T "),
                                     ("original-methods","cup_aot_title_update_original","00000000 T ")):
                with self.subTest(role=role):
                    saved=symbols[role]
                    symbols[role]=saved.replace(f"{kind}{symbol}\n".encode("ascii"),b"")
                    with self.assertRaisesRegex(link.StartupLinkError,"startup_"+role.replace("-","_")+"_incomplete"):
                        link.validate_roles(roles,"nm")
                    symbols[role]=saved

    def test_required_private_render_entry_cannot_be_disconnected_or_collected(self):
        roles={role:Path(role) for role in link.ROLES}
        def table(role):
            defs,refs=link.ROLES[role]
            return ("\n".join(f"00000000 T {x}" for x in defs)+"\n"+
                    "\n".join(f"         U {x}" for x in refs)+"\n").encode("ascii")
        symbols={role:table(role) for role in roles}
        with patch.object(link,"invoke",side_effect=lambda command,_:symbols[command[-1].name]):
            link.validate_roles(roles,"nm")
            symbols["original-methods"]=symbols["original-methods"].replace(
                b"00000000 T cup_start_fx_render_original\n",b"")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_original_methods_incomplete"):
                link.validate_roles(roles,"nm")
            symbols["original-methods"]=table("original-methods")
            symbols["runtime"]=symbols["runtime"].replace(
                b"         U cup_start_fx_render_original\n",b"")
            with self.assertRaisesRegex(link.StartupLinkError,"startup_runtime_incomplete"):
                link.validate_roles(roles,"nm")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            elf,link_map=root/"startup.elf",root/"startup.map"
            elf.write_bytes(elf_header(2))
            required=link.LINK_REQUIRED
            self.assertTrue(link.RENDER_METHODS | link.RENDER_DATA <= required)
            missing=required-link.RENDER_METHODS
            listed="\n".join(f"00010000 T {name}" for name in missing).encode("ascii")
            with patch.object(link,"invoke",return_value=listed):
                with self.assertRaisesRegex(link.StartupLinkError,"startup_original_exports_not_linked"):
                    link.check_link(elf,link_map,"nm")

    def test_generated_material_catalog_and_provider_reference_are_mandatory(self):
        roles={role:Path(role) for role in link.ROLES}
        tables={role:(defs,refs) for role,(defs,refs) in link.ROLES.items()}
        for role,symbol,is_definition in (
            ("runtime","cup_opening_fx_views_attach",True),
            ("original-data","cup_original_opening_material_mips",True),
            ("original-data","cup_opening_fx_views_attach",False),
            ("startup-provider","cup_opening_pipeline_3ds_open",False),
            ("original-data",link.CAMERA_INSTANCE,True),
            ("startup-provider",link.CAMERA_INSTANCE,False),
            ("original-data","cup_opening_camera_instantiate",False),
            ("startup-provider",link.CAMERA_AWAKE,False),
            ("startup-provider",link.CAMERA_ASSET,False),
            ("startup-provider","cup_opening_pipeline_3ds_close",False),
        ):
            with self.subTest(role=role,symbol=symbol):
                def nm(command,_):
                    name=command[-1].name
                    defs,refs=tables[name]
                    lines=[f"00000000 T {x}" for x in defs if not (name==role and is_definition and x==symbol)]
                    lines.extend(f"         U {x}" for x in refs if not (name==role and not is_definition and x==symbol))
                    return "\n".join(lines).encode("ascii")
                with patch.object(link,"invoke",side_effect=nm):
                    with self.assertRaisesRegex(link.StartupLinkError,f"startup_{role.replace('-', '_')}_incomplete"):
                        link.validate_roles(roles,"nm")
        self.assertTrue(link.MATERIAL_RULES | link.MATERIAL_ATTACH |
                        {link.CAMERA_COMPOSE,"cup_opening_targets_3ds_reserve"} <= link.LINK_REQUIRED)

    def test_final_map_must_confirm_actual_executable_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            elf,link_map=root/"startup.elf",root/"startup.map"
            elf.write_bytes(elf_header(2))
            required=link.LINK_REQUIRED
            symbols="\n".join(f"00010000 T {name}" for name in required).encode("ascii")
            with patch.object(link,"invoke",return_value=symbols):
                link_map.write_text("\n".join(f" 0x00010000 {name}" for name in required),encoding="utf-8")
                link.check_link(elf,link_map,"nm")
                link_map.write_text(link_map.read_text().replace("cup_aot_06008658","preview_frame"),encoding="utf-8")
                with self.assertRaisesRegex(link.StartupLinkError,"startup_original_symbol_missing_from_link_map"):
                    link.check_link(elf,link_map,"nm")
            with patch.object(link,"invoke",return_value=symbols+b"\n         U unresolved_loader\n"):
                with self.assertRaisesRegex(link.StartupLinkError,"startup_original_exports_not_linked"):
                    link.check_link(elf,link_map,"nm")
