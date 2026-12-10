"""Check original ground death through the next true startup boundary."""
import os
from pathlib import Path
from unittest import TestCase, skipUnless

try:
    from . import cuphead_arm11_aot as aot, cuphead_level_player_death_proof as p
    from . import test_cuphead_plane_player_startdead as shared
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_level_player_death_proof as p
    import test_cuphead_plane_player_startdead as shared
    from cuphead_collision_layout import Metadata


class LevelPlayerDeathProofTests(TestCase):
    @skipUnless(shared.audit(),"requires authorized original audit")
    def test_original_ground_death_both_gravity_routes_reach_pause_without_substitutes(self):
        game=aot.read_methods(shared.audit(),p.GAME)
        methods,opts=shared.fixture(game)
        methods.pop(0x06004107)
        methods.update({t:dict(game[t]) for t in (p.CALLER,p.CENTER_HANDLER,0x06003d58,0x06003d86,0x06003b35)})
        opts["base_prefixes"]["0x02000a1d"]="0x020009d2"
        opts["ref_types"]["0x02000a1f"]="LevelPlayerMotor"
        opts["fields"]["0x040044af"]=dict(owner="LevelPlayerController",owner_token="0x02000a1d",
            symbol="LevelPlayerController::deathEffect",signature_hex="0612a824",offset=8,object_size=16)
        find=opts["player_find_proof"]
        find.pop("plane_player_startdead")
        original=methods[p.CALLER]["instructions"]
        p.verify_death_route(shared.raw(original))
        with self.assertRaisesRegex(aot.Unsupported,"IL_21d0ba callvirt"):
            aot.emit_c(methods,[p.CALLER],**opts)
        find["level_player_death"]=dict(method=p.CALLER,owner=p.OWNER,world=p.WORLD,y_read=p.Y_READ,
            y_store=p.Y_WRITE,project=p.PROJECT,center_site=p.CENTER,center_declaration=p.CENTER_SLOT,
            center_method=p.CENTER_HANDLER,revive_delta=p.REVIVE_DELTA)
        # Success means the full reverse-gravity branch and event hookup
        # have both been checked up to the next genuine unresolved static.
        with self.assertRaisesRegex(aot.Unsupported,"IL_21d157 ldsfld"):
            aot.emit_c(methods,[p.CALLER],**opts)
        edits=((0x21d0cb,0x21d0df,"ground OnDeath branch changed"),
               (0x21d0df,"local(0x0000)","vector borrow inputs changed"),
               (0x21d0fa,1.0,"vector borrow inputs changed"))
        for site,bad,label in edits:
            methods[p.CALLER]["instructions"]=[dict(i,operand=bad) if i["offset"]==site else i for i in original]
            with self.subTest(site=site),self.assertRaisesRegex(aot.Unsupported,label):
                aot.emit_c(methods,[p.CALLER],**opts)

    @skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and shared.audit(),"requires linked original images")
    def test_linked_original_ground_center_slot_and_reversed_gravity_flow(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            out=p.prove_level_player_death(md,aot.read_methods(shared.audit(),p.GAME))
        finally:
            md.close()
        self.assertEqual(out["center_method"],p.CENTER_HANDLER)
        self.assertEqual(out["world"],p.WORLD)
