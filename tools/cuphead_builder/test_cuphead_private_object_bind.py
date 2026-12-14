"""ARM link contract tests using original test-authored scalar providers."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder import cuphead_private_object_bind as binder
from tools.cuphead_builder import cuphead_arm11_runtime_link as core


@unittest.skipUnless(shutil.which("arm-none-eabi-gcc") and shutil.which("arm-none-eabi-nm"),
                     "requires ARM GNU cross tools")
class PrivateBindingTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.cc=("arm-none-eabi-gcc",)
        self.nm=("arm-none-eabi-nm",)
        self.allowed={"input_a","input_b"}
        self.base=self.obj("base","extern int input_a,input_b; int entry(void){return input_a+input_b;}")
        self.a=self.obj("a","int input_a=7;")
        self.b=self.obj("b","int input_b=9;")

    def obj(self,name,source):
        c=self.root/(name+".c")
        o=self.root/(name+".o")
        c.write_text(source)
        subprocess.run([*self.cc,*core.FLAGS,"-ffreestanding","-c",str(c),"-o",str(o)],check=True)
        return o

    def bind(self,inputs,**kwargs):
        return binder.bind(self.cc,self.nm,self.base,inputs,allowed=self.allowed,**kwargs)

    def test_partial_and_complete_real_link(self):
        self.assertEqual(self.bind([self.a],required={"input_a"}),({"input_a"},{"input_b"},set()))
        output=self.root/"bound.o"
        self.assertEqual(self.bind([self.a,self.b],strict=True,output=output),
                         (self.allowed,set(),set()))
        self.assertEqual(core.undefined_symbols(self.nm,output),set())
        with self.assertRaises(FileExistsError):
            self.bind([self.a,self.b],output=output)

    def test_missing_and_duplicate_rejected(self):
        with self.assertRaisesRegex(ValueError,"private_required_imports_missing"):
            self.bind([self.a],strict=True)
        with self.assertRaisesRegex(ValueError,"private_duplicate_definition"):
            self.bind([self.a,self.a])
        with self.assertRaisesRegex(ValueError,"private_duplicate_definition"):
            self.bind([self.obj("duplicate","int input_a=1; int entry(void){return 0;}")])

    def test_reject_unknown_dependency_and_weak_provider(self):
        bad=self.obj("unknown","extern int unseen; int input_a=2; int other(void){return unseen;}")
        with self.assertRaisesRegex(ValueError,"private_link_unexpected_imports"):
            self.bind([bad])
        weak=self.obj("weak","__attribute__((weak)) int input_a=5;")
        with self.assertRaisesRegex(ValueError,"private_invalid_provider_definition"):
            self.bind([weak])

    def test_reject_non_elf(self):
        fake=self.root/"fake.o"
        fake.write_bytes(b"not an ELF")
        with self.assertRaisesRegex(ValueError,"private_input_not_arm_relocatable"):
            self.bind([fake])
