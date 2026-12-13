from hashlib import sha256
from pathlib import Path
from struct import pack as le
from tempfile import TemporaryDirectory
import importlib.util
import unittest

from tools.cuphead_builder.cuphead_start_fx_order import key
from tools.cuphead_builder.cuphead_start_fx_pica import (
    FX_NAMESPACE,OpeningPicaError,decode_frame,emit_catalog,pack,
)


def block(rgb565,alpha):
    # Choose exact color/alpha endpoint zero in all 16 texels.
    return le("<BB6sHHI",alpha,0,b"\0"*6,rgb565,0,0)


@unittest.skipUnless(importlib.util.find_spec("PIL"),"Pillow not installed")
class OpeningPicaTests(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        root=Path(d.name)
        self.src=root/"source"
        self.dst=root/"tiled"
        a=block(0xf800,14)+block(0x07e0,48)+block(0x001f,129)+block(0xffff,247)
        b=block(0x07e0,64)*4
        self.src.write_bytes(a+b)
        self.source={"bundle_sha":"c"*64,"textures":[
            (*key("fruit",8,8,1),"CAB-original",-9),(*key("flower",8,8,1),"CAB-original",41)]}
        self.order=(("CAB-original",41),("CAB-original",-9))
        self.catalog=dict(schema=1,bundle_sha256="c"*64,bytes=128,rows=[
            dict(offset=i*64,bytes=64,base_bytes=64,format=12,sha256=sha256(raw).hexdigest())
            for i,raw in enumerate((a,b))])

    def test_full_quadrants_and_opening_order(self):
        rows=pack(self.src,self.source,self.order,self.catalog,self.dst)
        self.assertEqual([r.key for r in rows],[(FX_NAMESPACE,i,0,0) for i in (1,2)])
        # Morton traversal covers each BC3 quadrant of this 8x8 image
        # consecutively. Verify orientation, channel order and straight alpha.
        first=b"".join(bytes(t)*16 for t in ((14,0,0,255),(48,0,255,0),(129,255,0,0),(247,255,255,255)))
        self.assertEqual(self.dst.read_bytes(),first+bytes((64,0,255,0))*64)
        self.assertEqual(rows[0].digest,sha256(first).digest())
        self.assertIn("cup_original_screen_fx_pica=",emit_catalog("c"*64,rows))
        # BC3 is four-colour even when color0 < color1: index 3 remains
        # opaque/colored rather than becoming the BC1 transparent sentinel.
        raw=le("<BB6sHHI",219,0,b"\0"*6,0x0000,0xf800,0xffffffff)*4
        self.assertEqual(decode_frame(raw,8,8).getpixel((0,0)),(170,0,0,219))

    def test_rejects_tampered_second_page_before_publication(self):
        data=bytearray(self.src.read_bytes())
        data[-1]^=1
        self.src.write_bytes(data)
        with self.assertRaisesRegex(OpeningPicaError,"fx_pica_bc3_hash"):
            pack(self.src,self.source,self.order,self.catalog,self.dst)
        self.assertFalse(self.dst.exists())

    def test_no_implicit_padding_or_mip_discard(self):
        for width,mips,status in ((12,1,"shape_requires_paging"),(8,2,"mip_chain_requires_specialization")):
            self.source["textures"][0]=(*key("fruit",width,8,mips),"CAB-original",-9)
            with self.subTest(status=status),self.assertRaisesRegex(OpeningPicaError,status):
                pack(self.src,self.source,self.order,self.catalog,self.dst)
            self.assertFalse(self.dst.exists())
