import struct
from pathlib import Path
import tempfile
import unittest

from tools.cuphead_builder import cuphead_opening_trace as trace


class OpeningTraceScope(unittest.TestCase):
    def test_pinned_tool_architecture_cannot_alias_other_machines(self):
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/"tool.exe"
            header=bytearray(64)
            header[:2]=b"MZ"
            struct.pack_into("<I",header,60,len(header))
            for arch in (0x14c,0x8664):
                exe.write_bytes(header+b"PE\0\0"+struct.pack("<H",arch))
                self.assertEqual(trace.machine(exe),arch)
            exe.write_bytes(header+b"PE\0\0\x64\xaa")
            with self.assertRaises(ValueError):
                trace.machine(exe)

    def test_trace_activity_needs_distinct_actual_calls(self):
        data=b"\n".join((b"42 ID3D11Device::CreateVertexShader(pShaderBytecode=blob(700)) = S_OK",
                          b"43 ID3D11Device::CreatePixelShader() = S_OK",
                          b"95 ID3D11DeviceContext::VSSetShader()",
                          b"97 ID3D11DeviceContext::PSSetShader()",
                          b"99 ID3D11DeviceContext::IASetInputLayout()",
                          b"103 ID3D11DeviceContext::IASetVertexBuffers()",
                          b"104 ID3D11DeviceContext::IASetPrimitiveTopology()",
                          b"108 ID3D11DeviceContext::DrawIndexed()"))
        self.assertEqual(trace.evidence_lines(data),(True,True,True))
        self.assertEqual(trace.evidence_lines(data.replace(b"CreatePixelShader(",b"CreatePixelShaderish(")),
                         (False,True,True))
        self.assertEqual(trace.evidence_lines(data.replace(b"IASetInputLayout(",b"IAGetInputLayout(")),
                         (True,False,True))
        self.assertEqual(trace.evidence_lines(data.replace(b"DrawIndexed(",b"InvocationDrawIndexed(")),
                         (True,True,False))
        with self.assertRaises(ValueError):
            trace.evidence_lines(b"")
