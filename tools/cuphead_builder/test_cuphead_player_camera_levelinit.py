"""Run original camera LevelInit with its original managed Transform cache."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
from unittest import TestCase,skipUnless

try:
    from . import cuphead_arm11_aot as aot, cuphead_player_camera_levelinit_proof as p
    from . import test_cuphead_fixed_time as arm, test_cuphead_plane_player_startdead as shared
    from .cuphead_collision_layout import Metadata
    from .cuphead_player_startup_probe import enroll_camera_layout
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_player_camera_levelinit_proof as p
    import test_cuphead_fixed_time as arm
    import test_cuphead_plane_player_startdead as shared
    from cuphead_collision_layout import Metadata
    from cuphead_player_startup_probe import enroll_camera_layout


def audit():
    path=shared.audit()
    if path is not None and not path.is_file():
        path=path.with_name("methods.jsonl")
    return path if path is not None and path.is_file() else None


class CameraLevelInitTests(TestCase):
    def test_camera_startup_enrolls_local_layout_without_enabling_opaque_engine_wrappers(self):
        camera="0x02000ac3"
        transform="0x01000003"
        fields,refs,sizes,prefixes={},{transform:"UnityEngine.Transform"},{},{}
        layout={"ref_types":{camera:"PlayerCameraController",transform:"UnityEngine.Transform",
                             "0x01001234":"UnityEngine.Animator","0x01001235":"UnityEngine.Rigidbody"},
                "fields":{p.RECT_FIELD:{"owner_token":camera}},"object_sizes":{camera:64},
                "inherited_prefixes":{camera:"0x020009d1"}}
        with self.assertRaisesRegex(aot.Unsupported,"unverified external reference type"):
            aot.emit_c({},[],ref_types=layout["ref_types"],external_types={transform:"UnityEngine.Transform"})
        enroll_camera_layout(layout,fields,refs,sizes,prefixes)
        self.assertEqual(refs,{transform:"UnityEngine.Transform",camera:"PlayerCameraController"})
        self.assertEqual(fields,layout["fields"])
        self.assertEqual(sizes,layout["object_sizes"])
        self.assertEqual(prefixes,layout["inherited_prefixes"])
        # The former early rejection is gone, without relaxing the emitter’s external allowlist.
        with self.assertRaisesRegex(aot.Unsupported,"select at least one root method"):
            aot.emit_c({},[],ref_types=refs,external_types={transform:"UnityEngine.Transform"})
        refs[camera]="Other"
        with self.assertRaisesRegex(aot.Unsupported,"conflicting local types"):
            enroll_camera_layout(layout,fields,refs,sizes,prefixes)

    @skipUnless(audit(),"requires authorized private original audit")
    def test_original_camera_rect_using_live_registered_transform(self):
        game=aot.read_methods(audit(),p.GAME)
        p.verify_record(game[p.ROOT])
        methods={t:game[t] for t in (p.ROOT,p.GETTER,0x06000955,0x060012c4)}
        stale=dict(game[p.ROOT],instructions=[dict(i) for i in game[p.ROOT]["instructions"]])
        stale["instructions"][13]["bytes"]="2200000000"
        with self.assertRaisesRegex(ValueError,"original_body"):
            p.verify_record(stale)
        a,b,t=p.CAMERA,"0x0200035c","0x01000003"
        c="0x020009d2"
        fields={
            p.RECT_FIELD:dict(owner_token=a,owner="PlayerCameraController",symbol="PlayerCameraController::rect",
                              offset=8,object_size=24,signature_hex="061180fd"),
            "0x04001429":dict(owner_token=b,owner="AbstractMonoBehaviour",symbol="AbstractMonoBehaviour::_transform",
                              offset=0,object_size=8,signature_hex="06120d"),
            "0x0400142a":dict(owner_token=b,owner="AbstractMonoBehaviour",symbol="AbstractMonoBehaviour::_transformCached",
                              offset=4,object_size=8,signature_hex="0602"),
        }
        proof=dict(original_find_player_controllers_verified=True,call_offset=1,controller_type=int(c,16),
                   camera_levelinit=dict(method=p.ROOT,managed_getter=p.GETTER,field=p.RECT_FIELD,
                                         position_reads=(0x239eeb,0x239f1f)))
        opts=dict(fields=fields,base_prefixes={a:b},unity_registry=True,arena_ref_writes=True,
                  ref_types={a:"PlayerCameraController",b:"AbstractMonoBehaviour",t:"UnityEngine.Transform",
                             c:"AbstractPlayerController"},
                  external_types={t:"UnityEngine.Transform"},object_sizes={a:24,b:8},player_find_proof=proof)
        code=aot.emit_c(methods,[p.ROOT],**opts)
        self.assertEqual(code.count("cup_u_read_transform_world_position(cup_aot_06000956(self)"),2)
        self.assertIn("cup_aot_06000955(",code)
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as d:
                work=Path(d); cc=shlex.split(os.environ["ARM11_CC"])
                obj,elf,ld,harness=(work/n for n in ("camera.o","camera.elf","entry.ld","check.c"))
                aot.compile_object(code,obj,cc)
                ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
                harness.write_text(r"""
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
extern void cup_aot_06004228(unsigned char *);
static _Alignas(8) unsigned char arena[256];
static uint32_t word(const unsigned char *p) {
    return p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *o=cup_rt_new(0x02fffff9u,4);
    unsigned char *t=cup_rt_new(0x02fffffeu,4);
    unsigned char *c=cup_rt_new(0x02000ac3u,24);
    if (!cup_u_register(o,o)||!cup_u_register(t,o)||!cup_u_register(c,o)) return 2;
    const uint32_t pos[3]={0x43618000u,0xc2200000u,0x3f800000u}; /* (225.5,-40,1) */
    if (!cup_u_publish_transform_world_position(t,0x02fffffeu,pos)) return 3;
    for (unsigned i=8;i<24;i++) c[i]=0xfa;
    cup_aot_06004228(c);
    if (c[4]!=1 || word(c)!=(uintptr_t)t) return 4;
    if (word(c+8)!=0x42fb0000u || word(c+12)!=0xc33e0000u
        || word(c+16)!=0x43480000u || word(c+20)!=0x43960000u) return 5;
    return 0;
}
""")
                native=Path(__file__).with_name("native")
                units=("cuphead_unity_objects","cuphead_managed_string","cuphead_object_arena")
                subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                    "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",f"-I{native}",
                    str(harness),*[str(native/(u+".c")) for u in units],str(obj),"-o",str(elf)],check=True)
                arm.FixedTimeTests.run_elf(self,elf,instruction_budget=200000)

    @skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and audit(),"requires linked original images")
    def test_linked_camera_levelinit_and_raw_rect_layout(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            receipt,layout=p.prove(md,aot.read_methods(audit(),p.GAME),aot.read_methods(audit(),p.CORE))
        finally:
            md.close()
        self.assertEqual(receipt["position_reads"],(0x239eeb,0x239f1f))
        self.assertEqual(layout["fields"][p.RECT_FIELD]["owner_token"],p.CAMERA)
