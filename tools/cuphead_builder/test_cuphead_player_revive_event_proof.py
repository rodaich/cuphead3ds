import os
from pathlib import Path
from types import SimpleNamespace as S
from unittest import TestCase, skipUnless

try:
    from . import cuphead_player_revive_event_proof as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_player_revive_event_proof as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


class ReviveEventProofTests(TestCase):
    @skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"requires authorized original method audit")
    def test_exact_original_sources_and_explicit_null_clears(self):
        path=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
        game=read_methods(path,p.GAME)
        def instruction(row):
            arg=row.get("operand")
            if isinstance(arg,dict) and arg.get("kind")=="metadata_token":
                table={"MethodDef":6,"MemberRef":10,"Field":4,"MethodSpec":43,"TypeDef":2,"TypeRef":1}
                arg=S(value=table[arg["table"]]<<24|arg["rid"])
            return S(offset=row["offset"],opcode=S(name=row["opcode"]),operand=arg)
        for method,spec in p.DISPATCH.items():
            il=[instruction(row) for row in game[method]["instructions"]]
            self.assertEqual(p.dispatch_flow(il,spec),
                             "controller_center" if method==0x06003cb9 else "effect_world_position")
            for off,arg in ((spec[2],S(value=p.REV if spec[1]==p.PRE else p.PRE)),
                            (spec[2]+5,spec[5]+1),(spec[4],S(value=0x06003cbc))):
                mutated=il.copy()
                index=next(i for i,x in enumerate(il) if x.offset==off)
                mutated[index]=S(**{**vars(il[index]),"operand":arg})
                with self.subTest(method=method,site=off),self.assertRaises(p.ReviveEventProofError):
                    p.dispatch_flow(mutated,spec)
            if spec[6]:
                at=next(i for i,x in enumerate(il) if x.offset==spec[6])-1
                il[at]=S(**{**vars(il[at]),"opcode":S(name="ldarg.1")})
                with self.assertRaisesRegex(p.ReviveEventProofError,"clear"):
                    p.dispatch_flow(il,spec)

    @skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                "requires original exact game and signed mscorlib")
    def test_linked_original_slots_cas_and_direct_uses(self):
        path=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            result=p.prove_player_revive_events(md,read_methods(path,p.GAME),read_methods(path,p.CLR))
        finally:
            md.close()
        self.assertEqual(set(result["slots"]),{0x0400440c,0x0400440d})
        self.assertEqual(result["native_cas"],0x060038c4)
        self.assertEqual(result["dispatch"][0x06003cb9]["argument"],"controller_center")
        self.assertEqual(result["dispatch"][0x06003cba]["explicit_clear"],0x1c9178)
        self.assertFalse(result["covers_field_layout"])
