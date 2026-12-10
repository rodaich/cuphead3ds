"""Exercise native rectangle paging independently of UVs and shader behavior."""
from collections import Counter
import unittest

try:
    from . import cuphead_pica_atlas_pages as pages
except ImportError:
    import cuphead_pica_atlas_pages as pages


def pixel(x,y):
    return bytes((x&255,y&255,(x>>8)+y*3,255-(x+17*y)%256))


def at(packed,x,y):
    """Reference single-coordinate Morton mapping, not the production packer."""
    tile=(y//8)*(packed.width//8)+x//8
    lane=sum((((x>>i)&1)<<(2*i))|(((y>>i)&1)<<(2*i+1)) for i in range(3))
    offset=(tile*64+lane)*4
    return packed.payload[offset:offset+4][::-1]


class AtlasPageTests(unittest.TestCase):
    def test_oversize_npot_full_partition_halo_and_bit_parity(self):
        width,height=1031,13
        raw=b"".join(pixel(x,y) for y in range(height) for x in range(width))
        covered=Counter()
        page_list=list(pages.tiles(width,height,raw))
        self.assertGreater(len(page_list),1)
        for page,native in page_list:
            px,py,pw,ph=page.source_rect
            cx,cy,cw,ch=page.core_rect
            self.assertLessEqual(pw,1024)
            self.assertEqual((pw%8,ph%8),(0,0))
            self.assertEqual((pw & (pw-1),ph & (ph-1)),(0,0))
            self.assertEqual(len(native.payload),pw*ph*4)
            for y in range(ph):
                for x in range(pw):
                    self.assertEqual(at(native,x,y),pixel(x+px,y+py))
            for y in range(cy,cy+ch):
                for x in range(cx,cx+cw):
                    covered[x,y]+=1
            self.assertGreaterEqual(cx-px,min(cx,1))
            self.assertGreaterEqual(cy-py,min(cy,1))
            self.assertGreaterEqual(px+pw-cx-cw,min(width-cx-cw,1))
            self.assertGreaterEqual(py+ph-cy-ch,min(height-cy-ch,1))
        self.assertEqual(len(covered),width*height)
        self.assertEqual(set(covered.values()),{1})

    def test_region_at_interior_never_flips_or_crops_halo(self):
        width,height=1031,13
        region=(1006,4,16,2)
        raw=b"".join(pixel(x,y) for y in range(height) for x in range(width))
        rows=list(pages.tiles(width,height,raw,region=region,halo=2))
        self.assertEqual(len(rows),1)
        page,native=rows[0]
        self.assertEqual(page.core_rect,region)
        self.assertEqual(page.clipped_halo_lrtb,(0,0,0,0))
        px,py,pw,ph=page.source_rect
        self.assertEqual((native.width,native.height),(pw,ph))
        self.assertEqual(at(native,1006-px,4-py),pixel(1006,4))
        self.assertEqual(at(native,1004-px,2-py),pixel(1004,2))
        self.assertEqual(at(native,1023-px,7-py),pixel(1023,7))

    def test_sources_guards_and_boundaries(self):
        expected=pages.plan(64,64,region=(0,0,1,1),halo=8)
        self.assertEqual(expected[0].source_rect,(0,0,32,32))
        self.assertEqual(expected[0].clipped_halo_lrtb,(8,0,8,0))
        for region in ((0,0,0,1),(1,2,2.0,3),(7,0,2,1),(-1,1,4,4)):
            with self.assertRaisesRegex(pages.AtlasPageError,"unverified_atlas_scanline_region"):
                pages.plan(8,8,region=region)
        with self.assertRaisesRegex(pages.AtlasPageError,"unsupported_atlas_source_dimensions"):
            pages.plan(8192,16)
        with self.assertRaisesRegex(pages.AtlasPageError,"invalid_atlas_scanline_buffer"):
            list(pages.tiles(8,8,bytes(255)))
