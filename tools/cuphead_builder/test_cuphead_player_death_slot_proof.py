import os
from pathlib import Path
from types import SimpleNamespace as S
import unittest

try:
    from . import cuphead_player_death_slot_proof as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_player_death_slot_proof as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


def method(**attrs):
    f=dict(mdVirtual=True,mdNewSlot=False,mdReuseSlot=True,mdStatic=False,mdFamily=True,
           mdFinal=False,mdAbstract=False,mdPinvokeImpl=False)
    f.update(attrs)
    return S(Flags=S(**f),Rva=1,ImplFlags=S(miIL=True,miManaged=True,miInternalCall=False))


class PlayerDeathSlotTests(unittest.TestCase):
    def test_virtual_reuse_hiding_and_final(self):
        parent=method(mdNewSlot=True,mdReuseSlot=False)
        override=method()
        self.assertIs(p.pick_slot(parent,False,override),override)
        self.assertIs(p.pick_slot(parent,False,None),parent)
        self.assertIs(p.pick_slot(parent,False,method(mdVirtual=False)),parent)
        self.assertIs(p.pick_slot(parent,False,method(mdNewSlot=True,mdReuseSlot=False)),parent)
        with self.assertRaises(p.PlayerDeathSlotError):
            p.pick_slot(parent,True,override)
        with self.assertRaises(p.PlayerDeathSlotError):
            p.pick_slot(parent,False,method(mdAbstract=True))

    @unittest.skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"requires authorized original IL audit")
    def test_original_decoded_tail_and_branch_guard(self):
        log=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
        m=read_methods(log,p.GAME)[p.LEVEL_INIT]
        def instr(r):
            arg=r.get("operand")
            if isinstance(arg,dict) and arg.get("table")=="MethodDef":
                arg=S(value=0x06000000|arg["rid"])
            return S(offset=r["offset"],opcode=S(name=r["opcode"]),operand=arg,
                     get_bytes=lambda: bytes.fromhex(r["bytes"]))
        rows=[instr(r) for r in m["instructions"]]
        p.exact_tail(rows)
        for ix in (-7,-4,-3,-2):
            altered=rows.copy()
            altered[ix]=S(**vars(rows[ix]))
            altered[ix].operand=S(value=42)
            with self.assertRaisesRegex(p.PlayerDeathSlotError,"operands"):
                p.exact_tail(altered)
        altered=[S(opcode=S(name="br"),operand=p.SITES[0]),*rows]
        with self.assertRaisesRegex(p.PlayerDeathSlotError,"branch_entry"):
            p.exact_tail(altered)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "requires signed linked original game and private audit")
    def test_exact_original_death_slot_and_runtime_delegate(self):
        log=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            out=p.prove_player_death_slot(md,read_methods(log,p.GAME))
        finally:
            md.close()
        self.assertEqual(out["targets"],{0x02000a1d:0x06003d64,0x02000a99:0x06004105,0x020009dd:0x06003b90})
        self.assertEqual(out["sites"],p.SITES)
        self.assertFalse(out["covers_callback_execution"])
