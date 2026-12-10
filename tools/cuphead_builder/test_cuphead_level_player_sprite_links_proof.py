import os
from pathlib import Path
from types import SimpleNamespace as S
from unittest import TestCase, skipUnless

try:
    from . import cuphead_level_player_sprite_links_proof as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_level_player_sprite_links_proof as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


class SpriteLinksProofTests(TestCase):
    @skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"requires authorized original audit")
    def test_actual_original_branch_stack_sequences(self):
        path=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
        game=read_methods(path,p.GAME)
        def instr(row):
            arg=row.get("operand")
            if isinstance(arg,dict):
                table={"Field":4,"MethodDef":6,"MemberRef":10,"MethodSpec":43}[arg["table"]]
                arg=S(value=(table<<24)|arg["rid"])
            return S(offset=row["offset"],opcode=S(name=row["opcode"]),operand=arg)
        code=[instr(row) for row in game[p.SET_SPRITES]["instructions"]]
        p.exact_flow(code)
        for site,bad in ((0x21b100,0x21b105),(0x21b116,0x21b133),(0x21b10c,S(value=0x2b00001c)),
                         (0x21b133,S(value=0x0a0002f5))):
            i=next(i for i,x in enumerate(code) if x.offset==site)
            altered=code.copy()
            altered[i]=S(offset=site,opcode=code[i].opcode,operand=bad)
            with self.subTest(site=site),self.assertRaises(p.SpriteLinksProofError):
                p.exact_flow(altered)

    @skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                "requires the linked original game and CoreModule images")
    def test_linked_original_sprite_wrapper_and_material_instancing_boundary(self):
        path=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            out=p.prove_level_player_sprite_links(md,read_methods(path,p.GAME),read_methods(path,p.CORE))
        finally:
            md.close()
        self.assertEqual(out["set_active_icall"],0x06000489)
        self.assertEqual(out["component_icall"],0x06000469)
        self.assertEqual(out["get_material_icall"],0x0600059f)
        self.assertEqual(out["material_semantics"],"renderer_instance_not_shared")
        self.assertFalse(out["covers_material_instancing"])
