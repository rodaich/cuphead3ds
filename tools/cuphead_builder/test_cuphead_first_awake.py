import copy
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from tools.cuphead_builder import cuphead_arm11_aot as aot,cuphead_first_awake_proof as p
from tools.cuphead_builder import cuphead_first_start_proof as first_start
from tools.cuphead_builder import cuphead_first_start_arm as start_arm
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
        edge=methods[first_start.MOVE]["instructions"][21]["operand"]
        edge["rid"]=0x6059
        with self.assertRaisesRegex(ValueError,"first_start_original_edge_unverified"):
            first_start.verify_archive(methods)
        edge["rid"]=0x6058
        cmd=methods[p.START]["instructions"][3]["operand"]
        cmd["scope_assembly"]="Other"
        with self.assertRaisesRegex(ValueError,"first_start_original_call_unverified"):
            first_start.verify_archive(methods)

    @unittest.skipUnless(audit() and os.getenv("ARM11_CC"),"requires original CIL audit and ARM11 compiler")
    def test_original_first_start_factory_captures_receiver_on_arm11(self):
        import json
        source=audit()
        types_path=source.with_name("types.json")
        if not types_path.is_file():
            types_path=source.with_name("CUPHEAD-MANAGED-TYPE-INDEX.json")
        if not types_path.is_file():
            self.skipTest("matching original type index unavailable")
        methods=aot.read_methods(source,p.GAME)
        p0=first_start
        original,=(
            r for r in json.loads(types_path.read_text())["classes"]
            if r["assembly"]==p.GAME and r.get("metadata_token")==p0.ITERATOR_TAG)
        fields,sizes=p0.iterator_storage((f["metadata_token"],f["name"],bytes.fromhex(f["signature_hex"]))
                                         for f in original["field_metadata"] if not f["static"])
        move_layout,_=p0.iterator_storage((
                                 (f["metadata_token"],f["name"],bytes.fromhex(f["signature_hex"]))
                                 for f in original["field_metadata"] if not f["static"]),move_fields=True)
        move=start_arm.emit_move_entry(methods,move_layout,sizes)
        move_layout[start_arm.PC]["offset"]=84
        with self.assertRaisesRegex(ValueError,"first_start_bad_move_layout"):
            start_arm.emit_move_entry(methods,move_layout,sizes)
        refs={p0.ITERATOR_TAG:p0.ITERATOR_NAME,p0.ENUMERATOR_TAG:"System.Collections.IEnumerator",
              "0x020003ee":"CupheadStartScene","0x020009d2":"AbstractPlayerController"}
        proof=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1)
        def emit():
            return aot.emit_c(methods,[p0.FACTORY],ref_types=refs,fields=fields,object_sizes=sizes,
                              arena_ref_writes=True,unity_registry=True,player_find_proof=proof)
        with self.assertRaises(aot.Unsupported):
            emit()
        proof["first_start_factory"]=p0.factory_receipt()
        gen=emit()
        native=Path(__file__).with_name("native")
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            ld,elf,body,harness=(path/x for x in ("entry.ld","test.elf","original.c","main.c"))
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            body.write_text(gen)
            entry=path/"move.c"
            entry.write_text(move)
            harness.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_first_start.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
