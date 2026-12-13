from contextlib import ExitStack
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from tools.cuphead_builder import cuphead_start_preload_arm as preload


class StartPreloadTests(unittest.TestCase):
    def test_proof_errors_only_publish_fixed_phase(self):
        for phase in preload.PreloadPhase:
            with self.subTest(phase=phase):
                def fail(md,game,digest,mark):
                    mark(phase)
                    raise ValueError("private fixture content")
                with patch.object(preload,"_prove",side_effect=fail):
                    with self.assertRaises(preload.PreloadProofError) as raised:
                        preload.prove(None,None,None)
                    self.assertIs(raised.exception.phase,phase)
                    self.assertEqual(str(raised.exception),"start_preload_original_unverified")
                    self.assertTrue(raised.exception.__suppress_context__)

    def test_verified_slots_do_not_mask_options_layout_identity_checks(self):
        """Regression for a slot variable shadowing Python's metadata identity builtin."""
        image=object()
        assembly=object()
        base=NS(kind="TypeRef",row=NS(name="System.Object",ResolutionScope=assembly))
        enum_base=NS(kind="TypeRef",row=NS(name="System.Enum",ResolutionScope=assembly))
        cls=NS(name="AssetLoaderOption",Flags=NS(tdAutoLayout=True),Extends=base)
        none=NS(Name="None")
        enum=NS(Extends=enum_base,FieldList=[NS(row=none)])
        const=NS(Parent=NS(kind="Field",row=none),Type=8,Value=bytes(4))
        storage={
            id(cls):(("0x04001519","<type>k__BackingField",b"\x06\x11\x8e\xa0"),
                     ("0x0400151a","<context>k__BackingField",b"\x06\x1c")),
            id(enum):(("0x0400151b","value__",b"\x06\x08"),),
        }
        raw=NS(generic=set(),explicit=set(),row_fields=lambda c:storage[id(c)],
               asset_loader_prefix=lambda _:None)
        scope=NS(kind="TypeSpec",row=NS(Signature=b"exact closed owner"))
        leaf=NS(Extends=scope)
        members={n:NS(Name=name,Signature=bytes.fromhex(sig),Class=scope)
                 for n,name,sig in [(0x664,"GetPreloadAssetNames","00011d0e0e"),
                                    (0x665,"LoadAsset","000212450e128e9c"),
                                    (0x666,"GetPreloadAssetNames","00011d0e0e"),
                                    (0x667,"LoadAsset","000212450e128e9c")]}
        entries={("TypeDef",0x3a7):cls,("TypeDef",0x3a8):enum,("TypeDef",0x3b2):leaf,
                 ("TypeDef",0x3af):leaf,("Field",0x151c):none,("Assembly",1):assembly}
        entries.update({("MemberRef",rid):member for rid,member in members.items()})
        slots={f"0x{0x04000000|rid:08x}":dict(offset=off,signature_hex=sig,object_size=92)
               for rid,(off,sig) in preload.SLOTS.items()}
        md=NS(game=NS(net=NS(mdtables=image)),directory=Path("."),
              load=lambda _:NS(net=NS(mdtables=assembly)))
        def scoped(ref,target,name):
            return ref is target is assembly and name=="mscorlib"
        fake={
            "at":lambda _,table,rid:entries[table,rid],
            "rows":lambda _,table:[const] if table=="Constant" else [],
            "blob":lambda data:data,
            "table_name":lambda wrapper:wrapper.kind,
            "type_name":lambda row:row.name,
            "same_assembly":scoped,
        }
        with ExitStack() as stack:
            for name,replacement in fake.items():
                stack.enter_context(patch.object(preload,name,side_effect=replacement))
            stack.enter_context(patch.object(preload,"verify_archive",return_value="fixture_title"))
            stack.enter_context(patch.object(preload,"exact_body"))
            stack.enter_context(patch.object(preload,"prove_iterator_storage",return_value=(slots,{"0x02000e8e":92})))
            stack.enter_context(patch.object(preload,"RawStorage",return_value=raw))
            with self.assertRaises(preload.PreloadProofError) as raised:
                preload.prove(md,{},None)
            self.assertIs(raised.exception.phase,preload.PreloadPhase.SCENE_MEMBER)
            raw.generic.add(id(cls))
            with self.assertRaises(preload.PreloadProofError) as raised:
                preload.prove(md,{},None)
            self.assertIs(raised.exception.phase,preload.PreloadPhase.OPTIONS_LAYOUT)

    def test_invalid_original_title_never_emits(self):
        for title in ("", "scene/title", "a"*81, "i\u0302"):
            with self.subTest(title=title):
                with self.assertRaisesRegex(ValueError,"start_preload_original_unverified"):
                    preload.emit(title)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_preload_order_and_integer_scene_handoff(self):
        preload.verify_arm11(preload.emit("fixture_title"),os.environ["ARM11_CC"])
