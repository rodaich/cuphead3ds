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


class PlainPipeline(unittest.TestCase):
    def test_exact_live_shader_lifetime_and_layout(self):
        from tools.cuphead_builder.cuphead_opening_trace_plain import observe_pipeline
        from tools.cuphead_builder.test_cuphead_opening_dxbc import container

        names={"blob_call1.bin":container(1),"blob_call2.bin":container(0)}
        shader=[]
        for n,stage in [(1,"Vertex"),(2,"Pixel")]:
            shader.append(f'{n} ID3D11Device::Create{stage}Shader(this = 0x1, '
                          f'pShaderBytecode = blob("blob_call{n}.bin"), BytecodeLength = '
                          f'{len(names[f"blob_call{n}.bin"])}, pClassLinkage = NULL, '
                          f'pp{stage}Shader = &0x{n+4}) = S_OK')
        shader.extend([
            "11 ID3D11DeviceContext::VSSetShader(this = 0x99, pVertexShader = 0x5, ppClassInstances = NULL, NumClassInstances = 0)",
            "12 ID3D11DeviceContext::PSSetShader(this = 0x99, pPixelShader = 0x6, ppClassInstances = NULL, NumClassInstances = 0)",
        ])
        ia=[
            '3 ID3D11Device::CreateInputLayout(this = 0x1, pInputElementDescs = &{SemanticName = "POSITION", SemanticIndex = 0, Format = DXGI_FORMAT_R32G32B32_FLOAT, InputSlot = 0, AlignedByteOffset = 0, InputSlotClass = D3D11_INPUT_PER_VERTEX_DATA, InstanceDataStepRate = 0}, NumElements = 1, pShaderBytecodeWithInputSignature = blob(100), BytecodeLength = 100, ppInputLayout = &0x201) = S_OK',
            '4 ID3D11Device::CreateBuffer(this = 0x1, pDesc = &{ByteWidth = 128, Usage = D3D11_USAGE_DYNAMIC, BindFlags = D3D11_BIND_VERTEX_BUFFER, CPUAccessFlags = D3D11_CPU_ACCESS_WRITE}, pInitialData = NULL, ppBuffer = &0x202) = S_OK',
            '5 ID3D11DeviceContext::IASetInputLayout(this = 0x99, pInputLayout = 0x201)',
            '6 ID3D11DeviceContext::IASetVertexBuffers(this = 0x99, StartSlot = 0, NumBuffers = 1, ppVertexBuffers = &0x202, pStrides = &12, pOffsets = &0)',
            '7 ID3D11DeviceContext::IASetPrimitiveTopology(this = 0x99, Topology = D3D11_PRIMITIVE_TOPOLOGY_TRIANGLESTRIP)',
        ]
        draw="15 ID3D11DeviceContext::Draw(this = 0x99, VertexCount = 4, StartVertexLocation = 0)"
        packet=dict(draw_call=15,context=0x99,frame=5)
        def evidence(sh=shader,stream=ia,blobs=names,shader_draw=draw):
            return observe_pipeline("\n".join([*stream,draw]).encode(),
                                    "\n".join([*sh,shader_draw]).encode(),packet,
                                    lambda name,size:blobs[name])
        proved=evidence()
        self.assertEqual(proved["shaders"]["vertex"]["created"],1)
        self.assertEqual(proved["shaders"]["pixel"]["sha256"],hashlib.sha256(container(0)).hexdigest())
        self.assertEqual(proved["input_assembly"]["count"],4)
        self.assertFalse(proved["vertex_bytes_recovered"])
        self.assertFalse(proved["geometry_verified"])
        self.assertFalse(proved["sampled_texels_verified"])
        self.assertEqual(proved["native_plain_proof"],0)
        for event in (
            "13 ID3D11PixelShader::Release(this = 0x6) = 0",
            "13 ID3D11DeviceContext::ClearState(this = 0x99)",
            "13 ID3D11DeviceContext::FinishCommandList(this = 0x99, RestoreDeferredContextState = false, ppCommandList = &0x12) = S_OK",
            shader[1].replace("2 ID3D11", "13 ID3D11").replace("blob_call2.bin","blob_call13.bin"),
        ):
            with self.assertRaises(ValueError):
                evidence(sh=[*shader,event])
        with self.assertRaises(ValueError):
            evidence(shader_draw=draw.replace("0x99","0x98"))
        with self.assertRaises(ValueError):
            evidence(stream=ia[:-1])
        with self.assertRaises(ValueError):
            evidence(blobs={**names,"blob_call2.bin":container(1)})