extern unsigned char *cup_aot_06000d9d(unsigned char *);
static _Alignas(8) unsigned char storage[512];
static CupFirstStart scheduler;
static unsigned calls;
static int unavailable(void *opaque,unsigned char *it,uint32_t *more,unsigned char **current) {
    if (opaque==&scheduler && it[88]==2u && it[89]==0u && it[90]==0u && it[91]==0u) calls++;
    (void)more;
    (void)current;
    return 0;
}
int main(void) {
    if (!cup_rt_bind_arena(storage,sizeof storage)) return 1;
    unsigned char *first=cup_rt_new(0x020003ee,4),*second=cup_rt_new(0x020003ee,4);
    if (!first || !second) return 2;
    unsigned char *a=cup_aot_06000d9d(first),*b=cup_aot_06000d9d(second);
    if (!a || !b || a==b || !cup_rt_matches_payload(a,0x02000e8e,92)
         || !cup_rt_matches_payload(b,0x02000e8e,92)) return 3;
    for (unsigned i=0;i<92;i++) {
        uint32_t x=i>=76 && i<80?(uint32_t)(uintptr_t)first>>(8*(i-76)):0;
        uint32_t y=i>=76 && i<80?(uint32_t)(uintptr_t)second>>(8*(i-76)):0;
        if (a[i]!=(unsigned char)x || b[i]!=(unsigned char)y) return 4;
    }
    if (cup_aot_06000d9c(&scheduler,4,first,0)!=CUP_FIRST_START_REJECT ||
        scheduler.iterator) return 10;
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    if (!owner || !cup_u_register(owner,owner) || !cup_u_register(first,owner)) return 5;
    CupFirstStartContinuation c={unavailable,&scheduler};
    if (cup_aot_06000d9c(&scheduler,4,first,&c)!=CUP_FIRST_START_WAIT) return 6;
    unsigned char *started=scheduler.iterator;
    if (!started || started==a || started==b || started[88]!=1u ||
        started[76]!=a[76] || started[77]!=a[77] || started[78]!=a[78] || started[79]!=a[79] ||
        cup_aot_06000d9c(&scheduler,4,first,&c)!=CUP_FIRST_START_REJECT ||
        scheduler.iterator!=started || cup_first_start_tick(&scheduler,4)!=CUP_FIRST_START_WAIT ||
        started[88]!=1u || cup_first_start_tick(&scheduler,5)!=CUP_FIRST_START_WAIT ||
        started[88]!=2u || calls) return 11;
    if (cup_first_start_tick(&scheduler,6)!=CUP_FIRST_START_FAIL || started[88]!=2u || calls!=1 ||
        cup_first_start_tick(&scheduler,7)!=CUP_FIRST_START_FAIL || calls!=1) return 7;
    uint32_t more=9;
    unsigned char *current=owner;
    b[80]=23u;
    b[84]=1u;
    if (cup_first_start_move_entry(0,b,&more,&current)!=1 || more!=1u || current ||
        b[80]!=0u || b[88]!=255u || b[91]!=255u) return 8;
    b[80]=42u;
    current=owner;
    if (cup_first_start_move_entry(0,b,&more,&current)!=1 || more!=0u || current!=owner ||
        b[80]!=42u || b[88]!=255u) return 9;
    return 0;
}
""")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                "-nostdlib","-std=c11","-O2",f"-Wl,-e,main,-T,{ld}","-I",str(native),
                str(body),str(entry),str(harness),
                *[str(native/f) for f in ("cuphead_first_start.c","cuphead_unity_objects.c","cuphead_object_arena.c")],
                "-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=250000)

    @unittest.skipUnless(audit() and os.getenv("ARM11_CC"),"requires original audit and ARM11 compiler")
    def test_original_screen_fx_resume_on_arm11(self):
        from tools.cuphead_builder.cuphead_first_start_fx_arm import emit
        from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
        methods=aot.read_methods(audit(),p.GAME)
        run_private_arm11(emit(methods)+r"""
static _Alignas(8) unsigned char arena[8192];
static unsigned char *saved_array,*wrong_array,*effect,*iterator;
static unsigned steps, mismatch;

