import unittest

from tools.cuphead_builder.cuphead_opening_trace_orientation import HEIGHT,SPAN,WIDTH,copies,orientation


class OrientationTest(unittest.TestCase):
    def test_authentic_copy_rows(self):
        w,h=66,39
        rows=[(5,2,3,5),(22,6,10,12),(39,10,17,17)]
        target=bytes((i*31+(i//(4*w))*11)%251 for i in range(w*h*4))
        marker=bytearray(WIDTH*HEIGHT*4)
        for dx,dy,sx,sy in rows:
            a=(sy*w+sx)*4 # target top-first
            b=((HEIGHT-1-dy)*WIDTH+dx)*4 # marker bottom-first
            marker[b:b+4*SPAN]=target[a:a+4*SPAN]
        self.assertEqual(orientation(target,marker,w,h,rows),(True,False))
        with self.assertRaises(ValueError):
            orientation(bytes(len(target)),bytes(len(marker)),w,h,rows)

    def test_binds_real_copy_context_and_after_draw(self):
        base=(b"20 ID3D11Device::CreateTexture2D(this = 0x1, pDesc = &{Width = 79, Height = 19, "
              b"MipLevels = 1, ArraySize = 1, Format = DXGI_FORMAT_R8G8B8A8_UNORM, SampleDesc = {Count = 1, "
              b"Quality = 0}, Usage = D3D11_USAGE_DEFAULT}, pInitialData = NULL, ppTexture2D = &0x9) = S_OK")
        lines=[base]
        for n,x,y in [(21,5,2),(22,22,6),(23,39,10)]:
            lines.append((f"{n} ID3D11DeviceContext::CopySubresourceRegion(this = 0x3, pDstResource = 0x9, "
                          f"DstSubresource = 0, DstX = {x}, DstY = {y}, DstZ = 0, pSrcResource = 0x4, "
                          "SrcSubresource = 0, pSrcBox = &{left = 3, top = 7, front = 0, right = 16, "
                          "bottom = 8, back = 1})").encode())
        data=b"\n".join(lines)
        self.assertEqual(copies(data,19,4,3),[(5,2,3,7),(22,6,3,7),(39,10,3,7)])
        self.assertIsNone(copies(data,20,4,3))
        with self.assertRaises(ValueError):
            copies(data,19,5,3)
