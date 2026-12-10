"""Compile original arcade death without turning it into a different player mode."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
from unittest import TestCase, skipUnless

try:
    from . import cuphead_arm11_aot as aot, cuphead_arcade_player_death_proof as p
    from . import test_cuphead_fixed_time as arm, test_cuphead_plane_player_startdead as shared
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_arcade_player_death_proof as p
    import test_cuphead_fixed_time as arm
    import test_cuphead_plane_player_startdead as shared
    from cuphead_collision_layout import Metadata


class ArcadePlayerDeathTests(TestCase):
    @skipUnless(shared.audit(),"requires authorized original audit")
    def test_original_arcade_death_position_flags_and_two_revive_subscriptions(self):
        game=aot.read_methods(shared.audit(),p.GAME)
        methods,opts=shared.fixture(game)
        methods[p.CALLER]=dict(game[p.CALLER])
        methods.pop(0x06004107)
        opts["base_prefixes"]["0x020009dd"]="0x020009d2"
        opts["ref_types"]["0x020009dd"]="ArcadePlayerController"
        opts["fields"]["0x04004317"]=dict(owner="ArcadePlayerController",owner_token="0x020009dd",
            symbol="ArcadePlayerController::deathEffect",signature_hex="0612a824",offset=8,object_size=16)
        # This test records the original base OnDeath argument and factory
        # inputs in fixture storage; it cannot simulate their real callbacks.
        opts["fields"]["0x0400fff6"]=dict(owner="AbstractPlayerController",owner_token="0x020009d2",
            symbol="AbstractPlayerController::fixtureBaseId",signature_hex="0608",offset=12,object_size=16)
        methods[0x06003b35]=dict(game[0x06003b35],local_signature_hex="",instructions=[
            dict(offset=0,opcode="ldarg.0"),dict(offset=1,opcode="ldarg.1"),
            dict(offset=2,opcode="stfld",operand=dict(kind="metadata_token",table="Field",rid=0xfff6,
                symbol="AbstractPlayerController::fixtureBaseId",declaring_type_token="0x020009d2")),
            dict(offset=7,opcode="ret")])
        find=opts["player_find_proof"]
        find.pop("plane_player_startdead")
        with self.assertRaisesRegex(aot.Unsupported,"IL_2139b0 callvirt"):
            aot.emit_c(methods,[p.CALLER],**opts)
        find["arcade_player_death"]=dict(method=p.CALLER,owner=p.OWNER,world_site=p.WORLD,project_site=p.PROJECT,
            field=p.PREFAB_FIELD,factory_flags=(0,1),revive_delta=p.REVIVE_DELTA)
        original=methods[p.CALLER]["instructions"]
        p.verify_route(shared.raw(original))
        code=aot.emit_c(methods,[p.CALLER],**opts)
        self.assertIn("cup_u_read_transform_world_position(",code)
        self.assertNotIn("cup_u_set_gameobject_active_scoped(",code)
        self.assertEqual(code.count("=cup_player_revive_delegate_new(self,"),2)
        methods[p.CALLER]["instructions"]=[dict(i,opcode="ldc.i4.1") if i["offset"]==0x2139c5 else i for i in original]
        with self.assertRaisesRegex(aot.Unsupported,"factory flags changed"):
            aot.emit_c(methods,[p.CALLER],**opts)
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                obj,elf,ld=(root/n for n in ("arcade.o","arcade.elf","entry.ld"))
                compiler=shlex.split(os.environ["ARM11_CC"])
                aot.compile_object(code,obj,compiler)
                ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
                native=Path(__file__).with_name("native")
                units=("cuphead_arcade_player_death_test","cuphead_player_revive_delegate",
                       "cuphead_delegate","cuphead_unity_objects","cuphead_managed_string","cuphead_object_arena")
                subprocess.run([*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                    "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                    *[str(native/(u+".c")) for u in units],str(obj),"-o",str(elf)],check=True)
                arm.FixedTimeTests.run_elf(self,elf,instruction_budget=200000)

    @skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and shared.audit(),"requires linked original images")
    def test_arcade_raw_death_route_and_original_prefab_field(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            out=p.prove_arcade_player_death(md,aot.read_methods(shared.audit(),p.GAME))
        finally:
            md.close()
        self.assertEqual(out["factory_flags"],(0,1))
        self.assertEqual(out["field"],p.PREFAB_FIELD)
