"""Verify the original pause state backing and absence of assumed defaults."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
from unittest import TestCase, skipUnless
from types import SimpleNamespace as S

try:
    from . import cuphead_arm11_aot as aot, cuphead_pause_state_proof as p
    from . import test_cuphead_fixed_time as arm, test_cuphead_plane_player_startdead as shared
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_pause_state_proof as p
    import test_cuphead_fixed_time as arm
    import test_cuphead_plane_player_startdead as shared
    from cuphead_collision_layout import Metadata


class PauseStateTests(TestCase):
    @skipUnless(shared.audit(),"requires authorized original audit")
    def test_original_reset_reads_only_initialized_storage_and_original_writers(self):
        game=aot.read_methods(shared.audit(),p.GAME)
        sites=p.audit_uses(game)
        p.verify_uses(sites,sites)
        source={}
        kinds={"Field":4,"MethodDef":6,"MemberRef":10,"TypeSpec":27}
        for caller in (*p.WRITES,0x06003d64,0x06004105):
            subset=[]
            for row in game[caller]["instructions"]:
                op=row.get("operand")
                operand=(S(value=kinds[op["table"]]<<24|op["rid"])
                         if isinstance(op,dict) and op.get("table") in kinds else op)
                subset.append(S(offset=row["offset"],opcode=S(name=row["opcode"]),operand=operand))
            source[caller]=subset
        p.verify_consumers(source)
        wrong=next(i for i in source[0x06003d64] if i.offset==0x21d162)
        wrong.operand=S(value=p.PAUSE)
        with self.assertRaisesRegex(ValueError,"death_consumer_changed"):
            p.verify_consumers(source)
        bad={**sites,p.CCTOR:((0x210c01,"stsfld"),)}
        with self.assertRaises(ValueError):
            p.verify_uses(bad,bad)
        # The exact Unpause MethodDef may never become a no-op. The EH-bearing
        # body intentionally still fails until native audio/clock/list support.
        methods={tok:dict(game[tok]) for tok in (p.RESET,p.UNPAUSE)}
        methods[0x060012c4]={}
        find=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1)
        def compile(root):
            return aot.emit_c(methods,[root],player_find_proof=find,unity_registry=True,
                enum32={"0x020009cb":"08"},ref_types={"0x020009d2":"AbstractPlayerController"})
        with self.assertRaisesRegex(aot.Unsupported,"IL_21098c stsfld"):
            compile(p.RESET)
        find["pause_state"]=dict(field=p.FIELD,owner=p.OWNER,enum=p.ENUM,values=(0,1),cctor=p.CCTOR,
            reads=p.READS,writes=p.WRITES,requires_real_cctor=True,covers_cross_assembly_writes=False,
            covers_unpause_execution=False)
        source=compile(p.RESET)
        self.assertIn("cup_u_pause_state_write(0x21098cu",source)
        with self.assertRaisesRegex(aot.Unsupported,"exception handlers"):
            compile(p.UNPAUSE)
        bad={**p.WRITES,p.RESET:(0x21098c,1)}
        find["pause_state"]["writes"]=bad
        with self.assertRaisesRegex(aot.Unsupported,"invalid original PauseManager.state"):
            compile(p.RESET)
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                obj,elf,ld=(root/x for x in ("pause.o","pause.elf","entry.ld"))
                cc=shlex.split(os.environ["ARM11_CC"])
                aot.compile_object(source,obj,cc)
                ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
                native=Path(__file__).with_name("native")
                subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                    "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                    *[str(native/name) for name in ("cuphead_pause_state_test.c","cuphead_pause_state.c",
                                                   "cuphead_object_arena.c")],str(obj),"-o",str(elf)],check=True)
                arm.FixedTimeTests.run_elf(self,elf,instruction_budget=100000)

    @skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and shared.audit(),"requires original images")
    def test_exact_raw_state_enum_literals_cctor_and_complete_same_image_direct_writers(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            out=p.prove_pause_state(md,aot.read_methods(shared.audit(),p.GAME),aot.read_methods(shared.audit(),p.CLR))
        finally:
            md.close()
        self.assertEqual(out["values"],(0,1))
        self.assertEqual(out["writes"],p.WRITES)
        self.assertFalse(out["covers_unpause_execution"])
