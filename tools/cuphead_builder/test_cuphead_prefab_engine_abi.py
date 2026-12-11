"""Run real built-in native services as a host and ARM11 wrapper witness."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_prefab_engine_abi as abi
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import cuphead_prefab_engine_abi as abi
    import test_cuphead_fixed_time as arm


SIZES = {"GameObject":4,"Transform":4,"RectTransform":4,"BoxCollider2D":28,"Rigidbody2D":20,"SpriteRenderer":28,"Animator":12,"AudioListener":4,"Camera":28,"AudioSource":36,"GUILayer":4,"FlareLayer":4,"CanvasRenderer":4,"CanvasGroup":8,"Canvas":56}


class PrefabEngineAbiTests(unittest.TestCase):
    def test_host_compiles_executes_and_measures_actual_service_objects(self):
        cc = shutil.which("cc")
        if not cc or os.name=="nt":
            self.skipTest("requires a Unix native C compiler")
        self.assertEqual(abi.probe_native_prefab_engine_sizes(cc),SIZES)

    def test_report_refuses_unknown_missing_and_forged_rows(self):
        valid = "\n".join(f"{k} {abi.ENGINE_TAGS[k]:08x} {v}" for k,v in SIZES.items())
        self.assertEqual(abi.parse_probe_report(valid),SIZES)
        for bad in (valid.replace("Canvas 02ffffe9 56","Canvas 02fffff9 56"),valid.split("\n",1)[1],valid+"\nGameObject 02fffff9 4",
                    valid.replace("Transform 02fffffe 4","Transform 02fffff9 4"),
                    valid.replace("RectTransform 02fffffe 4","RectTransform 02fffffe 8")):
            with self.subTest(bad=bad), self.assertRaises(abi.PrefabBindingError):
                abi.parse_probe_report(bad)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_arm11_native_service_sizes_match_host_abi(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            ld, elf = path/"entry.ld", path/"check.elf"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm","-mfloat-abi=hard",
                            "-mfpu=vfp","-ffreestanding","-nostdlib","-O2",f"-Wl,-e,main,-T,{ld}",
                            *abi.SOURCES,"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=200000)