static int load(void *ctx,const unsigned char *key,unsigned char **out)
{
    uint32_t size=0;
    uint16_t first=0;
    if (ctx!=&steps || steps++!=0u || fx_word(iterator+88u)!=UINT32_MAX ||
        !cup_rt_string_length(key,&size) || size!=9u || !cup_rt_string_char_at(key,0,&first) ||
        first!='s') return 0;
    *out=saved_array;
    return 1;
}
static int find(void *ctx,unsigned char **out)
{
    if (ctx!=&steps || steps++!=1u) return 0;
    *out=effect;
    return 1;
}
static int cache(void *ctx,const unsigned char *key,unsigned char **out)
{
    if (ctx!=&steps || steps++!=2u || !key) return 0;
    *out=mismatch ? wrong_array : saved_array;
    return 1;
}
static int initialize(void *ctx,unsigned char *target,unsigned char *list)
{
    return ctx==&steps && steps++==3u && target==effect && list==saved_array;
}
static int later(void *ctx,unsigned char *it,uint32_t *more,unsigned char **current)
{
    if (ctx!=&steps || it!=iterator || fx_word(it+88u)!=4u || steps++!=4u) return 0;
    *more=1;
    *current=0;
    return 1;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    uint32_t g=cup_rt_generation();
    static const uint16_t name_[]={'s'};
    unsigned char *name=cup_rt_intern_string(name_,1u);
    unsigned char *go=cup_u_create_named_gameobject(name);
    unsigned char *tr=cup_u_get_transform(go,CUP_NATIVE_TRANSFORM);
    unsigned char *receiver=cup_rt_new(CUP_FIRST_START_RECEIVER,4);
    effect=cup_rt_new(CUP_START_FX_COMPONENT,4);
    iterator=cup_rt_new(CUP_FIRST_START_ITERATOR,92);
    saved_array=cup_rt_new_mapped_array(CUP_START_FX_TEXTURES,1,4,0);
    wrong_array=cup_rt_new_mapped_array(CUP_START_FX_TEXTURES,1,4,0);
    if (!tr || !receiver || !effect || !iterator || !saved_array || !wrong_array ||
        !cup_u_register(receiver,go) || !cup_u_register(effect,go) ||
        !cup_rt_store_ref(iterator+76,receiver,CUP_FIRST_START_RECEIVER)) return 2;
    const CupSceneMembershipComponent rows[]={{tr,tr,0},{receiver,tr,0},{effect,tr,0}};
    if (!cup_u_scene_membership_open(g,0,0) || !cup_u_scene_membership_admit(g,tr,rows,3) ||
        !cup_u_scene_membership_set_complete(g,1)) return 3;
    CupFirstStartFx service={&steps,load,find,cache,initialize,{later,&steps}};
    uint32_t more=9;
    unsigned char *current=go;
    mismatch=1;
    fx_put(iterator+88,2u);
    if (cup_first_start_move_screen_fx(&service,iterator,&more,&current) || steps!=3u ||
        fx_word(iterator+88)!=UINT32_MAX || more!=9u || current!=go) return 4;
    steps=mismatch=0;
    fx_put(iterator+88,2u);
    if (!cup_first_start_move_screen_fx(&service,iterator,&more,&current) || steps!=5u ||
        fx_word(iterator+88)!=4u || more!=1u || current) return 5;
    steps=0;
    fx_put(iterator+88,3u);
    iterator[84]=1u;
    if (!cup_first_start_move_screen_fx(&service,iterator,&more,&current) || steps ||
        fx_word(iterator+88)!=UINT32_MAX || more!=1u || current) return 7;
    return 0;
}
""",os.environ["ARM11_CC"],extra_sources=("cuphead_unity_create.c","cuphead_managed_string.c",
                                               "cuphead_scene_membership.c","cuphead_scene_component_query.c"))

    @unittest.skipUnless(audit() and os.getenv("ARM11_CC"),"requires original audit and ARM11 compiler")
    def test_original_title_parent_waits_for_the_exact_child_arm11(self):
        from tools.cuphead_builder.cuphead_start_title_arm import emit,verify_arm11
        from tools.cuphead_builder.cuphead_boot_settings_source import layout
        source=audit()
        types_path=next((source.parent/n for n in ("CUPHEAD-MANAGED-TYPE-INDEX.json","types.json")
                         if (source.parent/n).is_file()),None)
        if types_path is None:
            self.skipTest("requires original typed field audit")
        cls,=(r for r in json.loads(types_path.read_text())["classes"]
              if r["assembly"]==p.GAME and r.get("metadata_token")=="0x0200041d")
        fields=((f["metadata_token"],f["name"],bytes.fromhex(f["signature_hex"]))
                for f in cls["field_metadata"] if not f["static"])
        offset,width=layout(fields)["forceOriginalTitleScreen"]
        self.assertEqual(width,1)
        methods=aot.read_methods(source,p.GAME)
        verify_arm11(emit(methods,offset),offset,os.environ["ARM11_CC"])


    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_boot_owner_name_updates_only_the_original_current_owner_on_arm11(self):
        native=Path(__file__).with_name("native")
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            ld,elf=(path/x for x in ("entry.ld","test.elf"))
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                *[str(native/f) for f in ("cuphead_boot_owner_name_test.c","cuphead_boot_owner_name.c",
                    "cuphead_boot_statics.c","cuphead_death_effect_name.c","cuphead_unity_create.c",
                    "cuphead_unity_objects.c","cuphead_managed_string.c","cuphead_object_arena.c")],
                "-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=250000)

    @unittest.skipUnless(audit() and os.getenv("ARM11_CC"),"requires original CIL audit and ARM11 compiler")
    def test_original_light_awake_runs_native_boot_resource_path(self):
        from tools.cuphead_builder.cuphead_first_awake_arm import emit_light_entry
        from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11

        methods=aot.read_methods(audit(),p.GAME)
        key=methods[p.INIT]["instructions"][4]["operand"]["value"]
        program=emit_light_entry(methods,key)
        with self.assertRaisesRegex(ValueError,"wrong_resource_key"):
            emit_light_entry(methods,key+"x")
        # Reuse the existing typed clone fixture, not a simulated game's
        # framebuffer or a claim that its real prefab Awake has executed.
        program+="""
