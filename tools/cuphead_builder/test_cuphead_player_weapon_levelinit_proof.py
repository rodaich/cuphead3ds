import os
from pathlib import Path
from types import SimpleNamespace as S
from unittest import TestCase, skipUnless

try:
    from . import cuphead_player_weapon_levelinit_proof as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
    from .cuphead_transform_list_proof import CORE
except ImportError:
    import cuphead_player_weapon_levelinit_proof as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata
    from cuphead_transform_list_proof import CORE


class WeaponLevelInitProofTests(TestCase):
    def test_empty_carrier_supports_either_valid_class_layout_but_not_auto(self):
        slot=S(Signature=bytes.fromhex("0611b414"),Flags=S(fdStatic=True,fdInitOnly=True,fdHasFieldRVA=True,
                                                       fdLiteral=False,fdHasDefault=False))
        root=S(TypeName="<PrivateImplementationDetails>",TypeNamespace="",FieldList=[S(row=slot)])
        flag=S(tdAutoLayout=False,tdSequentialLayout=True,tdExplicitLayout=False)
        carrier=S(TypeName="$ArrayType=36",Flags=flag,FieldList=[])
        layout=S(Parent=S(row=carrier),ClassSize=36,PackingSize=1)
        t=S(NestedClass=S(rows=[S(NestedClass=S(row=carrier),EnclosingClass=S(row=root))]),
            ClassLayout=S(rows=[layout]))
        p.validate_rva_carrier(t,root,carrier,slot)
        flag.tdSequentialLayout=False
        flag.tdExplicitLayout=True
        p.validate_rva_carrier(t,root,carrier,slot)
        for field,value,why in ((("flags","tdAutoLayout"),True,"opaque_value_shape"),
                                (("flags","tdSequentialLayout"),True,"opaque_value_shape"),
                                (("layout","ClassSize"),35,"value_size"),
                                (("layout","PackingSize"),3,"value_size"),
                                (("slot","fdHasFieldRVA"),False,"handle_signature")):
            obj={"flags":flag,"layout":layout,"slot":slot.Flags}[field[0]]
            old=getattr(obj,field[1])
            setattr(obj,field[1],value)
            try:
                with self.subTest(field=field),self.assertRaisesRegex(p.WeaponLevelInitProofError,why):
                    p.validate_rva_carrier(t,root,carrier,slot)
            finally:
                setattr(obj,field[1],old)

    def test_rva_initializer_fails_closed_on_non_file_backed_or_translated_bytes(self):
        offset,rva=0x200,0x2000
        section=S(VirtualAddress=rva,SizeOfRawData=64,PointerToRawData=offset)
        pe=S(__data__=b"\xff"*offset+b"\x42"*64,get_section_by_rva=lambda n:section,
             get_offset_from_rva=lambda n:offset+n-rva,get_data=lambda n,size:b"\x42"*size)
        self.assertEqual(p.checked_pe_file_backing(pe,rva+8),rva+8)
        with self.assertRaisesRegex(p.WeaponLevelInitProofError,"not_file_backed"):
            p.checked_pe_file_backing(pe,rva+29)
        pe.get_offset_from_rva=lambda n:offset+n-rva+1
        with self.assertRaisesRegex(p.WeaponLevelInitProofError,"file_span"):
            p.checked_pe_file_backing(pe,rva+8)
        pe.get_offset_from_rva=lambda n:offset+n-rva
        pe.get_data=lambda n,size:b"\x00"*size
        with self.assertRaisesRegex(p.WeaponLevelInitProofError,"mapping"):
            p.checked_pe_file_backing(pe,rva+8)

    @skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"requires authorized original method audit")
    def test_original_clr_array_branch_and_rng_stack_flow(self):
        source=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
        game=read_methods(source,p.GAME)
        def row(record):
            operand=record.get("operand")
            if isinstance(operand,dict) and operand.get("kind")=="metadata_token":
                table={"Field":4,"MethodDef":6,"MemberRef":10,"TypeRef":1}
                operand=S(value=(table[operand["table"]]<<24)|operand["rid"])
            return S(offset=record["offset"],opcode=S(name=record["opcode"]),operand=operand)
        il,ctor=([row(i) for i in game[k]["instructions"]] for k in (p.METHOD,p.CCTOR))
        p.flow(il,ctor)
        for index,change in ((10,{"operand":0x222b51}),(18,{"opcode":S(name="stloc.0")}),
                              (25,{"operand":S(value=0x0a000173)})):
            mutation=il.copy()
            mutation[index]=S(**{**vars(il[index]),**change})
            with self.subTest(index=index),self.assertRaises(p.WeaponLevelInitProofError):
                p.flow(mutation,ctor)
        original=ctor[6]
        ctor[6]=S(**{**vars(original),"operand":8})
        with self.assertRaisesRegex(p.WeaponLevelInitProofError,"initialization_order"):
            p.flow(il,ctor)

    @skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                "requires authorized exact linked game/Core/Mono DLLs")
    def test_linked_original_consumer_is_independent_of_initializer_publication(self):
        log=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            result=p.prove_player_weapon_levelinit_consumer(md,read_methods(log,p.GAME),read_methods(log,CORE))
        finally:
            md.close()
        self.assertEqual(result["array_local"],1)
        self.assertEqual(result["array_field"],0x04001216)
        self.assertFalse(result["initializer_verified"])
        self.assertNotIn("initializer_native",result)

    @skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                "requires authorized exact linked game/Core/Mono DLLs")
    def test_linked_original_rng_and_private_file_backed_array(self):
        log=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            game,core=read_methods(log,p.GAME),read_methods(log,CORE)
            result=p.prove_player_weapon_levelinit(md,game,core)
            self.assertEqual(len(p.extract_private_weapon_init_bytes(md,game,core)),36)
        finally:
            md.close()
        self.assertEqual(result["local_signature"],"070212903c1d08")
        self.assertEqual(result["rng_native"],0x06000b41)
        self.assertEqual(result["length"],9)
        self.assertTrue(result["initializer_verified"])
        self.assertFalse(result["covers_cctor_execution"])
        self.assertFalse(result["covers_native_rng"])
        self.assertNotIn("data",result)
