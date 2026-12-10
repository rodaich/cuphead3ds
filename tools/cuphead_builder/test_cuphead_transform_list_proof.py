"""Raw binding requires fresh source; original archived bodies validate the semantic shape."""
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

try:
    from . import cuphead_transform_list_proof as proof
except ImportError:
    import cuphead_transform_list_proof as proof


def instruction(i):
    arg=i.get("operand")
    if isinstance(arg,dict):
        table={"TypeDef":2,"Field":4,"MethodDef":6,"MemberRef":10,"TypeSpec":27,"MethodSpec":43}
        ident=table.get(arg.get("table"))
        arg=NS(value=(ident<<24)|arg["rid"]) if ident is not None else NS()
    return NS(offset=i["offset"],opcode=NS(name=i["opcode"]),operand=arg)


class TransformListProofTests(unittest.TestCase):
    def test_only_exact_local_methoddef_or_equivalent_memberref_resolves(self):
        def edge(table,row):
            return NS(table=NS(name=table),row=row)
        method=NS(Name="IndexOf",Signature=b"correct")
        overload=NS(Name="IndexOf",Signature=b"different")
        owner=NS(MethodList=[NS(row=method),NS(row=overload)])
        member=NS(Class=edge("TypeDef",owner),Name="IndexOf",Signature=b"correct")
        self.assertTrue(proof.resolves_local_method(edge("MethodDef",method),owner,method))
        self.assertTrue(proof.resolves_local_method(edge("MemberRef",member),owner,method))
        member.Class=edge("TypeRef",owner)
        self.assertFalse(proof.resolves_local_method(edge("MemberRef",member),owner,method))
        member.Class=edge("TypeDef",owner)
        member.Signature=b"different"
        self.assertFalse(proof.resolves_local_method(edge("MemberRef",member),owner,method))
        member.Signature=b"correct"
        owner.MethodList.append(NS(row=NS(Name="IndexOf",Signature=b"correct")))
        self.assertFalse(proof.resolves_local_method(edge("MemberRef",member),owner,method))

    def test_refuses_missing_canonical_data(self):
        with self.assertRaisesRegex(proof.TransformListProofError,"fresh_canonical"):
            proof.prove_transform_list(Path("/unused"),Path("/missing"))

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT"),"set CUPHEAD_PRIVATE_AUDIT")
    def test_original_comparer_and_null_order_control_flow(self):
        p=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])
        path=p/"CUPHEAD-MANAGED-METHODS.jsonl"
        if not path.is_file():
            path=p/"methods.jsonl"
        mono=proof.aot.read_methods(path,proof.CLR)
        game=proof.aot.read_methods(path,proof.GAME)
        core=proof.aot.read_methods(path,proof.CORE)
        g=lambda entries,rid:[instruction(i) for i in entries[0x06000000|rid]["instructions"]]
        # Contains skips Add only. It does not skip parent/scale updates.
        original_add=g(game,0xff2)
        proof.check_opcodes(original_add,edges={3:0x0a0006fa,8:0x0a00049e},branches={4:9})
        self.assertNotEqual(original_add[4].operand,original_add[-1].offset)
        proof.check_opcodes(g(mono,0xce8),proof.MONO_CCTOR_OPS,
                            {0:0x1b000084,2:0x1b000085,4:0x06000513,20:0x0a0000e6,21:0x0a0000e5},{5:20,19:22})
        proof.check_opcodes(g(mono,0xd28),proof.MONO_CONTAINS_OPS,{6:0x2b000034})
        proof.check_opcodes(g(mono,0x479),proof.MONO_INDEX_OPS,{28:0x0a000031,36:0x1b00002f,38:0x0a000032},
                            {32:46,39:42,48:33})
        default=g(mono,0xcf0)
        proof.check_opcodes(default,proof.MONO_DEFAULT_OPS,{12:0x06000002},{2:8})
        default[2].operand=default[3].offset
        with self.assertRaisesRegex(proof.TransformListProofError,"wrong_original_branch"):
            proof.check_opcodes(default,proof.MONO_DEFAULT_OPS,{12:0x06000002},{2:8})
        proof.check_opcodes(g(core,0xf9d),proof.UNITY_EQUALS_OPS,{18:0x06000f9f})
        compare=g(core,0xf9f)
        proof.check_opcodes(compare,proof.UNITY_COMPARE_OPS,{19:0x06000fa0,27:0x06000fa0,34:0x0a000095})
        compare[34].operand.value=0x0a000096
        with self.assertRaisesRegex(proof.TransformListProofError,"wrong_original_operand"):
            proof.check_opcodes(compare,proof.UNITY_COMPARE_OPS,{34:0x0a000095})

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires original raw DLL and fresh canonical audit")
    def test_exact_raw_scope(self):
        out=proof.prove_transform_list(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]),
                                      Path(os.environ["CUPHEAD_PRIVATE_AUDIT"]))
        self.assertTrue(out["original_transform_list_comparer_verified"])
        self.assertFalse(out["list_growth_bound"])
