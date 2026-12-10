"""Check original signed Mono Enumerator's closed state and exact live ordering."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
from types import SimpleNamespace as S
from unittest import TestCase, skipUnless

try:
    from . import cuphead_arm11_aot as aot, cuphead_pause_enumerator_proof as p
    from . import test_cuphead_fixed_time as arm, test_cuphead_plane_player_startdead as shared
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_pause_enumerator_proof as p
    import test_cuphead_fixed_time as arm
    import test_cuphead_plane_player_startdead as shared
    from cuphead_collision_layout import Metadata

NATIVE=Path(__file__).with_name("native")
UNITS=("cuphead_pause_enumerator_test","cuphead_pause_enumerator","cuphead_pause_children","cuphead_pause_state",
       "cuphead_object_arena","cuphead_pause_unpause_region")
SOURCES=[str(NATIVE/(x+".c")) for x in UNITS]


class PauseEnumeratorTests(TestCase):
    def test_host_ubsan_exact_state_machine(self):
        cc=shutil.which("gcc") or shutil.which("clang")
        if not cc or os.name=="nt":
            self.skipTest("requires Unix native C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"pause-enumerator"
            subprocess.run([cc,"-std=c11","-O2","-Wall","-Wextra","-Werror","-no-pie","-fsanitize=undefined",
                *SOURCES,"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    @skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_arm11_exact_state_machine(self):
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            elf,ld=(Path(tmp)/n for n in ("pause.elf","entry.ld"))
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                *SOURCES,"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=150000)

    @skipUnless(shared.audit(),"requires authorized original audit")
    def test_original_mono_and_consumer_archived_shapes(self):
        path=shared.audit()
        mono=aot.read_methods(path,p.CLR)
        game=aot.read_methods(path,"Assembly-CSharp.dll")
        for _,rid,name,sig,_ in p.METHODS:
            record=mono[0x06000000|rid]
            self.assertEqual((record["name"],record["signature_hex"]),(name,sig))
            instructions=[S(get_bytes=lambda b=bytes.fromhex(i["bytes"]):b) for i in record["instructions"]]
            p.verify_mono_byte_shape(instructions,rid)
        tables={"MemberRef":10,"MethodDef":6,"TypeSpec":27,"Field":4}
        for caller in p.CALLERS:
            source=[]
            for i in game[caller]["instructions"]:
                op=i.get("operand")
                operand=S(value=tables[op["table"]]<<24|op["rid"]) if isinstance(op,dict) else op
                source.append(S(offset=i["offset"],operand=operand,opcode=S(name=i["opcode"]),
                                get_bytes=lambda b=bytes.fromhex(i["bytes"]):b))
            p.verify_caller_uses(source,caller)
            if caller==p.UNPAUSE:
                receipt=p.verify_unpause_region(game[caller],source)
                self.assertEqual(receipt["leave"],0x210aa6)
                with self.assertRaisesRegex(ValueError,"original_protected_region"):
                    p.verify_unpause_region(dict(game[caller],exception_handlers=[]),source)
            bad=next(x for x in source if x.offset==p.CALLERS[caller][-1])
            bad.operand=S(value=0x0a00016c)
            with self.assertRaisesRegex(ValueError,"exact_original_iteration_or_finally_site_unverified"):
                p.verify_caller_uses(source,caller)

    @skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and shared.audit(),"requires original linked DLLs")
    def test_exact_linked_clr_enumerator_and_constrained_dispose(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            receipt=p.prove_pause_child_enumerator(md,aot.read_methods(shared.audit(),"Assembly-CSharp.dll"),
                                                    aot.read_methods(shared.audit(),p.CLR))
        finally:
            md.close()
        self.assertEqual(receipt["offsets"],(0,4,8,12))
        self.assertEqual(receipt["eof_next"],0xffffffff)
        self.assertTrue(receipt["current_survives_eof_and_disposal"])
        self.assertFalse(receipt["covers_exception_dispatch"])
