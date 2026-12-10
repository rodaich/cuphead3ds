"""Keep the audited post-base branch local to the exact PlayerData factory."""
import copy
import unittest

try:
    from . import cuphead_arm11_aot as aot
except ImportError:
    import cuphead_arm11_aot as aot


class PlayerDataFactoryTests(unittest.TestCase):
    def shape(self):
        owner="0x0200040b"
        base=dict(kind="metadata_token",table="MemberRef",signature_hex="200001",
                  symbol="System.Object::.ctor",scope_assembly="mscorlib",
                  scope_public_key_token="b77a5c561934e089")
        ops=[(0x92583,"ldarg.0",None),(0x92584,"call",base),(0x92589,"ldc.i4.0",None),
             (0x92593,"brfalse",0x925a7),(0x925a7,"ldarg.0",None),
             (0x925a8,"pop",None),(0x925b2,"ret",None)]
        record=dict(assembly="Assembly-CSharp.dll",name=".ctor",type="PlayerData",is_static=False,is_virtual=False,
                    exception_handlers=[],declaring_type_token=owner,signature_hex="200001",
                    instructions=[dict(offset=o,opcode=op,operand=v) for o,op,v in ops])
        return 0x06000e82,record,((),1,True),{},{owner:"PlayerData"},{},{owner:104}

    def test_branch_only_after_genuine_base_constructor(self):
        args=self.shape()
        src=aot.ctor_factory(*args,original_playerdata=True)
        self.assertIn("cup_rt_new(0x0200040bu, 104u)",src)
        self.assertIn("cup_aot_06000e82(obj)",src)
        with self.assertRaisesRegex(aot.Unsupported,"straight-line"):
            aot.ctor_factory(*args)
        for target in (0x92583,0x925b2):
            m=copy.deepcopy(args)
            m[1]["instructions"][3]["operand"]=target
            with self.subTest(target=target),self.assertRaisesRegex(aot.Unsupported,"forward branch"):
                aot.ctor_factory(*m,original_playerdata=True)
