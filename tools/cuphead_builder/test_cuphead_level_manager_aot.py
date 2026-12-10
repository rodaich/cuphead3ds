"""Private original constructor evidence and native manager lowering smoke tests."""
from copy import deepcopy
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_level_manager_aot as m
    from . import cuphead_arm11_aot as aot
    from . import test_cuphead_fixed_time as arm
    from .cuphead_collision_layout import Metadata
    from .cuphead_level_progress_managers import pack
    from .cuphead_level_progress_payload import pack as pack_leaf
except ImportError:
    import cuphead_level_manager_aot as m
    import cuphead_arm11_aot as aot
    import test_cuphead_fixed_time as arm
    from cuphead_collision_layout import Metadata
    from cuphead_level_progress_managers import pack
    from cuphead_level_progress_payload import pack as pack_leaf


def archive_inputs(directory):
    folder=Path(directory)
    game=aot.read_methods(folder/"methods.jsonl","Assembly-CSharp.dll")
    # Archive mode cannot authenticate signed assembly linkage. This only
    # exercises the same lowering using isolated, locally supplied metadata.
    classes={x["metadata_token"]:x for x in json.loads((folder/"types.json").read_text())["classes"]
             if x["assembly"]=="Assembly-CSharp.dll"}
    def rows(token):
        return [(int(f["metadata_token"],16)&0xffffff,f["name"],bytes.fromhex(f["signature_hex"]))
                for f in classes[token]["field_metadata"]]
    n,fields,slots=pack(0x418,rows(m.MANAGER),lambda *_:None,lambda:None)
    children,size=pack_leaf(0x419,rows(m.CHILD),lambda *_:None)
    proof={"level_constructor_requires_managed_enum_values":True,"proves_runtime_enumeration":False,
           "list_sites":{(m.CTOR,0x94edb):(0x0a000697,0x04001824),(m.CTOR,0x94f0b):(0x0a000698,0x04001824)},
           "layouts":{"object_sizes":{m.MANAGER:n},"fields":fields,"closed_list_slots":slots}}
    return game,proof,{"object_sizes":{m.CHILD:size},"fields":children}


class LevelManagerTests(unittest.TestCase):
    def execute(self, sources, compiler, native_source=None):
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            fixture=tmp/"levels.c"
            if native_source is None:
                fixture.write_text('#include "cuphead_levels_values.h"\n'
                    'const uint32_t cup_levels_verified_source[CUP_LEVELS_ARRAY_COUNT]={'
                    +",".join(str(i//2) if i<66 else "0xffffffffu" for i in range(70)) + '};\n')
                native_source=fixture
            manager=tmp/"manager.c"; leaf=tmp/"leaf.c"; ld=tmp/"entry.ld"; elf=tmp/"manager"
            manager.write_text(sources[0]); leaf.write_text(sources[1])
            inputs=[str(x) for x in (manager,leaf,native_source)]
            inputs.extend(str(native/name) for name in ("cuphead_level_manager_aot_test.c",
                "cuphead_levels_values.c","cuphead_progress_ref_list.c","cuphead_object_arena.c"))
            if compiler:
                ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
                cflags=["-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                        "-ffreestanding","-nostdlib",f"-Wl,-e,main,-T,{ld}"]
            else:
                cc=shutil.which("gcc") or shutil.which("clang")
                if not cc or os.name=="nt":
                    self.skipTest("requires a Unix host C compiler")
                compiler=[cc]
                cflags=["-no-pie","-fsanitize=undefined"]
            subprocess.run([*compiler,*cflags,"-O2",f"-I{native}",*inputs,"-o",str(elf)],check=True,
                           capture_output=native_source!=fixture)
            if cflags[0]=="-march=armv6k":
                arm.FixedTimeTests.run_elf(self,elf,instruction_budget=10000000)
            else:
                subprocess.run([str(elf)],check=True)

    def test_refuses_without_exact_startup_site_receipt(self):
        with self.assertRaisesRegex(ValueError,"translation_unverified"):
            m.translate({},{"level_constructor_requires_managed_enum_values":False},{})
        with self.assertRaisesRegex(ValueError,"translation_unverified"):
            m.translate({},{"level_constructor_requires_managed_enum_values":True,
                            "proves_runtime_enumeration":False,"list_sites":{}},{})

    @unittest.skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"needs local archive only")
    def test_archive_translation_runs_host_and_arm_with_synthetic_values(self):
        game,proof,children=archive_inputs(os.environ["CUPHEAD_LOCAL_ARCHIVE"])
        changed=deepcopy(proof)
        changed["layouts"]["fields"][m.LIST_FIELD]["offset"]=0
        with self.assertRaisesRegex(ValueError,"translation_unverified"):
            m.translate(game,changed,children)
        sources=m.translate(game,proof,children)
        self.execute(sources,None)
        if os.getenv("ARM11_CC"):
            self.execute(sources,shlex.split(os.environ["ARM11_CC"]))

    @unittest.skipUnless(all(os.getenv(k) for k in ("ARM11_CC","CUPHEAD_PRIVATE_AUDIT","CUPHEAD_ORIGINAL_GAME_ASSEMBLY")),
                         "needs original signed images and ARM11 compiler")
    def test_linked_original_manager_with_scoped_native_providers(self):
        audit=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=None
        try:
            md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
            source=os.getenv("CUPHEAD_LEVELS_NATIVE_SOURCE")
            self.execute(m.translate(*m.authenticate(md,audit)),shlex.split(os.environ["ARM11_CC"]),
                         Path(source) if source else None)
        except Exception:
            self.fail("original_linked_level_manager_constructor_unverified")
        finally:
            if md is not None:
                md.close()
