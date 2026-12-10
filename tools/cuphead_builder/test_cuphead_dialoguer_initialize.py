"""Bounded original event initialization ordering, not dialogue playback."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder import cuphead_arm11_aot as aot
from tools.cuphead_builder import cuphead_dialoguer_initialize_proof as proof
from tools.cuphead_builder import test_cuphead_fixed_time as arm
from tools.cuphead_builder.cuphead_collision_layout import Metadata

NATIVE=Path(__file__).with_name("native")
SOURCES=[str(NATIVE/name) for name in ("cuphead_dialoguer_initialize_test.c","cuphead_dialoguer_initialize.c",
                                      "cuphead_object_arena.c")]


class DialoguerInitializeTests(unittest.TestCase):
    def test_native_host_original_order_and_failure(self):
        cc=shutil.which("gcc") or shutil.which("clang")
        if not cc or os.name=="nt":
            self.skipTest("requires a Unix native C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"dialoguer"
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-O2","-no-pie","-fsanitize=undefined",
                            f"-I{NATIVE}",*SOURCES,"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_native_arm11_original_order_and_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp); ld=path/"entry.ld"; elf=path/"dialoguer.elf"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm","-mfloat-abi=hard",
                            "-mfpu=vfp","-ffreestanding","-nostdlib","-O2",f"-I{NATIVE}",
                            f"-Wl,-e,main,-T,{ld}",*SOURCES,"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=1000000)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "requires original linked DLLs in private CI")
    def test_original_dialoguer_init_and_all_event_accessors(self):
        md=None
        try:
            audit=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
            md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
            verified=proof.prove_dialoguer_initialize(md,aot.read_methods(audit,"Assembly-CSharp.dll"),
                                                       aot.read_methods(audit,proof.CLR))
        except proof.DialoguerInitializeProofError as error:
            self.fail(str(error))
        except Exception:
            self.fail("dialoguer_native_linked_original_unavailable")
        finally:
            if md is not None:
                md.close()
        self.assertTrue(verified["verified_native_initialize_shape"])
        self.assertEqual((verified["event_instance_bytes"],verified["data_instance_bytes"]),(32,12))
        self.assertEqual(len(verified["subscriptions"]),8)
        self.assertFalse(verified["runs_handler_bodies"])
