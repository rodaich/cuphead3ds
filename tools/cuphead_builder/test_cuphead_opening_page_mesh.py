"""Private C mesh catalog joins the source, material slot and atlas row."""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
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
    def inputs(self):
        world={"build_index":0,"schema":1,"serialized_file":"level0",
               "status":"verified_original_boot_structure","serialized_sha256":"a"*64}
        renderer=("level0",3,"SpriteRenderer")
        sprite=("sharedassets0.assets",9,"Sprite")
        material=("sharedassets0.assets",11,"Material")
        row=SimpleNamespace(links=SpriteLinks(renderer,Link("resolved_external",sprite),
            (Link("explicit_null"),Link("resolved_external",material)),True,True),
            texture_receipt={"sprite":sprite,"texture":("sharedassets0.assets",19,"Texture2D"),"alpha_texture":None})
        route=(4,5,0)
        b=boot.binding_sha256(world,row,1)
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
        p,=plan(8,8)
        def read_mesh(key):
            self.assertEqual(key,sprite)
            return mesh
        return world,(row,),((renderer,route,None),),(
            ((*route,0),p.source_rect,p.core_rect,p.sampling_halo,p.clipped_halo_lrtb),),(o,),read_mesh

    def test_emits_compilable_private_c_with_exact_slot_and_page(self):
        c=boot.emit_c(*self.inputs())
        self.assertIn("{{1u,3u,0u},{2u,9u,0u},{2u,11u,0u},{4u,5u,0u,0u},xyz_0,uv_0,indices_0,3u,3u},1u}",c)
        self.assertIn("indices_0[]={0u,2u,1u};",c)
        self.assertIn("{0u,0u,2147483648u}",c)
        self.assertNotIn("2017.4.9f1",c)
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
