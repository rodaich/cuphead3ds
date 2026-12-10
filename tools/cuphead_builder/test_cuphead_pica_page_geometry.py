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
