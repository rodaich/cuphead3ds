"""Private C mesh catalog joins the source, material slot and atlas row."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import json
import os
import shlex
import shutil
import struct
import subprocess
import tempfile
import unittest

from tools.cuphead_builder import cuphead_opening_page_mesh as boot
from tools.cuphead_builder.cuphead_pica_atlas_pages import plan
from tools.cuphead_builder.cuphead_pica_page_geometry import VerifiedPageSampling
from tools.cuphead_builder.cuphead_prefab_sprite_links import Link, SpriteLinks
from tools.cuphead_builder.cuphead_sprite_uv_observation import ExpectedSpriteUv


class OpeningPageMeshTests(unittest.TestCase):
    def inputs(self,index=0):
        level=f"level{index}"
        label="title" if index else "boot"
        world={"build_index":index,"schema":1,"serialized_file":level,
               "status":f"verified_original_{label}_structure","serialized_sha256":"a"*64}
        renderer=(level,3,"SpriteRenderer")
        sprite=("sharedassets0.assets",9,"Sprite")
        material=("sharedassets0.assets",11,"Material")
        row=SimpleNamespace(links=SpriteLinks(renderer,Link("resolved_external",sprite),
            (Link("explicit_null"),Link("resolved_external",material)),True,True),
            texture_receipt={"sprite":sprite,"texture":("sharedassets0.assets",19,"Texture2D"),"alpha_texture":None})
        route=(4,5,0)
        b=boot.binding_sha256(world,row,1,build_index=index)
        expected=ExpectedSpriteUv(b,"b"*64,"2017.4.9f1",8,(8,8),True)
        sampling=VerifiedPageSampling(b,route,False,True,True)
        mesh={"positions":((0.,0.,-0.0),(1.,0.,0.),(0.,1.,0.)),"submesh_triangles":(((0,2,1),),)}
        def w(x):
            return struct.unpack("<I",struct.pack("<f",x))[0]
        obs={"schema":"cuphead-observed-unity-sprite-uv-v1","binding_sha256":b,"engine_image_sha256":"b"*64,
             "unity_version":"2017.4.9f1","process_word_bytes":8,"width":8,"height":8,
             "position_xy_words":[w(v) for p in mesh["positions"] for v in p[:2]],
             "normalized_uv_xy_words":[w(v) for v in (.25,.25,.5,.25,.25,.5)],"triangle_indices":[0,2,1]}
        o=boot.OpeningMeshObservation(renderer,1,expected,obs,sampling)
        if index==1:
            camera=(level,7,"Camera")
            world["roots"]=[{"owners":[{"game_object":2,"components":[
                {"path_id":3,"type":"SpriteRenderer","source_status":"decoded"}]},
                {"game_object":4,"components":[{"path_id":7,"type":"Camera","source_status":"decoded"}]}]}]
            row.owner=(level,2,"GameObject")
            row.ordinal=0
            camera_binding,pair=boot.title_draw_digests(world,row,1,camera)
            metadata=dict(binding_sha256=camera_binding,engine_image_sha256=expected.engine_image_sha256,
                          unity_version=expected.unity_version,process_word_bytes=8,frame=19,
                          pixel_width=1920,pixel_height=1080,culling_mask=-1)
            identity=[0x3f800000 if i%5==0 else 0 for i in range(16)]
            camera_record=dict(metadata,schema="cuphead-unity-orthographic-matrices-v1",
                               camera_view=identity,camera_projection_gl=identity,
                               renderer_local_to_world=identity,viewport_rect=[0,0,0x3f800000,0x3f800000])
            o=boot.TitleMeshObservation(renderer,1,camera,expected,metadata,
               dict(schema="cuphead-unity-title-draw-v1",pair_sha256=pair,build_index=1,frame=19,
                    material_ordinal=1,sprite_uv=json.dumps(obs),camera=camera_record),sampling)
        p,=plan(8,8)
        def read_mesh(key):
            self.assertEqual(key,sprite)
            return mesh
        return world,(row,),((renderer,route,None),),(
            ((*route,0),p.source_rect,p.core_rect,p.sampling_halo,p.clipped_halo_lrtb),),(o,),read_mesh

    def assert_compiles(self,c):
        cc=shutil.which("cc")
        arm=os.getenv("ARM11_CC")
        compilers=([[cc]] if cc else [])+(
            [[*shlex.split(arm),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp"]] if arm else [])
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/"private.c"
            source.write_text(c,encoding="ascii")
            for compiler in compilers:
                subprocess.run([*compiler,"-std=c11","-Wall","-Wextra","-Werror",
                                "-I",str(Path(__file__).with_name("native")),"-c",str(source),
                                "-o",str(Path(tmp)/"private.o")],check=True)

    def test_emits_compilable_private_c_with_exact_slot_and_page(self):
        c=boot.emit_c(*self.inputs())
        self.assertIn("{{1u,3u,0u},{2u,9u,0u},{2u,11u,0u},{4u,5u,0u,0u},xyz_0,uv_0,indices_0,3u,3u},1u}",c)
        self.assertIn("indices_0[]={0u,2u,1u};",c)
        self.assertIn("{0u,0u,2147483648u}",c)
        self.assertNotIn("2017.4.9f1",c)
        self.assert_compiles(c)
        self.assertIn("cup_original_boot_page_meshes={0u,0}",boot.emit_c(self.inputs()[0],(),(),(),()))

    def test_refuses_wrong_material_stale_binding_duplicate_and_wrong_page_namespace(self):
        w,rows,routes,geom,obs,loader=self.inputs()
        o,=obs
        for inputs in ((w,rows,routes,geom,(replace(o,material_ordinal=0),)),
                       (w,rows,routes,geom,(replace(o,sampling=replace(o.sampling,texture_key=(4,6,0))),)),
                       (dict(w,serialized_sha256="c"*64),rows,routes,geom,obs),
                       (w,rows,routes,geom,(o,o))):
            with self.subTest(),self.assertRaises(ValueError):
                boot.emit_c(*inputs,loader)

    def test_title_meshes_require_separately_witnessed_title_binding(self):
        w,rows,routes,geometry,obs,loader=self.inputs(1)
        c=boot.emit_c(w,rows,routes,geometry,obs,loader,build_index=1)
        self.assertIn("cup_original_title_page_meshes={1u,rows}",c)
        self.assertNotIn("cup_original_boot_page_meshes",c)
        self.assert_compiles(c)
        self.assertIn("indices_0[]={0u,2u,1u};",c)
        with self.assertRaisesRegex(ValueError,"wrong_scene"):
            boot.emit_c(w,rows,routes,geometry,obs,loader)
        with self.assertRaisesRegex(ValueError,"missing_observations"):
            boot.emit_c(w,rows,routes,geometry,(),loader,build_index=1)
        wrong=self.inputs()[4][0]
        wrong=replace(wrong,renderer=obs[0].renderer)
        with self.assertRaisesRegex(ValueError,"unverified_inventory"):
            boot.emit_c(w,rows,routes,geometry,(wrong,),loader,build_index=1)
        title=obs[0]
        for bad,why in (
            (replace(title,camera=("level1",9,"Camera")),"unverified_component_slot"),
            (replace(title,expected_camera=dict(title.expected_camera,binding_sha256="f"*64)),"camera_binding_mismatch"),
            (replace(title,record=dict(title.record,pair_sha256="f"*64)),"observation_binding"),
            (replace(title,record=dict(title.record,frame=20)),"frame_or_engine_mismatch"),
        ):
            with self.subTest(why=why),self.assertRaisesRegex(ValueError,why):
                boot.emit_c(w,rows,routes,geometry,(bad,),loader,build_index=1)
