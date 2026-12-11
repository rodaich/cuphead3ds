import copy
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from tools.cuphead_builder import cuphead_arm11_aot as aot,cuphead_first_awake_proof as p
from tools.cuphead_builder import cuphead_first_start_proof as first_start
from tools.cuphead_builder import cuphead_boot_statics_proof as boot_statics
from tools.cuphead_builder import cuphead_startup_prefab_source as prefab
from tools.cuphead_builder import cuphead_persistent_awake_proof as persistence
from tools.cuphead_builder import test_cuphead_fixed_time as arm
from tools.cuphead_builder.test_cuphead_player_camera_levelinit import audit


class FirstAwakeTests(unittest.TestCase):
    def test_requires_actual_first_scene_component_not_generic_lifecycle(self):
        digest="d"*64
        script={"script":[p.GAME,"","CupheadStartScene"],"lookup":"game_type_found","component_path_id":7,
                "candidate_methods":[dict(method=m,message=n,declaring_type=p.OWNER,plain_instance_void=True)
                                     for m,n in ((p.AWAKE,"Awake"),(p.START,"Start"))]}
        plan={"schema":"cuphead-original-boot-scene-v1","original_assembly_sha256":digest,
              "scene":{"build_index":0,"serialized_level":"level0"},"runtime_init_candidates":[],"scripts":[script]}
        self.assertEqual(p.source_receiver(plan,digest),7)
        script["candidate_methods"][0]["declaring_type"]=p.OWNER+1
        with self.assertRaisesRegex(ValueError,"first_awake_scene_messages_unverified"):
            p.source_receiver(plan,digest)

    @unittest.skipUnless(audit(),"requires original CIL audit")
    def test_first_original_awake_reaches_actual_init_without_stubbed_resource(self):
        methods=aot.read_methods(audit(),p.GAME)
        refs={"0x020003ee":"CupheadStartScene","0x020003ed":"Cuphead","0x020009d2":"AbstractPlayerController",
              "0x01000012":"UnityEngine.GameObject"}
        b=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
               boot_statics=boot_statics.receipt())
        def emit():
            return aot.emit_c(methods,[p.AWAKE],ref_types=refs,external_types={"0x01000012":"UnityEngine.GameObject"},
                              unity_registry=True,managed_strings=True,player_find_proof=b)
        with self.assertRaisesRegex(aot.Unsupported,"IL_8ca4c call"):
            emit()
        b["first_awake"]=p.receipt()
        with self.assertRaisesRegex(aot.Unsupported,"IL_8c87d call"):
            emit()
        b["boot_resource"]=prefab.resource_receipt()
        for token in persistence.SITES:
            self.assertTrue(persistence.verify_caller(token,methods[token]))
        altered=copy.deepcopy(methods[0x0600443c])
        next(i for i in altered["instructions"] if i["offset"]==0x23f97e)["operand"]["scope_assembly"]="Other"
        with self.assertRaisesRegex(ValueError,"unverified_persistent_awake_engine_call"):
            persistence.verify_caller(0x0600443c,altered)
        with self.assertRaises(aot.Unsupported) as error:
            emit()
        self.assertNotRegex(str(error.exception),r"IL_8c87d call|IL_8c882 call|invalid original Cuphead.Init resource proof")

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_original_frame_rate_request_is_generation_scoped(self):
        native=Path(__file__).with_name("native")
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            ld,elf=(path/x for x in ("entry.ld","test.elf"))
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                *[str(native/x) for x in ("cuphead_first_awake_test.c","cuphead_first_awake.c",
                                        "cuphead_object_arena.c")],"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=100000)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_original_boot_resource_bridge_rejects_incomplete_clone_on_arm11(self):
        native=Path(__file__).with_name("native")
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            ld,elf=(path/x for x in ("entry.ld","test.elf"))
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                *[str(native/x) for x in ("cuphead_boot_resource_test.c","cuphead_boot_resource.c",
                  "cuphead_boot_statics.c","cuphead_scene_membership.c","cuphead_unity_objects.c",
                  "cuphead_managed_string.c","cuphead_object_arena.c")],"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=250000)


    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_original_first_start_null_yield_scheduler_on_arm11(self):
        native=Path(__file__).with_name("native")
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            ld,elf=(path/x for x in ("entry.ld","test.elf"))
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                *[str(native/x) for x in ("cuphead_first_start_test.c","cuphead_first_start.c",
                    "cuphead_unity_objects.c","cuphead_object_arena.c")],"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=250000)


    @unittest.skipUnless(audit(),"requires original CIL audit")
    def test_original_start_and_iterator_body_match(self):
        methods=aot.read_methods(audit(),p.GAME)
        self.assertEqual(first_start.verify_archive(methods),first_start.MOVE)
        cmd=methods[p.START]["instructions"][3]["operand"]
        cmd["scope_assembly"]="Other"
        with self.assertRaisesRegex(ValueError,"first_start_original_call_unverified"):
            first_start.verify_archive(methods)