#define main resource_fixture_main
#include "cuphead_boot_resource_test.c"
#undef main
int main(void) {
    static const uint16_t units[]={@key@};
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    generation=cup_rt_generation();
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *tr=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *first=cup_rt_new(0x020003eeu,4);
    unsigned char *prefab_owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    expected_asset=cup_rt_new(BOOT_TYPE,4);
    original_key=cup_rt_intern_string(units,@len@u);
    CHECK(go && tr && first && prefab_owner && expected_asset && original_key);
    CHECK(cup_u_register(go,go) && cup_u_register(tr,go) && cup_u_register(first,go) &&
          cup_u_register(prefab_owner,prefab_owner) && cup_u_register(expected_asset,prefab_owner) &&
          cup_u_publish_transform_parent(tr,0,CUP_NATIVE_TRANSFORM) &&
          cup_u_publish_gameobject_active_self(go,1) &&
          cup_u_scene_membership_open(generation,0,0));
    uint32_t rate=0,light=0,full=0;
    CHECK(!cup_aot_06000d9b(first) && !cup_u_first_awake_read_frame_rate(&rate));
    const CupSceneMembershipComponent scene[]={{tr,tr,0},{first,tr,0}};
    CHECK(cup_u_scene_membership_admit(generation,tr,scene,2) &&
          cup_u_scene_membership_set_complete(generation,1));
    CHECK(!cup_aot_06000d9b(first) && !calls &&
          cup_u_boot_read_flag(0x04001708u,&light) && !light);
    mode=1;
    CHECK(cup_u_bind_boot_resource(generation,original_key,expected_asset,clone,&calls) &&
          cup_aot_06000d9b(first) && calls==1 &&
          cup_u_first_awake_read_frame_rate(&rate) && rate==60 &&
          cup_u_boot_read_flag(0x04001708u,&light) && light==1 &&
          cup_u_boot_read_flag(0x04001709u,&full) && full==0);
    CHECK(cup_aot_06000d9b(first) && calls==1 &&
          cup_u_boot_read_flag(0x04001708u,&light) && light==1);
    CHECK(cup_u_boot_store_flag(0x8c898u,0u) && cup_u_boot_store_flag(0x8c91cu,1u) &&
          cup_aot_06000d9b(first) && calls==1 &&
          cup_u_boot_read_flag(0x04001708u,&light) && light==0 &&
          cup_u_boot_read_flag(0x04001709u,&full) && full==1);
    return 0;
}
""".replace("@key@",",".join(str(ord(c))+"u" for c in key)).replace("@len@",str(len(key)))
        run_private_arm11(program,os.environ["ARM11_CC"],extra_sources=(
            "cuphead_first_awake.c","cuphead_boot_resource.c","cuphead_boot_statics.c",
            "cuphead_scene_membership.c","cuphead_managed_string.c"))

    @unittest.skipUnless(audit() and os.getenv("ARM11_CC"),"requires original CIL audit and ARM11 compiler")
    def test_original_boot_prefab_awake_prefix_on_arm11(self):
        from tools.cuphead_builder.cuphead_boot_prefab_awake_arm import emit_prefix
        from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11

        methods=aot.read_methods(audit(),p.GAME)
        program=emit_prefix(methods)+r"""
static _Alignas(8) unsigned char arena[4096];
static CupDestroyQueue queue;
static unsigned scheduled, destroyed;

static int schedule(void *ctx,unsigned char *go,uint32_t generation) {
    if (ctx!=&queue || !go || generation!=cup_rt_generation()) return 0;
    ++scheduled;
    return 1;
}
static int destroy(void *ctx,unsigned char *go,uint32_t generation) {
    if (ctx!=&queue || !go || generation!=cup_rt_generation()) return 0;
    ++destroyed;
    return 1;
}

static unsigned char *clone_owner(unsigned char **go) {
    static const uint16_t named[]={'T','e','s','t','(','C','l','o','n','e',')'};
    unsigned char *name=cup_rt_intern_string(named,11);
    unsigned char *tr=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *actor=cup_rt_new(0x020003edu,4);
    *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    if (!tr || !actor || !*go || !name || !cup_u_register_named_gameobject(*go,tr,name) ||
        !cup_u_register(actor,*go) || !cup_u_publish_transform_parent(tr,0,CUP_NATIVE_TRANSFORM) ||
        !cup_u_publish_gameobject_active_self(*go,1u) ||
        !cup_u_publish_monobehaviour_provenance(actor)) return 0;
    const CupSceneMembershipComponent rows[]={{tr,tr,0},{actor,tr,0}};
    return cup_u_scene_membership_admit(cup_rt_generation(),tr,rows,2) ? actor : 0;
}

