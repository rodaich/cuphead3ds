import hashlib
from pathlib import Path
import tempfile
import unittest

from tools.cuphead_builder.cuphead_opening_trace_plain import compare_readbacks,pixel_observation


W,H=66,35
IDENTITY=b"cuphead-opening-plain-surface-ids-v1 17 0000000000000004 0000000000000005\nend\n"
IMAGE=bytes((7*x+13*y+29*c)%253 for y in range(H) for x in range(W) for c in range(4))


def flip(image):
    return b"".join(image[y*W*4:(y+1)*W*4] for y in reversed(range(H)))


class PlainReadbacks(unittest.TestCase):
    def test_compares_all_channels_and_authors_no_native_proof(self):
        compare_readbacks(IMAGE,IMAGE,flip(IMAGE),W,H,True,False)
        alpha=bytearray(IMAGE)
        alpha[3]^=1
        for before,after,dst,top in (
            (IMAGE,bytes(alpha),bytes(alpha),True),
            (IMAGE,IMAGE,bytes(alpha),True),
            (IMAGE,IMAGE,flip(IMAGE),True),
            (IMAGE,IMAGE,IMAGE[:-4],True),
            (bytes(len(IMAGE)),)*3+(True,),
        ):
            with self.subTest(top=top):
                with self.assertRaises(ValueError):
                    compare_readbacks(before,after,dst,W,H,True,top)

    def test_private_receipts_and_different_gpu_probes(self):
        traces=[]
        rasters={}
        for width,role,source in [(103,"source",4),(107,"destination",5)]:
            marker=bytearray(width*19*4)
            n=20 if source==4 else 30
            traces.append(f"{n} ID3D11Device::CreateTexture2D(this = 0x1, pDesc = &{{Width = {width}, "
                          "Height = 19, MipLevels = 1, ArraySize = 1, Format = DXGI_FORMAT_R8G8B8A8_UNORM, "
                          "SampleDesc = {Count = 1, Quality = 0}, Usage = D3D11_USAGE_DEFAULT}, "
                          f"pInitialData = NULL, ppTexture2D = &0x{source+5:x}) = S_OK")
            for i in range(3):
                dx,dy,sx,sy=5+17*i,2+4*i,3+7*i,H*(i+1)//7
                a=(sy*W+sx)*4
                b=((18-dy)*width+dx)*4
                marker[b:b+52]=IMAGE[a:a+52]
                traces.append(f"{n+i+1} ID3D11DeviceContext::CopySubresourceRegion(this = 0x3, "
                              f"pDstResource = 0x{source+5:x}, DstSubresource = 0, DstX = {dx}, "
                              f"DstY = {dy}, DstZ = 0, pSrcResource = 0x{source:x}, SrcSubresource = 0, "
                              f"pSrcBox = &{{left = {sx}, top = {sy}, front = 0, right = {sx+13}, "
                              f"bottom = {sy+1}, back = 1}})")
            rasters[role+"-rows"]=(width,19,bytes(marker))
        report="\n".join(traces).encode()
        packet=dict(views={"source":{"width":W,"height":H}},source=4,destination=5,context=3,
                    range=[10,19],draw_call=15,frame=17)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for phase, rows in (
                ("before",{"source":(W,H,IMAGE)}),
                ("after",{"source":(W,H,IMAGE),"destination":(W,H,flip(IMAGE)),**rasters}),
            ):
                name=f"opening-plain-pixels-{phase}.private.txt"
                header=IDENTITY.splitlines()[0].split(b" ",1)[1].decode()
                txt=[f"cuphead-opening-plain-pixels-v1 {header}"]
                for label,(w,h,raw) in rows.items():
                    stem=f"plain-{phase}-{label}"
                    (root/f"opening-{stem}.private.rgba").write_bytes(raw)
                    txt.append(f"{stem} {w} {h} {hashlib.sha256(raw).hexdigest()}")
                (root/name).write_text("\n".join(txt+["end",""]),encoding="ascii")
                (root/(name+".entered")).touch()
            proof=pixel_observation(root,IDENTITY,report,packet)
            self.assertTrue(proof["windows_rgba_equal"])
            self.assertTrue(proof["source_top"])
            self.assertFalse(proof["destination_top"])
            self.assertFalse(proof["geometry_verified"])
            self.assertFalse(proof["sampled_texels_verified"])
            self.assertEqual(proof["native_plain_proof"],0)
            for bad_report in (report.replace(b"pSrcResource = 0x5",b"pSrcResource = 0x4"),
                               report.replace(b"top = 5, front",b"top = 6, front"),
                               report.replace(b"DXGI_FORMAT_R8G8B8A8_UNORM",b"DXGI_FORMAT_R8G8B8A8_UNORM_SRGB")):
                with self.assertRaises(ValueError):
                    pixel_observation(root,IDENTITY,bad_report,packet)
            with self.assertRaises(ValueError):
                pixel_observation(root,IDENTITY.replace(b" 17 ",b" 18 "),report,packet)
            (root/"opening-plain-after-destination.private.rgba").write_bytes(IMAGE)
            with self.assertRaises(ValueError):
                pixel_observation(root,IDENTITY,report,packet)
