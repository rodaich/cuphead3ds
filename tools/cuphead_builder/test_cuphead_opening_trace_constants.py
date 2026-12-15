import unittest

from tools.cuphead_builder import cuphead_opening_trace_constants as constants


class OpeningConstantTraceTests(unittest.TestCase):
    def setUp(self):
        self.required={("VS",1):{0:(0,0),20:(1,1)},("PS",0):{4:(0,1)}}
        self.rows=[
            '1 ID3D11Device::CreateBuffer(this = 0x100, pDesc = &{ByteWidth = 512, Usage = D3D11_USAGE_DYNAMIC, BindFlags = D3D11_BIND_CONSTANT_BUFFER, CPUAccessFlags = 0}, pInitialData = NULL, ppBuffer = &0x202) = S_OK',
            '2 ID3D11Device::CreateBuffer(this = 0x100, pDesc = &{ByteWidth = 32, Usage = D3D11_USAGE_DEFAULT, BindFlags = D3D11_BIND_CONSTANT_BUFFER, CPUAccessFlags = 0}, pInitialData = NULL, ppBuffer = &0x203) = S_OK',
            '3 ID3D11DeviceContext1::VSSetConstantBuffers1(this = 0x99, StartSlot = 0, NumBuffers = 2, ppConstantBuffers = {NULL, 0x202}, pFirstConstant = {0, 16}, pNumConstants = {16, 16})',
            '4 ID3D11DeviceContext::PSSetConstantBuffers(this = 0x99, StartSlot = 0, NumBuffers = 1, ppConstantBuffers = &0x203)',
        ]
        self.draw='8 ID3D11DeviceContext::DrawIndexed(this = 0x99, IndexCount = 6, StartIndexLocation = 0, BaseVertexLocation = 0)'

    def parse(self,rows):
        return constants.constant_bindings("\n".join(rows+[self.draw]).encode(),8,0x99,self.required)

    def test_bound_vertex_window_and_pixel_words(self):
        bindings=self.parse(self.rows)
        self.assertEqual(bindings,{("VS",1):(0x202,1,512,256),("PS",0):(0x203,2,32,0)})
        plan={0x202:(512,[(5,256,32)]),0x203:(32,[(6,0,32)])}
        data={5:bytes(range(32)),6:b"\xFF"*32}
        words=constants.recover_constants(self.required,bindings,plan,lambda call,n:data[call])
        self.assertEqual([(w["stage"],w["word"]) for w in words],
                         [("PS",0xFFFFFFFF),("VS",0x03020100),("VS",0x17161514)])
        with self.assertRaises(ValueError):
            constants.recover_constants(self.required,bindings,{**plan,0x202:(512,[])},lambda call,n:data[call])

    def test_context_release_clear_and_window_limits(self):
        self.assertIsNone(self.parse(self.rows[:3]+[self.rows[3].replace("0x99","0x98")]))
        self.assertIsNone(self.parse(self.rows+[
            '5 ID3D11DeviceContext::ClearState(this = 0x99)']))
        self.assertIsNone(self.parse(self.rows+[
            '5 ID3D11Buffer::Release(this = 0x203) = 0']))
        self.assertIsNone(self.parse(self.rows[:2]+[
            self.rows[2].replace("pFirstConstant = {0, 16}","pFirstConstant = {0, 32}"),self.rows[3]]))
