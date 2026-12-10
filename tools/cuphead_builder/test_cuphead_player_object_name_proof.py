"""Exercise the exact native method gate independently of the optional game files."""
import os
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import TestCase, skipUnless

try:
    from . import cuphead_player_object_name_proof as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_player_object_name_proof as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


class PlayerObjectNameProofTests(TestCase):
    def test_direct_icall_enforces_flags_and_exact_owner(self):
        flag=NS(mdPublic=True,mdSpecialName=True,mdStatic=False,mdVirtual=False,
                mdAbstract=False,mdPinvokeImpl=False)
        impl=NS(miInternalCall=True,miManaged=True,miNative=False,miUnmanaged=False)
        setter=NS(Name="set_name",Signature=bytes.fromhex("2001010e"),Rva=0,Flags=flag,ImplFlags=impl)
        obj=NS(TypeName="Object",TypeNamespace="UnityEngine",MethodList=[NS(row=setter)])
        core=NS(TypeDef=NS(rows=[None]*(p.OBJECT-1)+[obj]),
                MethodDef=NS(rows=[None]*((p.NAME_METHOD&0xffffff)-1)+[setter]))
        p.verify_setter(core,obj)
        for field, new in ((flag,{"mdVirtual":True}),(impl,{"miInternalCall":False}),
                           (setter,{"Rva":8}),(obj,{"TypeNamespace":"Other"})):
            for attr,value in new.items():
                prior=getattr(field,attr)
                setattr(field,attr,value)
                try:
                    with self.assertRaises(ValueError):
                        p.verify_setter(core,obj)
                finally:
                    setattr(field,attr,prior)

    @skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                "requires the original linked assemblies and private audit")
    def test_exact_original_call_links_direct_core_internal_call(self):
        audit=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            try:
                linked=p.prove_original_controller_object_name(md,read_methods(audit,"Assembly-CSharp.dll"))
            except Exception:
                self.fail("player_object_name_original_metadata_unverified")
            self.assertEqual(linked,{"caller":0x06003b31,"site":0x212199,
                                     "member":0x0a00042b,"engine":0x06000f90})
        finally:
            md.close()