int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena) || cup_aot_boot_prefab_awake_prefix(0)!=CUP_PREFAB_AWAKE_FAULT)
        return 1;
    const uint32_t generation=cup_rt_generation();
    if (!cup_u_scene_membership_open(generation,0,0)) return 2;
    unsigned char *owner=0,*duplicate_owner=0,*current=0,*actor=clone_owner(&owner);
    unsigned char *duplicate=clone_owner(&duplicate_owner);
    if (!actor || !duplicate || !cup_u_scene_membership_set_complete(generation,1) ||
        !cup_u_destroy_queue_init(&queue,schedule,destroy,&queue) ||
        !cup_u_bind_active_destroy_queue(&queue) || !cup_u_destroy_begin_update(&queue)) return 3;
    const unsigned char *name=0;
    uint32_t units=0,layout=1;
    if (cup_aot_boot_prefab_awake_prefix(actor)!=CUP_PREFAB_AWAKE_CONTINUE ||
        !cup_u_boot_read_current(&current) || current!=actor ||
        !cup_u_scene_membership_is_persistent(generation,owner) ||
        !cup_u_read_monobehaviour_use_gui_layout(actor,&layout) || layout ||
        !cup_u_read_named_gameobject(owner,&name) || !cup_rt_string_length(name,&units) || units!=4u ||
        scheduled || destroyed) return 4;
    if (cup_aot_boot_prefab_awake_prefix(duplicate)!=CUP_PREFAB_AWAKE_DUPLICATE_RETURN ||
        !cup_u_boot_read_current(&current) || current!=actor || scheduled!=1u || destroyed ||
        queue.pending[0]!=duplicate_owner || !cup_u_is_registered_gameobject(duplicate_owner,CUP_NATIVE_GAMEOBJECT) ||
        cup_u_scene_membership_is_persistent(generation,duplicate_owner)) return 5;
    return 0;
}
"""
        run_private_arm11(program,os.environ["ARM11_CC"],extra_sources=(
            "cuphead_boot_owner_name.c","cuphead_boot_statics.c","cuphead_death_effect_name.c",
            "cuphead_managed_string.c","cuphead_scene_membership.c","cuphead_unity_destroy.c",
            "cuphead_unity_create.c"))

    @unittest.skipUnless(audit() and os.getenv("ARM11_CC"),"requires original audit and ARM11 compiler")
    def test_prefab_awake_dispatches_verified_stages_in_order(self):
        from tools.cuphead_builder.cuphead_boot_prefab_awake_arm import emit_complete
        from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
        methods=aot.read_methods(audit(),p.GAME)
        run_private_arm11(emit_complete(methods)+r"""
static _Alignas(8) unsigned char arena[256];
static unsigned char actor, prototype;
static unsigned char *current=&actor;
static unsigned calls, fail_stage;
static CupBootPrefabAwake prefix;
int cup_u_boot_read_current(unsigned char **out) { *out=current; return 1; }
CupBootPrefabAwake cup_aot_boot_prefab_awake_prefix(unsigned char *receiver)
{
    return receiver==&actor && calls++==0 ? prefix : CUP_PREFAB_AWAKE_FAULT;
}
int cup_aot_boot_noise_resume(unsigned char *receiver,unsigned char *source,
    CupBootNoiseInstantiate provider,void *context)
{
    return calls++==1 && receiver==&actor && source==&prototype &&
        !provider && context==&prototype && fail_stage!=1;
}
int cup_aot_boot_settings_resume(unsigned char *receiver,CupBootSettingsGetData provider,void *context)
{
    return calls++==2 && receiver==&actor && !provider && context==&actor && fail_stage!=2;
}
static CupBootPrefabAwake execute(void)
{
    calls=0;
    return cup_aot_boot_prefab_awake(&actor,&prototype,0,&prototype,0,&actor);
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 7;
    prefix=CUP_PREFAB_AWAKE_DUPLICATE_RETURN;
    if (execute()!=CUP_PREFAB_AWAKE_DUPLICATE_RETURN || calls!=1) return 1;
    prefix=CUP_PREFAB_AWAKE_FAULT;
    if (execute()!=CUP_PREFAB_AWAKE_FAULT || calls!=1) return 2;
    prefix=CUP_PREFAB_AWAKE_CONTINUE;
    fail_stage=1;
    if (execute()!=CUP_PREFAB_AWAKE_FAULT || calls!=2) return 3;
    fail_stage=2;
    if (execute()!=CUP_PREFAB_AWAKE_FAULT || calls!=3) return 4;
    fail_stage=0;
    if (execute()!=CUP_PREFAB_AWAKE_COMPLETE || calls!=3) return 5;
    current=0;
    if (execute()!=CUP_PREFAB_AWAKE_FAULT || calls!=3) return 6;
    return 0;
}
""",os.environ["ARM11_CC"])
