import unittest
from fractions import Fraction

try:
    from .cuphead_pica_atlas_pages import plan, AtlasPageError
    from .cuphead_pica_page_geometry import split_triangle
except ImportError:
    from cuphead_pica_atlas_pages import plan, AtlasPageError
    from cuphead_pica_page_geometry import split_triangle


class PageGeometryTests(unittest.TestCase):
    def test_cross_page_fragments_reconstruct_from_exact_weights_and_keep_winding(self):
        uv=((1000,998),(1047,1000),(1005,1054))
        pages=plan(2048,2048)
        for tri in (uv, uv[::-1]):
            result=split_triangle(2048,2048,tri)
            self.assertEqual(len({t.page for t in result}),4)
            for t in result:
                p=pages[t.page]
                x,y,w,h=p.source_rect
                cx,cy,cw,ch=p.core_rect
                restored=[]
                for v in t.vertices:
                    u,z=v.scanline_uv
                    source=(x+w*u,y+h*z)
                    self.assertEqual(source,tuple(sum(k*q[ax] for k,q in zip(v.weights,tri)) for ax in (0,1)))
                    self.assertEqual(sum(v.weights),1)
                    self.assertTrue(all(0<=k<=1 for k in v.weights))
                    self.assertTrue(cx<=source[0]<=cx+cw and cy<=source[1]<=cy+ch)
                    restored.append(source)
                a,b,c=restored
                self.assertEqual((b[0]-a[0])*(c[1]-a[1])>(b[1]-a[1])*(c[0]-a[0]),tri==uv)

    def test_one_page_preserves_input_order_and_normalizes_against_source(self):
        t=split_triangle(64,32,((0,0),(63.5,0),(0,31.5)))[0]
        self.assertEqual(t.page,0)
        self.assertEqual([v.scanline_uv for v in t.vertices],
                         [(0,0),(Fraction(127,128),0),(0,Fraction(63,64))])
        self.assertEqual([v.weights for v in t.vertices],[(1,0,0),(0,1,0),(0,0,1)])

    def test_exact_boundary_does_not_emit_zero_area_fragments(self):
        result=split_triangle(2048,32,((1000,0),(1022,0),(1022,20)))
        self.assertEqual(len(result),1)
        self.assertEqual(result[0].page,0)

    def test_refuses_nonfinite_outside_and_degenerate_uv(self):
        for tri in (((0,0),(65,0),(0,20)),((0,0),(4,0),(8,0)),
                    ((0,0),(float("inf"),0),(0,20)),((True,0),(6,0),(0,20))):
            with self.subTest(tri=tri),self.assertRaises(AtlasPageError):
                split_triangle(64,32,tri)



class SinglePageSpriteTests(unittest.TestCase):
    def example(self):
        import struct
        from tools.cuphead_builder.cuphead_sprite_uv_observation import ExpectedSpriteUv
        from tools.cuphead_builder import cuphead_pica_page_geometry as m
        def word(x):
            return struct.unpack("<I",struct.pack("<f",x))[0]
        binding="a"*64
        expected=ExpectedSpriteUv(binding,"b"*64,"2017.4.9f1",8,(2048,8),True)
        mesh={"positions":((0.0,0.0,-0.0),(1.0,0.0,0.0),(0.0,1.0,0.0)),
              "submesh_triangles":(((0,2,1),),)}
        observation={"schema":"cuphead-observed-unity-sprite-uv-v1","binding_sha256":binding,
                     "engine_image_sha256":"b"*64,"unity_version":"2017.4.9f1","process_word_bytes":8,
                     "width":2048,"height":8,
                     "position_xy_words":[word(x) for p in mesh["positions"] for x in p[:2]],
                     "normalized_uv_xy_words":[word(x) for x in (.5,.25,.625,.25,.5,.75)],
                     "triangle_indices":[0,2,1]}
        sampling=m.VerifiedPageSampling(binding,(1,2,3),False,True,True)
        geometry=[[[1,2,3,i],list(p.source_rect),list(p.core_rect),p.sampling_halo,list(p.clipped_halo_lrtb)]
                  for i,p in enumerate(m.plan(2048,8))]
        return m,word,observation,expected,mesh,sampling,geometry

    def test_preserve_geometry_and_remap_verified_v_and_page_halo(self):
        m,word,o,e,mesh,s,geom=self.example()
        actual=m.prepare_single_page_sprite(o,e,mesh,s,geom)
        self.assertEqual(actual.page_key,(1,2,3,1))
        self.assertEqual(actual.indices,(0,2,1))
        self.assertEqual(actual.local_xyz_words[0][2],0x80000000)
        self.assertEqual(actual.page_uv_words,((word(3/1024),word(.75)),(word(259/1024),word(.75)),
                                              (word(3/1024),word(.25))))

    def test_refuse_wrong_binding_cross_page_and_changed_archive(self):
        from dataclasses import replace
        m,word,o,e,mesh,s,geom=self.example()
        for wrong in (replace(s,binding_sha256="0"*64),replace(s,unity_v_top=None),
                      replace(s,affine_color_only_verified=False)):
            with self.assertRaisesRegex(ValueError,"unverified_atlas_sampling_basis"):
                m.prepare_single_page_sprite(o,e,mesh,wrong,geom)
        with self.assertRaisesRegex(ValueError,"unverified_atlas_archive_geometry"):
            m.prepare_single_page_sprite(o,e,mesh,s,[*geom,geom[1]])
        geom[1][1][0]+=1
        with self.assertRaisesRegex(ValueError,"unverified_atlas_archive_geometry"):
            m.prepare_single_page_sprite(o,e,mesh,s,geom)
        o["normalized_uv_xy_words"][0]=word(.25)
        with self.assertRaisesRegex(ValueError,"unsupported_atlas_cross_page_or_boundary_mesh"):
            m.prepare_single_page_sprite(o,e,mesh,s,geom)

    def test_round_exact_halfway_and_subnormal(self):
        from fractions import Fraction
        from tools.cuphead_builder.cuphead_pica_page_geometry import _unit_binary32
        self.assertEqual(_unit_binary32(Fraction(1,1<<150)),0)
        self.assertEqual(_unit_binary32(Fraction(3,1<<150)),2)
        center=Fraction(1,2)+Fraction(1,1<<25)
        self.assertEqual(_unit_binary32(center),0x3f000000)
        self.assertEqual(_unit_binary32(center+Fraction(1,1<<100)),0x3f000001)
