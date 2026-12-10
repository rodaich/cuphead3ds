"""Native Instantiate boundary fixture, not an original game or lifecycle test."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as arm, cuphead_arm11_aot as aot
    from .test_cuphead_player_factory_cast import fixture, FACTORY, CURRENT, CONTROLLER
    from .cuphead_player_instantiate_proof import site_matches
except ImportError:
    import test_cuphead_fixed_time as arm
    import cuphead_arm11_aot as aot
    from test_cuphead_player_factory_cast import fixture, FACTORY, CURRENT, CONTROLLER
    from cuphead_player_instantiate_proof import site_matches

NATIVE=Path(__file__).with_name("native")
SOURCES=[str(NATIVE/name) for name in ("cuphead_player_instantiate_test.c","cuphead_player_instantiate.c",
                                      "cuphead_object_arena.c","cuphead_unity_objects.c")]


class PlayerInstantiateBoundaryTests(unittest.TestCase):
    def test_factory_emits_typed_clone_and_rejects_wrong_instantiation(self):
        data, options, proof=fixture()
        options["ref_types"].update({"0x02000a1d":"LevelPlayerController",
            "0x02000a99":"PlanePlayerController","0x020009dd":"ArcadePlayerController"})
        options["base_prefixes"].update({t:CONTROLLER for t in ("0x02000a1d","0x02000a99","0x020009dd")})
        del proof["factory_retro_cast"]
        target=dict(kind="metadata_token",table="MethodSpec",rid=0x282,declaring_symbol="UnityEngine.Object::Instantiate",
            scope_assembly="UnityEngine.CoreModule",scope_public_key_token="",signature_hex="1001011e001e00",
            instantiation_hex="0a0112a874")
        self.assertTrue(site_matches(target,0x282,"12a874"))
        lookup=dict(kind="metadata_token",table="MethodDef",rid=CURRENT&0xffffff,symbol="Test::prototype")
        data[CURRENT]["signature_hex"]="000012a874"
        data[FACTORY]["instructions"]=[dict(offset=0x211c95,opcode="call",operand=lookup),
            dict(offset=0x211c9a,opcode="call",operand=target),dict(offset=0x211c9f,opcode="ret",operand=None)]
        proof["factory_instantiate"]={0x211c9a:(0x282,0x02000a1d),0x211cb4:(0x283,0x02000a99),
                                      0x211cce:(0x284,0x020009dd)}
        source=aot.emit_c(data,[FACTORY],player_find_proof=proof,**options)
        self.assertIn("0x02000a1du, &instance",source)
        self.assertIn("cup_u_instantiate_player(p_0,",source)
        target["instantiation_hex"]="0a0112aa64"
        self.assertFalse(site_matches(target,0x282,"12a874"))
        with self.assertRaisesRegex(aot.Unsupported,"lacks typed prototype"):
            aot.emit_c(data,[FACTORY],player_find_proof=proof,**options)

    def test_host_prototype_identity_and_callback_scope(self):
        cc=shutil.which("gcc") or shutil.which("clang")
        if not cc or os.name=="nt":
            self.skipTest("requires a Unix native C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"instantiate"
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-O2","-fsanitize=undefined",
                            f"-I{NATIVE}",*SOURCES,"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_arm11_prototype_identity_and_callback_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp); ld=path/"entry.ld"; elf=path/"check.elf"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm","-mfloat-abi=hard",
                            "-mfpu=vfp","-ffreestanding","-nostdlib","-O2",f"-I{NATIVE}",
                            f"-Wl,-e,main,-T,{ld}",*SOURCES,"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
