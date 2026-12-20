"""Original stage texture receipts become scoped private runtime pages."""
from pathlib import Path
import json
import os
import stat
import shutil
import subprocess
import tempfile
from types import SimpleNamespace as Row
import unittest
from unittest.mock import patch

from tools.cuphead_builder import cuphead_stage_page_archive as stage
from tools.cuphead_builder.cuphead_pica_texture import PicaRgba8
from tools.cuphead_builder.cuphead_pica_atlas_pages import plan as atlas_plan
from tools.cuphead_builder.cuphead_prefab_sprite_links import Link, SpriteLinkError, SpriteLinks


class StagePageArchiveTests(unittest.TestCase):
    def fixture(self,level="level12"):
        sprite=(level,91,"Sprite")
        a=("fixture-one","CAB-a",-1,"Texture2D")
        b=("fixture-two","CAB-a",-1,"Texture2D")
        links=SpriteLinks((level,12,"SpriteRenderer"),Link("resolved_local",sprite),(),True,True)
        rows=(Row(links=links,texture_receipt={"sprite":sprite,"texture":a,"alpha_texture":b,
                                            "texture_dimensions":{"width":8,"height":8}}),
              Row(links=SpriteLinks((level,13,"SpriteRenderer"),Link("explicit_null"),(),True,True),
                  texture_receipt=None))
        def reader(key,callback):
            self.assertIn(key,(a,b))
            return callback({"m_Width":8,"m_Height":8 if key==a else 16},None,None)
        return rows,Row(read_texture=reader)

    def test_color_alpha_use_separate_scopes_even_for_same_signed_path_id(self):
        rows,bundle=self.fixture()
        requests,binds=stage.texture_inputs(rows,None,bundle)
        a,b=requests
        self.assertEqual((a[0],b[0]),((1,0xffffffff,0xffffffff),(2,0xffffffff,0xffffffff)))
        self.assertEqual((a[2],b[2]),((8,8),(8,16)))
        self.assertEqual(binds[0][1:],(a[0],b[0]))
        self.assertEqual(binds[1][1:],(None,None))
        rows[0].texture_receipt["texture_dimensions"]["height"]=16
        with self.assertRaisesRegex(SpriteLinkError,"changed_texture_dimensions"):
            stage.texture_inputs(rows,None,bundle)

    def test_verified_pages_have_private_data_and_no_output_on_source_change(self):
        rows,bundle=self.fixture()
        requests,binds=stage.texture_inputs(rows,None,bundle)
        def packed(key,dimensions,resolver,source):
            self.assertIs(source,bundle)
            w,h=dimensions
            return "fixture",[(page,PicaRgba8(w,h,bytes(w*h*4))) for page in atlas_plan(w,h)]
        with tempfile.TemporaryDirectory() as tmp, patch(
                "tools.cuphead_builder.cuphead_pica_page_archive.prepare_atlas_pages",side_effect=packed):
            out=Path(tmp)/"first"
            def changed():
                raise SpriteLinkError("fixture_source_changed")
            with self.assertRaisesRegex(SpriteLinkError,"fixture_source_changed"):
                stage.write_bundle(out,requests,binds,None,bundle,changed)
            self.assertFalse(out.exists())
            native=stage.c_native_routes(rows,binds)
            summary=stage.write_bundle(out,requests,binds,None,bundle,native_routes=native)
            self.assertEqual((summary["packed_pages"],summary["packed_bytes"]),(2,768))
            self.assertFalse(summary["covers_gpu_draw"])
            self.assertEqual(set(p.name for p in out.iterdir()),set((*stage.FILES,stage.ROUTE_FILE,stage.GEOMETRY_FILE)))
            self.assertIn("{1u,12u,0u},{1u,91u,0u},{1u,4294967295u,4294967295u},",native)
            self.assertEqual((out/stage.ROUTE_FILE).read_text(),native)
            if os.name=="posix":
                self.assertEqual(stat.S_IMODE((out/stage.FILES[0]).stat().st_mode)&0o077,0)
            manifest=json.loads((out/stage.FILES[2]).read_text())
            self.assertEqual(manifest["build_index"],12)
            self.assertEqual(manifest["coordinate_basis"],"original_decoded_scanlines")
            self.assertEqual(manifest["page_geometry"][1][1:],
                             [[0,0,8,16],[0,0,8,16],1,[1,1,1,1]])
            with self.assertRaises(FileExistsError):
                stage.write_bundle(out,requests,binds,None,bundle)


    def test_title_archive_validates_scene_scope_and_uses_its_own_private_names(self):
        rows,bundle=self.fixture("level1")
        requests,binds=stage.texture_inputs(rows,None,bundle)
        def packed(key,dimensions,resolver,source):
            w,h=dimensions
            return "fixture",[(page,PicaRgba8(w,h,bytes(w*h*4))) for page in atlas_plan(w,h)]
        with tempfile.TemporaryDirectory() as tmp, patch(
                "tools.cuphead_builder.cuphead_pica_page_archive.prepare_atlas_pages",side_effect=packed):
            out=Path(tmp)/"title"
            with self.assertRaisesRegex(SpriteLinkError,"invalid_scene"):
                stage.write_bundle(out,requests,binds,None,bundle)
            self.assertFalse(out.exists())
            summary=stage.write_bundle(out,requests,binds,None,bundle,build_index=1,
                                       native_routes=stage.c_native_routes(rows,binds))
            self.assertEqual(summary["status"],"verified_original_title_pica_page_archive")
            self.assertFalse(summary["covers_gpu_draw"])
            manifest=json.loads((out/"title-textures.json").read_text())
            self.assertEqual(manifest["build_index"],1)
            shape=(out/"title-page-geometry.inc").read_text()
            self.assertIn("{{1u,4294967295u,4294967295u,0u},{8u,8u},{0u,0u,8u,8u}",shape)
            self.assertEqual(manifest["texture_links"][0][0][:2],["level1",12])
            catalog=out/"title-page-catalog.c"
            self.assertIn("cup_original_title_page_catalog={1u,2u,2u,pages,geometry,routes}",catalog.read_text())
            if shutil.which("cc"):
                subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-c",str(catalog),
                    "-I",str(Path(__file__).with_name("native")),"-o",str(out/"catalog.o")],check=True)
            omitted=Path(tmp)/"omitted"
            with self.assertRaisesRegex(SpriteLinkError,"title_pages_missing_native_routes"):
                stage.write_bundle(omitted,requests,binds,None,bundle,build_index=1)
            self.assertFalse(omitted.exists())

            from hashlib import sha256
            install=Path(tmp)
            data=install/"Cuphead_Data"
            data.mkdir()
            scene=data/"level1"
            scene.write_bytes(b"title materializer fixture")
            world={"build_index":1,"schema":1,"serialized_file":"level1",
                   "status":"verified_original_title_structure","serialized_sha256":sha256(scene.read_bytes()).hexdigest()}
            joined=install/"joined"
            def emitted(w,r,b,g,o,loader,*,build_index):
                self.assertEqual((w,tuple(r),b,o,build_index),(world,tuple(rows),binds,(object_token,),1))
                self.assertEqual([entry[0] for entry in g],[(*key,0) for key,_,_ in requests])
                return "/* joined private frame evidence */"
            object_token=object()
            with patch("tools.cuphead_builder.cuphead_opening_page_mesh.emit_c",side_effect=emitted):
                stage.prepare_collected(install,world,joined,rows,None,bundle,title_mesh_observations=(object_token,))
            self.assertTrue((joined/"title-page-meshes.c").is_file())
            receipt=json.loads((joined/"title-pages-receipt.json").read_text())
            packed_bytes=(joined/"title-pages.bin").read_bytes()
            self.assertEqual(receipt,{"schema":"cuphead-title-sd-pages-v1",
                "scene_sha256":world["serialized_sha256"],"bytes":len(packed_bytes),
                "sha256":sha256(packed_bytes).hexdigest()})
            self.assertFalse((joined/"boot-page-meshes.c").exists())
            rolled_back=install/"bad-title-mesh"
            with self.assertRaisesRegex(SpriteLinkError,"unverified_inventory"):
                stage.prepare_collected(install,world,rolled_back,rows,None,bundle,title_mesh_observations=(object(),))
            self.assertFalse(rolled_back.exists())


    def test_boot_pages_preserve_exact_renderer_scope_and_allow_no_static_textures(self):
        from hashlib import sha256
        rows,bundle=self.fixture("level0")
        def packed(key,dimensions,resolver,source):
            self.assertIs(source,bundle)
            w,h=dimensions
            return "fixture",[(page,PicaRgba8(w,h,bytes(w*h*4))) for page in atlas_plan(w,h)]
        with tempfile.TemporaryDirectory() as tmp, patch(
                "tools.cuphead_builder.cuphead_pica_page_archive.prepare_atlas_pages",side_effect=packed):
            install=Path(tmp)
            data=install/"Cuphead_Data"
            data.mkdir()
            scene=data/"level0"
            scene.write_bytes(b"fixture original bytes")
            world={"build_index":0,"schema":1,"serialized_file":"level0",
                   "status":"verified_original_boot_structure","serialized_sha256":sha256(scene.read_bytes()).hexdigest()}
            out=install/"pages"
            result=stage.prepare_collected(install,world,out,rows,None,bundle)
            self.assertEqual(result["status"],"verified_original_boot_pica_page_archive")
            self.assertEqual(result["packed_pages"],2)
            self.assertIn("{1u,12u,0u},{1u,91u,0u}",(out/"boot-texture-routes.inc").read_text())
            self.assertEqual(json.loads((out/"boot-textures.json").read_text())["build_index"],0)
            catalog=out/"boot-page-catalog.c"
            self.assertIn("cup_original_boot_page_catalog={0u,2u,2u,pages,geometry,routes}",catalog.read_text())
            if shutil.which("cc"):
                subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-c",str(catalog),
                    "-I",str(Path(__file__).with_name("native")),"-o",str(install/"catalog.o")],check=True)
            missing=install/"omitted-native-routes"
            requests,bindings=stage.texture_inputs(rows,None,bundle)
            with self.assertRaisesRegex(SpriteLinkError,"missing_native_routes"):
                stage.write_bundle(missing,requests,bindings,None,bundle,build_index=0)
            self.assertFalse(missing.exists())
            for name,inventory in (("no-renderers",()),("only-null",rows[1:])):
                out=install/name
                scoped=world if inventory else world|{"roots":[{"owners":[{"components":[{"type":"Camera"}]}]}]}
                empty=stage.prepare_collected(install,scoped,out,inventory,None,bundle)
                self.assertEqual(empty["renderer_rows"],len(inventory))
                self.assertEqual(empty["packed_pages"],0)
                self.assertFalse(empty["covers_gpu_draw"])
                names={"boot-textures.json","boot-page-catalog.c"}
                if not inventory:
                    names.add("boot-page-meshes.c")
                self.assertEqual({f.name for f in out.iterdir()},names)
                if not inventory:
                    self.assertIn("cup_original_boot_page_meshes={0u,0}",
                                  (out/"boot-page-meshes.c").read_text())
                self.assertIn("cup_original_boot_page_catalog={0u,0u,0u,0,0,0}",
                              (out/"boot-page-catalog.c").read_text())
            incomplete=install/"missing-renderers"
            with self.assertRaisesRegex(SpriteLinkError,"missing_renderer_rows"):
                stage.prepare_collected(install,world|{"roots":[{"owners":[{"components":[
                    {"type":"SpriteRenderer"}]}]}]},incomplete,(),None,bundle)
            self.assertFalse(incomplete.exists())
            paired=install/"empty-paired"
            stage.prepare_collected(install,world,paired,(),None,bundle,opening_mesh_observations=())
            self.assertIn("cup_original_boot_page_meshes={0u,0}",(paired/"boot-page-meshes.c").read_text())
            rolled_back=install/"unjoined-mesh"
            with self.assertRaisesRegex(SpriteLinkError,"unverified_inventory"):
                stage.prepare_collected(install,world,rolled_back,rows,None,bundle,
                                        opening_mesh_observations=(object(),))
            self.assertFalse(rolled_back.exists())
            scene.write_bytes(b"changed")
            with self.assertRaisesRegex(SpriteLinkError,"scene_changed"):
                stage.prepare_collected(install,world,install/"changed",(),None,bundle)
            self.assertFalse((install/"changed").exists())
            rows[0].texture_receipt=None
            with self.assertRaisesRegex(SpriteLinkError,"unverified_renderer_texture"):
                stage.prepare_collected(install,world,install/"unresolved",rows,None,bundle)
            self.assertFalse((install/"unresolved").exists())

    def test_native_geometry_rejects_wrong_page_or_shifted_core(self):
        key=(1,12,0,0)
        page,=atlas_plan(8,8)
        geometry=(key,page.source_rect,page.core_rect,page.sampling_halo,page.clipped_halo_lrtb)
        requests=((key[:3],("fixture",12,"Texture2D"),(8,8)),)
        packed=Row(key=key,width=8,height=8)
        self.assertIn("{8u,8u},{0u,0u,8u,8u}",stage.c_native_geometry((packed,),(geometry,),requests))
        bad=[(*geometry[:2],(1,0,7,8),*geometry[3:]),
             ((1,12,0,1),*geometry[1:])]
        for row in bad:
            with self.assertRaisesRegex(SpriteLinkError,"geometry_lineage_mismatch"):
                stage.c_native_geometry((packed,),(row,),requests)
