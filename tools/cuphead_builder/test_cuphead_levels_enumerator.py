"""Run the native Levels array cursor on ARM11 and UBSan host."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import test_cuphead_fixed_time as arm

NATIVE=Path(__file__).with_name("native")
SOURCES=[str(NATIVE/name) for name in ("cuphead_levels_enumerator_test.c","cuphead_levels_enumerator.c",
                                      "cuphead_object_arena.c")]


class LevelsEnumeratorTests(unittest.TestCase):
    def test_native_host_levels_cursor(self):
        cc=shutil.which("gcc") or shutil.which("clang")
        if not cc or os.name=="nt":
            self.skipTest("requires a Unix native C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"list"
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-O2","-no-pie","-fsanitize=undefined",
                            f"-I{NATIVE}",*SOURCES,"-o",str(exe)],check=True)
            self.assertEqual(subprocess.run([str(exe)],check=False).returncode,0)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_native_arm11_levels_cursor(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp); ld=path/"entry.ld"; elf=path/"check.elf"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm","-mfloat-abi=hard",
                            "-mfpu=vfp","-ffreestanding","-nostdlib","-O2",f"-I{NATIVE}",
                            f"-Wl,-e,main,-T,{ld}",*SOURCES,"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf, instruction_budget=5000000)


class LevelsEnumeratorProofTests(unittest.TestCase):
    def test_interface_tree_fails_closed_on_transitive_dispose_or_unscoped_type(self):
        from types import SimpleNamespace as NS
        try:
            from . import cuphead_levels_enumerator_proof as p
        except ImportError:
            import cuphead_levels_enumerator_proof as p
        def r(ns,name):
            return NS(TypeNamespace=ns,TypeName=name,Flags=NS(tdInterface=True))
        def edge(src,dst,table="TypeDef"):
            return NS(Class=NS(row=src),Interface=NS(table=NS(name=table),row=dst))
        cursor, iterator, clonable = object(),r("System.Collections","IEnumerator"),r("System","ICloneable")
        dispose=r("System","IDisposable")
        tables=NS(InterfaceImpl=NS(rows=[edge(cursor,iterator),edge(cursor,clonable)]))
        p.verify_interface_tree(tables,cursor)
        tables.InterfaceImpl.rows.append(edge(clonable,dispose))
        with self.assertRaisesRegex(p.LevelsEnumeratorProofError,"unexpected_interfaces"):
            p.verify_interface_tree(tables,cursor)
        tables.InterfaceImpl.rows[-1]=edge(clonable,dispose,"TypeRef")
        with self.assertRaisesRegex(p.LevelsEnumeratorProofError,"unknown_interface_scope"):
            p.verify_interface_tree(tables,cursor)
        tables.InterfaceImpl.rows[-1]=edge(clonable,iterator)
        tables.InterfaceImpl.rows.append(edge(iterator,clonable))
        with self.assertRaisesRegex(p.LevelsEnumeratorProofError,"interface_cycle"):
            p.verify_interface_tree(tables,cursor)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "requires original linked DLLs in private CI")
    def test_original_mono_cursor_and_no_dispose(self):
        try:
            from . import cuphead_levels_enumerator_proof as p
            from .cuphead_collision_layout import Metadata
            from .cuphead_arm11_aot import read_methods
        except ImportError:
            import cuphead_levels_enumerator_proof as p
            from cuphead_collision_layout import Metadata
            from cuphead_arm11_aot import read_methods
        md=None
        try:
            audit=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
            md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
            proof=p.prove_levels_enumerator(md,read_methods(audit,p.CLR))
        except p.LevelsEnumeratorProofError as error:
            self.fail(str(error))
        except Exception:
            self.fail("levels_cursor_linked_original_unavailable")
        finally:
            if md is not None:
                md.close()
        self.assertTrue(proof["levels_cursor_il_verified"])
        self.assertFalse(proof["implements_idisposable"])
        self.assertTrue(proof["value_impl_is_native"])
        self.assertFalse(proof["boxing_identity_verified"])
