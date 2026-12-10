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


def initial_audit():
    if os.getenv("CUPHEAD_PRIVATE_AUDIT"):
        return Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
    if os.getenv("CUPHEAD_LOCAL_ARCHIVE"):
        return Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
    return None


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

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_native_authored_service_binds_all_eight_exact_method_handles(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp); ld=path/"entry.ld"; elf=path/"linked.elf"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            sources=("cuphead_dialoguer_bindings_test.c","cuphead_dialoguer_bindings.c",
                     "cuphead_delegate.c","cuphead_dialoguer_initialize.c","cuphead_object_arena.c")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm","-mfloat-abi=hard",
                            "-mfpu=vfp","-ffreestanding","-nostdlib","-O2","-Wall","-Wextra","-Werror",
                            f"-I{NATIVE}",f"-Wl,-e,main,-T,{ld}",*(str(NATIVE/n) for n in sources),
                            "-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=1000000)

    @unittest.skipUnless(initial_audit(),"requires authorized original audit")
    def test_original_initialize_compiles_to_the_bound_runtime_service(self):
        token=0x060045f7
        methods=aot.read_methods(initial_audit(),"Assembly-CSharp.dll")
        row=methods[token]
        methods={token:row,0x060012c4:{}}
        receipt={"method":token,"body_sha256":"92fb0458eed103ec24f55a3880f5244b2dfbd1159fde2bbc63becc55a840506d",
                 "verified_native_initialize_shape":True,"event_instance_bytes":32,"data_instance_bytes":12,
                 "subscriptions":tuple((0x0600460d+3*i,0x06004665+4*i,0x0600464d+3*i,
                                        0x02000b63+i,0x04004c62+i) for i in range(8)),
                 "requires_original_resources":True,"requires_delegate_binding":True,"runs_handler_bodies":False}
        find=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1)
        def emit():
            return aot.emit_c(methods,[token],player_find_proof=find,arena_ref_writes=True,unity_registry=True,
                             ref_types={"0x020009d2":"AbstractPlayerController"})
        with self.assertRaisesRegex(aot.Unsupported,"IL_24bd50 call"):
            emit()
        find["dialoguer_initialize"]=receipt
        source=emit()
        self.assertIn("if (!cup_dialoguer_initialize_bound()) __builtin_trap();",source)
        receipt["subscriptions"]=tuple(reversed(receipt["subscriptions"]))
        with self.assertRaisesRegex(aot.Unsupported,"invalid original Dialoguer.Initialize"):
            emit()
        receipt["subscriptions"]=tuple(reversed(receipt["subscriptions"]))
        original=row["instructions"]
        row["instructions"]=[dict(i,bytes="16") if i["offset"]==0x24be12 else i for i in original]
        with self.assertRaisesRegex(aot.Unsupported,"Initialize body changed"):
            emit()
        row["instructions"]=original
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as tmp:
                cc=shlex.split(os.environ["ARM11_CC"])
                root=Path(tmp)
                obj,ld,elf=(root/n for n in ("init.o","entry.ld","dialoguer.elf"))
                aot.compile_object(source,obj,cc)
                ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
                subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                               "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-I{NATIVE}",
                               f"-Wl,-e,main,-T,{ld}",str(obj),str(NATIVE/"cuphead_dialoguer_initialize_aot_test.c"),
                               *SOURCES[1:],"-o",str(elf)],check=True)
                arm.FixedTimeTests.run_elf(self,elf,instruction_budget=150000)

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
