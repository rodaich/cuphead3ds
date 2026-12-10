"""Test original factory LevelInit virtual slot proof without calling lifecycle."""
import copy
import os
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

try:
    from . import cuphead_player_levelinit_proof as proof
    from .cuphead_arm11_aot import read_methods
except ImportError:
    import cuphead_player_levelinit_proof as proof
    from cuphead_arm11_aot import read_methods


def link(row, table):
    return NS(row=row, table=NS(name=table))


def ctype(name, parent=None):
    return NS(TypeName=name,TypeNamespace="",Extends=link(parent,"TypeDef"),Flags=NS(tdAbstract=False),
              MethodList=[],FieldList=[])


def fixture():
    t=[None]*(0x0ac8)
    m=[None]*0x4102
    base=ctype("AbstractPlayerController")
    t[(proof.CONTROLLER&0xffffff)-1]=base
    player_id=ctype("PlayerId")
    enum_base=ctype("Enum")
    enum_base.TypeNamespace="System"
    player_id.Extends=link(enum_base,"TypeRef")
    player_id.FieldList=[link(NS(Name="value__",Signature=b"\x06\x08",Flags=
                                 NS(fdStatic=False,fdRTSpecialName=True,fdSpecialName=True)),"Field")]
    t[(proof.PLAYER_ID&0xffffff)-1]=player_id
    for token,(name,mid,_) in ((proof.CONTROLLER,("AbstractPlayerController",proof.DECLARATION,None)),
                              *proof.ROUTES.items()):
        is_root=token==proof.CONTROLLER
        owner=base if is_root else ctype(name,base)
        method=NS(Name="LevelInit", Signature=bytes.fromhex(proof.SIGNATURE),Rva=100,
                  Flags=NS(mdStatic=False,mdVirtual=True,mdFamily=True,mdFinal=False,mdAbstract=False,
                           mdNewSlot=is_root,mdReuseSlot=not is_root),
                  ImplFlags=NS(miIL=True,miManaged=True,miInternalCall=False))
        owner.MethodList=[link(method,"MethodDef")]
        t[(token&0xffffff)-1]=owner
        m[(mid&0xffffff)-1]=method
    return NS(TypeDef=NS(rows=t),MethodDef=NS(rows=m),MethodImpl=NS(rows=[]))


CLONE_PROOF={o:(r,t) for o,r,t in ((0x211c9a,0x282,0x02000a1d),(0x211cb4,0x283,0x02000a99),
                                  (0x211cce,0x284,0x020009dd))}
TARGETS={t:m for t,(_,m,_) in proof.ROUTES.items()}


class LevelInitSlotTests(unittest.TestCase):
    def test_three_exact_overrides_never_base(self):
        t=fixture()
        self.assertEqual(proof.prove_slot_rows(t),TARGETS)
        m=t.MethodDef.rows[(0x06003d63&0xffffff)-1]
        m.Flags.mdNewSlot=True
        m.Flags.mdReuseSlot=False
        with self.assertRaisesRegex(ValueError,"wrong_virtual_slot_flags"):
            proof.prove_slot_rows(t)

    def test_refuses_explicit_redirect_and_no_base_fallback(self):
        t=fixture()
        level=t.TypeDef.rows[(0x02000a1d&0xffffff)-1]
        t.MethodImpl.rows=[NS(Class=link(level,"TypeDef"),
                              MethodDeclaration=link(t.MethodDef.rows[(proof.DECLARATION&0xffffff)-1],"MethodDef"),
                              MethodBody=level.MethodList[0])]
        with self.assertRaisesRegex(ValueError,"explicit_slot_redirect"):
            proof.prove_slot_rows(t)
        t.MethodImpl.rows=[]
        level.MethodList=[]
        with self.assertRaises(ValueError):
            proof.prove_slot_rows(t)

    def test_archived_factory_guards(self):
        archive=os.getenv("CUPHEAD_PRIVATE_AUDIT")
        if not archive:
            self.skipTest("private managed audit required")
        audit=Path(archive)/"CUPHEAD-MANAGED-METHODS.jsonl"
        record=read_methods(audit if audit.is_file() else Path(archive)/"methods.jsonl",proof.GAME)[proof.FACTORY]
        self.assertEqual(proof.check_factory_flow(record,CLONE_PROOF)[31]["offset"],proof.OFFSET)
        broken=copy.deepcopy(record)
        broken["instructions"][8]["operand"]=proof.BRANCHES[0]
        with self.assertRaisesRegex(ValueError,"factory_flow_changed"):
            proof.check_factory_flow(broken,CLONE_PROOF)
        with self.assertRaisesRegex(ValueError,"unverified_clone_receivers"):
            proof.check_factory_flow(record,{**CLONE_PROOF,0x211c9a:(0x282,proof.CONTROLLER)})

    def test_actual_raw_original_if_available(self):
        audit,dll=(os.getenv(k) for k in ("CUPHEAD_PRIVATE_AUDIT","CUPHEAD_ORIGINAL_GAME_ASSEMBLY"))
        if not (audit and dll):
            self.skipTest("original managed audit and DLL required")
        record=read_methods(Path(audit)/"CUPHEAD-MANAGED-METHODS.jsonl",proof.GAME)[proof.FACTORY]
        out=proof.prove_original_factory_levelinit(dll,record,CLONE_PROOF)
        self.assertEqual(out,dict(offset=proof.OFFSET,declaration=proof.DECLARATION,targets=TARGETS))
