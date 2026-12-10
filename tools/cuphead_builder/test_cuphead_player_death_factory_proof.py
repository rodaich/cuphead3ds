import os
from pathlib import Path
from types import SimpleNamespace as S
from unittest import TestCase, skipUnless

try:
    from . import cuphead_player_death_factory_proof as p, cuphead_arm11_aot as aot
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_player_death_factory_proof as p
    import cuphead_arm11_aot as aot
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


class DeathFactoryProofTests(TestCase):
    @skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"requires authorized original audit")
    def test_original_typed_clone_and_unchanged_arguments(self):
        path=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
        records=read_methods(path,p.GAME)[p.FACTORY]["instructions"]
        def row(i):
            op=i.get("operand")
            if isinstance(op,dict):
                if op["kind"]=="string":
                    op=S(value=int.from_bytes(bytes.fromhex(i["bytes"])[1:],"little"))
                else:
                    table={"MethodSpec":43,"MethodDef":6,"MemberRef":10}[op["table"]]
                    op=S(value=table<<24|op["rid"])
            return S(offset=i["offset"],opcode=S(name=i["opcode"]),operand=op,
                     get_bytes=lambda:bytes.fromhex(i["bytes"]))
        il=[row(i) for i in records]
        p.validate_factory_flow(il)
        for index,change in ((1,{"operand":S(value=0x2b000294)}),(15,{"get_bytes":lambda:b"\x0e\x06"}),
                             (18,{"opcode":S(name="ldarg.0")})):
            bad=il.copy()
            bad[index]=S(**{**vars(bad[index]),**change})
            with self.subTest(index=index),self.assertRaises(p.DeathFactoryProofError):
                p.validate_factory_flow(bad)

    @skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE") or os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                "requires authorized original audit")
    def test_compiler_crosses_clone_without_skipping_original_name_api(self):
        archive=os.getenv("CUPHEAD_LOCAL_ARCHIVE")
        path=Path(archive)/"methods.jsonl" if archive else Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        record=read_methods(path,p.GAME)[p.FACTORY]
        b=dict(factory=p.FACTORY,type=p.OWNER,template_field=p.FIELD,instantiate_site=p.SITE,method_spec=p.SPEC,
               wrapper=p.WRAPPER,null_check=p.PRECHECK,native_clone=p.CLONE,name_get=p.GET_NAME,name_set=p.SET_NAME,
               name_replace=p.REPLACE,name_empty=p.EMPTY,init=p.INIT,init_site=0x1c8b30,
               covers_prefab_materialization=False,covers_factory_execution=False)
        receipt=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,
                     call_offset=1,player_death_factory=b)
        methods={0x060012c4:{},p.FACTORY:record}
        cfg=dict(player_find_proof=receipt,unity_registry=True,enum32={"0x02000ac8":"08","0x02000ad0":"08"},
                 ref_types={"0x020009d2":"AbstractPlayerController","0x02000ac9":"PlayerInput","0x02000a09":"PlayerDeathEffect"},
                 external_types={"0x0100000b":"UnityEngine.Vector2"},value_types={"0x0100000b":8})
        with self.assertRaisesRegex(aot.Unsupported,"IL_1c8b0d callvirt"):
            aot.emit_c(methods,[p.FACTORY],**cfg)
        with self.assertRaisesRegex(aot.Unsupported,"IL_1c8b30 callvirt"):
            aot.emit_c(methods,[p.FACTORY],managed_strings=True,**cfg)
        receipt.pop("player_death_factory")
        with self.assertRaisesRegex(aot.Unsupported,"IL_1c8b05 call"):
            aot.emit_c(methods,[p.FACTORY],**cfg)

    @skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                "requires linked original game and CoreModule DLLs")
    def test_linked_original_death_factory_closed_clone(self):
        path=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            out=p.prove_player_death_factory(md,read_methods(path,p.GAME),read_methods(path,p.CORE))
        finally:
            md.close()
        self.assertEqual(out["method_spec"],0x2b000293)
        self.assertEqual(out["native_clone"],0x06000f82)
        self.assertEqual(out["init"],0x06003cb3)
        self.assertFalse(out["covers_prefab_materialization"])
        self.assertFalse(out["covers_factory_execution"])
