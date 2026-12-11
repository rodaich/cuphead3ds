import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

from tools.cuphead_builder import cuphead_arm11_aot as aot, cuphead_dlc_statics_proof as p
from tools.cuphead_builder import test_cuphead_fixed_time as arm
from tools.cuphead_builder.cuphead_collision_layout import Metadata
from tools.cuphead_builder.test_cuphead_player_camera_levelinit import audit


class DLCStaticsTests(unittest.TestCase):
    @unittest.skipUnless(audit() and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),"requires authorized original DLL")
    def test_linked_original_dlc_initializer_and_readonly_fields(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            bound=p.prove_dlc_statics(md,aot.read_methods(audit(),p.GAME))
        finally:
            md.close()
        self.assertEqual(bound,p.receipt(bound["before_field_init"]))

    @unittest.skipUnless(audit() and os.getenv("ARM11_CC"),"requires authorized audit and ARM11 compiler")
    def test_original_private_dlc_cctor_interns_and_publishes_all_fields_on_arm11(self):
        game=aot.read_methods(audit(),p.GAME)
        methods={t:game[t] for t in (p.CCTOR,*p.READERS)}
        methods[0x060012c4]={}
        refs={"0x020009ba":"DLC","0x020009d2":"AbstractPlayerController"}
        options=dict(ref_types=refs,unity_registry=True,managed_strings=True,
                     player_find_proof=dict(original_find_player_controllers_verified=True,
                         controller_type=0x020009d2,call_offset=1,dlc_statics=p.receipt(False)))
        for token in p.READERS:
            self.assertTrue(p.verify_read(token,methods[token]))
        code=aot.emit_c(methods,[p.CCTOR],**options)
        native=Path(__file__).with_name("native")
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            unit,ld,elf,expected=(folder/x for x in ("cctor.o","entry.ld","test.elf","expected.c"))
            subprocess.run([sys.executable,"-c",
                "import sys; from tools.cuphead_builder.cuphead_arm11_aot import compile_object; "
                "compile_object(sys.stdin.read(),sys.argv[1],sys.argv[2:])",str(unit),*cc],
                input=code,text=True,capture_output=True,check=True)
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            # Private reference words captured from this same audited original.
            # Never report incorrect/actual values or persist generated fixtures.
            comparisons=[]
            for index,row in enumerate(methods[p.CCTOR]["instructions"][0:-1:2]):
                raw=row["operand"]["value"].encode("utf-16-le","surrogatepass")
                units=[int.from_bytes(raw[k:k+2],"little") for k in range(0,len(raw),2)]
                values=",".join(str(x) for x in units) or "0"
                comparisons.append(
                    f"static const uint16_t words_{index}[]={{{values}}}; "
                    f"if (!same(0x{p.FIRST+index:08x}u,words_{index},{len(units)}u)) return 0;")
            expected.write_text(
                '#include "cuphead_dlc_statics.h"\n#include "cuphead_managed_string.h"\n'
                'static int same(uint32_t field,const uint16_t *words,uint32_t size) { '
                'unsigned char *stored=0; uint32_t length; '
                'if (!cup_u_dlc_read(field,&stored) || !cup_rt_string_length(stored,&length) || length!=size) return 0; '
                'return stored==cup_rt_intern_string(words,size); }\n'
                'int check_all_strings(void) { '+''.join(comparisons)+'return 1;}\n',encoding="ascii")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                "-I",str(native),*[str(native/name) for name in ("cuphead_dlc_statics_test.c","cuphead_dlc_statics.c",
                 "cuphead_object_arena.c","cuphead_managed_string.c")],str(expected),str(unit),"-o",str(elf)],capture_output=True,check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=250000)
