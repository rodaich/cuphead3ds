"""Normal plane OnDeath keeps its live world coordinates and true pause branch."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
from unittest import TestCase, skipUnless
from unittest.mock import patch

try:
    from . import cuphead_arm11_aot as aot, cuphead_plane_player_death_proof as p, cuphead_pause_state_proof as pause
    from . import test_cuphead_fixed_time as arm, test_cuphead_plane_player_startdead as shared
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_plane_player_death_proof as p
    import cuphead_pause_state_proof as pause
    import test_cuphead_fixed_time as arm
    import test_cuphead_plane_player_startdead as shared
    from cuphead_collision_layout import Metadata


class PlanePlayerDeathTests(TestCase):
    @skipUnless(shared.audit(),"requires authorized original audit")
    def test_original_plane_effect_plane_flags_and_conditional_real_unpause_call(self):
        game=aot.read_methods(shared.audit(),p.GAME)
        methods,opts=shared.fixture(game)
        methods.pop(0x06004107)
        methods.update({t:dict(game[t]) for t in (p.METHOD,0x06003b35,pause.UNPAUSE)})
        methods[0x06003b35].update(local_signature_hex="",instructions=[dict(offset=0,opcode="ret")])
        opts["enum32"]["0x020009cb"]="08"
        find=opts["player_find_proof"]
        find.pop("plane_player_startdead")
        find["pause_state"]=dict(field=pause.FIELD,owner=pause.OWNER,enum=pause.ENUM,values=(0,1),cctor=pause.CCTOR,
            reads=pause.READS,writes=pause.WRITES,requires_real_cctor=True,covers_cross_assembly_writes=False,
            covers_unpause_execution=False)
        original=methods[p.METHOD]["instructions"]
        p.verify_plane_route(shared.raw(game[p.ARCADE]["instructions"]),shared.raw(original))
        with self.assertRaisesRegex(aot.Unsupported,"IL_233a30 callvirt"):
            aot.emit_c(methods,[p.METHOD],**opts)
        find["plane_player_death"]=dict(method=p.METHOD,owner=p.OWNER,world_site=p.WORLD,project_site=p.PROJECT,
            field=p.EFFECT_FIELD,factory_flags=(1,1),revive_delta=p.REVIVE_DELTA,
            pause_site=0x233a73,unpause_site=0x233a7e)
        # Do not substitute the original Unpause in the compiler. Its real
        # finally/AudioListener/scene effects cannot be bypassed at runtime.
        with self.assertRaisesRegex(aot.Unsupported,"0x06003aea PauseManager::Unpause: exception handlers"):
            aot.emit_c(methods,[p.METHOD],**opts)
        methods[p.METHOD]["instructions"]=[dict(i,opcode="ldc.i4.0") if i["offset"]==0x233a45 else i for i in original]
        with self.assertRaisesRegex(aot.Unsupported,"normal Plane OnDeath prefab field or factory flags changed"):
            aot.emit_c(methods,[p.METHOD],**opts)
        methods[p.METHOD]["instructions"]=original

        # Fixture only: observe the attempted exact Unpause entry, and do not
        # simulate its effects. Production compilation above still rejects it.
        lower_original=aot.lower_method
        def observe(t,row,get_sig,*args,**kwargs):
            if t==pause.UNPAUSE:
                return ("extern void test_observe_unpause(void); "+
                        aot.declaration(t,get_sig(t))+" { test_observe_unpause(); }"),set()
            return lower_original(t,row,get_sig,*args,**kwargs)
        with patch.object(aot,"lower_method",observe):
            code=aot.emit_c(methods,[p.METHOD],**opts)
        self.assertIn("cup_u_read_transform_world_position(",code)
        self.assertNotIn("cup_u_set_gameobject_active_scoped(",code)
        self.assertEqual(code.count("=cup_player_revive_delegate_new(self,"),2)
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                obj,elf,ld=(root/n for n in ("plane.o","plane.elf","entry.ld"))
                cc=shlex.split(os.environ["ARM11_CC"])
                aot.compile_object(code,obj,cc)
                ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
                native=Path(__file__).with_name("native")
                units=("cuphead_plane_player_death_test","cuphead_player_revive_delegate","cuphead_delegate",
                       "cuphead_unity_objects","cuphead_managed_string","cuphead_pause_state","cuphead_object_arena")
                subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                    "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                    *[str(native/(u+".c")) for u in units],str(obj),"-o",str(elf)],check=True)
                arm.FixedTimeTests.run_elf(self,elf,instruction_budget=200000)

    @skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and shared.audit(),"requires linked original images")
    def test_linked_original_plane_death_method_and_pause_edge(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            out=p.prove_plane_player_death(md,aot.read_methods(shared.audit(),p.GAME))
        finally:
            md.close()
        self.assertEqual(out["factory_flags"],(1,1))
        self.assertEqual(out["unpause_site"],0x233a7e)
