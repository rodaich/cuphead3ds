"""Dry-only grounding string gate: raw source result, no stats sink or game calls."""
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

try:
    from . import cuphead_raycast_compile_probe as probe
except ImportError:
    import cuphead_raycast_compile_probe as probe


def fixture():
    method = NS(Name="OnGrounded",Rva=17,Signature=bytes.fromhex("200001"))
    owner = NS(TypeNamespace="",TypeName="LevelPlayerMotor",MethodList=[NS(row=method)])
    tables = NS(MethodDef=NS(rows=[None]*0x3daf+[method]),TypeDef=NS(rows=[None]*0xa1e+[owner]))
    heap={0x29:NS(value="HangTime")}
    pe=NS(net=NS(mdtables=tables,user_strings=heap))
    raw=NS(opcode=NS(name="ldstr"),offset=0x21e6ab,operand=NS(value=0x70000029),
           get_bytes=lambda:bytes.fromhex("7229000070"))
    record=dict(assembly=probe.GAME,metadata_token="0x06003db0",declaring_type_token="0x02000a1f",
                name="OnGrounded",type="LevelPlayerMotor",signature_hex="200001",exception_handlers=[],rva=17,
                instructions=[dict(opcode="ldstr",offset=0x21e6ab,bytes="7229000070",
                                   operand=dict(kind="string",value="HangTime"))])
    return pe,raw,record,heap


class GroundedDryStringTests(unittest.TestCase):
    def invoke(self, pe, raw, record):
        with patch.object(probe,"_DnfileMethodBodyReader",return_value=None), \
             patch.object(probe,"CilMethodBody",return_value=NS(instructions=[raw],exception_handlers=[])):
            return probe.prove_grounded_probe_string(pe,record)

    def test_exact_original_string_gate_refuses_any_other_heap_or_audit_value(self):
        pe,raw,record,heap=fixture()
        self.assertTrue(self.invoke(pe,raw,record))
        record["instructions"][0]["operand"]["value"]="not the audited value"
        with self.assertRaisesRegex(probe.aot.Unsupported,"differs from exact original heap"):
            self.invoke(pe,raw,record)
        record["instructions"][0]["operand"]["value"]="HangTime"
        heap[0x29].value="a different raw value"
        with self.assertRaisesRegex(probe.aot.Unsupported,"differs from exact original heap"):
            self.invoke(pe,raw,record)

    def test_string_token_mismatch_is_refused(self):
        pe,raw,record,heap=fixture()
        raw.operand.value=0x70000028
        with self.assertRaisesRegex(probe.aot.Unsupported,"token differs from original"):
            self.invoke(pe,raw,record)
