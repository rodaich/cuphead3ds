"""Exercise the canonical PlayerStatsManager delegate field in native and ARM11 fixtures."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as arm
    from . import cuphead_arm11_aot as aot
except ImportError:
    import test_cuphead_fixed_time as arm
    import cuphead_arm11_aot as aot

NATIVE = Path(__file__).with_name("native")
SOURCES = [str(NATIVE / (name + ".c")) for name in (
    "cuphead_player_death_field_test", "cuphead_player_death_field", "cuphead_player_death_delegate",
    "cuphead_unity_objects", "cuphead_object_arena", "cuphead_delegate",
    "cuphead_delegate_slot", "cuphead_damage_event",
)]


class PlayerDeathFieldTests(unittest.TestCase):
    def test_host_ubsan(self):
        cc = shutil.which("cc")
        if not cc or os.name == "nt":
            self.skipTest("requires a Unix C compiler with UBSan")
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "death"
            subprocess.run([cc,"-std=c11","-O2","-Wall","-Wextra","-Werror",
                            "-no-pie","-fsanitize=undefined","-fno-sanitize-recover=all",
                            *SOURCES,"-o",str(binary)],check=True)
            subprocess.run([str(binary)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11_CC")
    def test_arm11(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ld=root/"entry.ld"
            binary=root/"death.elf"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm",
                            "-mfloat-abi=hard","-mfpu=vfp","-ffreestanding","-nostdlib",
                            "-std=c11","-O2","-Wall","-Wextra","-Werror",
                            f"-Wl,-e,main,-T,{ld}",*SOURCES,"-o",str(binary)],check=True)
            # The exhaustion loop plus immutable delegate list validation
            # needs the same bounded budget as the linked accessor fixture.
            arm.FixedTimeTests.run_elf(self,binary,instruction_budget=300000)

    @unittest.skipUnless(os.getenv("ARM11_CC") and
        (os.getenv("CUPHEAD_LOCAL_ARCHIVE") or os.getenv("CUPHEAD_PRIVATE_AUDIT")),
        "requires ARM11_CC and authorized original audit")
    def test_original_accessors_call_canonical_native_event_field_in_arm11(self):
        local=os.getenv("CUPHEAD_LOCAL_ARCHIVE")
        log=Path(local)/"methods.jsonl" if local else Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        records=aot.read_methods(log,"Assembly-CSharp.dll")
        roots=list(aot.PLAYER_DEATH_ACCESSORS)
        methods={r:dict(records[r]) for r in roots}
        methods[0x060012c4]={}  # Receipt anchor, not a compiled factory.
        # The AOT body is original; offsets and typed callbacks here are
        # deliberate fixture inputs. Separate raw CI proves the actual ABI.
        proof=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
            player_death_field=dict(owner=0x02000ad3,field=0x04004919,delegate=0x02000ada,payload_bytes=40,
                                    offset=12,accesses=aot.PLAYER_DEATH_FIELD_ACCESSES))
        options=dict(player_find_proof=proof,unity_registry=True,enum32={"0x02000ac8":"08"},
            ref_types={"0x020009d2":"AbstractPlayerController","0x02000ad3":"PlayerStatsManager",
                       "0x02000ada":"OnPlayerDeathHandler"})
        source=aot.emit_c(methods,roots,**options)
        self.assertIn("cup_install_original_player_death_field",source)
        methods[roots[0]]["instructions"]=list(methods[roots[0]]["instructions"])
        methods[roots[0]]["instructions"][1]=dict(methods[roots[0]]["instructions"][1],bytes="7b18490004")
        with self.assertRaisesRegex(aot.Unsupported,"event accessor changed"):
            aot.emit_c(methods,roots,**options)
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            ld,obj,elf=(root/n for n in ("entry.ld","death.o","check.elf"))
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            aot.compile_object(source,obj,cc)
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror","-DCUP_TEST_LINK_AOT_DEATH",
                            f"-Wl,-e,main,-T,{ld}",*SOURCES,str(obj),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=300000)
