"""Original PlayerId naming is scoped to LevelInit's real name setter."""
import os
from pathlib import Path
import shlex
import tempfile
import unittest

from tools.cuphead_builder import cuphead_arm11_aot as aot
from tools.cuphead_builder import cuphead_playerid_format_proof as proof
from tools.cuphead_builder.cuphead_collision_layout import Metadata

ROW=0x06003b31


def fixture():
    def operand(table,rid,symbol,signature=None,scope=None,key=None):
        return dict(kind="metadata_token",table=table,rid=rid,symbol=symbol,signature_hex=signature,
                    scope_assembly=scope,scope_public_key_token=key)
    steps=(
        (0x21218b,"ldarg.0","02",None),
        (0x21218c,"ldarga.s","0f01",1),
        (0x21218e,"constrained.","fe16c80a0002",operand("TypeDef",0xac8,"PlayerId")),
        (0x212194,"callvirt","6f2704000a",operand("MemberRef",0x427,"System.Object::ToString",
                                                   "20000e","mscorlib","b77a5c561934e089")),
        (0x212199,"call","282b04000a",operand("MemberRef",0x42b,"UnityEngine.Object::set_name",
                                               "2001010e","UnityEngine.CoreModule","")),
        (0x21219e,"ret","2a",None),
    )
    method=dict(assembly=proof.GAME,declaring_type_token="0x020009d2",type="AbstractPlayerController",
        name="LevelInit",signature_hex="20010111ab20",is_static=False,body_status="decoded",
        exception_handlers=[],instructions=[dict(offset=i,opcode=op,bytes=b,operand=arg) for i,op,b,arg in steps])
    receipt=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
        playerid_names=dict(caller=ROW,sites=proof.SITES,names=tuple(zip((0,1,2,-1),proof.NAMES)),
                            default_numeric_implemented=False),
        player_object_name=dict(caller=ROW,site=0x212199,member=0x0a00042b,engine=0x06000f90))
    opts=dict(enum32={"0x02000ac8":"08"},ref_types={"0x020009d2":"AbstractPlayerController"},
              unity_registry=True,managed_strings=True)
    return {ROW:method,0x060012c4:{}},receipt,opts


class PlayerIdFormatTests(unittest.TestCase):
    @staticmethod
    def emit(data):
        methods,receipt,opts=data
        return aot.emit_c(methods,[ROW],player_find_proof=receipt,**opts)

    def test_exact_emission_and_signed_case(self):
        src=self.emit(fixture())
        self.assertIn("case 0xffffffffu:",src)
        self.assertIn("switch (arg0)",src)
        self.assertIn("default: __builtin_trap()",src)
        self.assertIn("cup_u_set_player_controller_object_name(self,p_1)",src)
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as tmp:
                aot.compile_object(src,Path(tmp)/"name.o",shlex.split(os.environ["ARM11_CC"]))

    def test_wrong_constrained_type_tostring_scope_and_setter_refused(self):
        for idx,key,value in ((1,"operand",0),(2,"bytes","fe16c90a0002"),(3,"scope_assembly","Other"),
                              (4,"rid",0x42c)):
            data=fixture()
            ins=data[0][ROW]["instructions"][idx]
            (ins["operand"] if isinstance(ins["operand"],dict) and key not in ins else ins)[key]=value
            with self.subTest(idx=idx),self.assertRaises(aot.Unsupported):
                self.emit(data)
        data=fixture()
        data[1]["playerid_names"]["names"]=tuple(zip((0,1,0,2),proof.NAMES))
        with self.assertRaises(aot.Unsupported):
            self.emit(data)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "needs original game and signed Mono image")
    def test_exact_original_playerid_and_mono_name_route(self):
        path=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            facts=proof.prove_playerid_format(md,aot.read_methods(path,proof.GAME),aot.read_methods(path,proof.CLR))
        finally:
            md.close()
        self.assertEqual(facts["sites"],proof.SITES)
        self.assertEqual(tuple(name for _,name in facts["names"]),proof.NAMES)
        self.assertFalse(facts["default_numeric_implemented"])
