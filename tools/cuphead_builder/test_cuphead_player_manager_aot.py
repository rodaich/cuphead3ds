"""Test linked control identity across the authored Awake/Set/Get/Clear slice."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from tools.cuphead_builder import cuphead_arm11_aot as aot
from tools.cuphead_builder import test_cuphead_fixed_time as arm


class PlayerManagerAotTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("ARM11_CC") and
        (os.getenv("CUPHEAD_LOCAL_ARCHIVE") or os.getenv("CUPHEAD_PRIVATE_AUDIT")),
        "requires the ARM11 toolchain and authorized original audit")
    def test_actual_authored_map_slice_retains_shared_control_identity(self):
        archive=os.getenv("CUPHEAD_LOCAL_ARCHIVE")
        log=(Path(archive)/"methods.jsonl" if archive else
             Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl")
        original=aot.read_methods(log,"Assembly-CSharp.dll")
        root=0x06004255
        selected={k:dict(original[k]) for k in aot.PLAYER_MANAGER_DICT_READS}
        selected[0x060012c4]={}  # startup receipt anchor, not part of this test's closure.
        # Isolate only original player-controller dictionary setup. Rewired and
        # Multiplayer are deliberately not executed by this method fixture.
        selected[root]["instructions"]=[v for v in selected[root]["instructions"]
            if 0x23aac6<=v["offset"]<0x23aae8]+[dict(offset=0x23aae8,opcode="ret",bytes="2a")]
        receipt=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
            player_manager_store={"field":0x040048cd,"closed_spec":"151225020812a748","key_type":"signed_int32",
                "value_type":0x020009d2,"awake_method":root,"construct_site":0x23aac6,"publish_site":0x23aacb,
                "seed_add_sites":(0x23aad7,0x23aae3),"seed_keys":(0,1),
                "set_sites":{0x06004270:(0x23bd52,),0x06004271:(0x23bd60,),0x06004272:(0x23bd74,0x23bd80)},
                "get_sites":{0x06004273:(0x23bd8d,)},"live_value_view_site":(0x0600427a,0x23bec0),
                "signed_key_equality":"exact_bits","signed_key_hash":"original_int32_word",
                "direct_field_uses":{k:tuple((s,"ldsfld") for s in sites)+(((0x23aacb,"stsfld"),) if k==root else ())
                                     for k,sites in aot.PLAYER_MANAGER_DICT_READS.items()},
                "covers_rewired":False,"covers_runtime_dictionary":False})
        roots=[root,0x06004270,0x06004271,0x06004273]
        options=dict(enum32={"0x02000ac8":"08"},ref_types={"0x020009d2":"AbstractPlayerController"},
                     player_find_proof=receipt,unity_registry=True,arena_ref_writes=True)
        source=aot.emit_c(selected,roots,**options)
        self.assertIn("cup_u_publish_player_manager_players",source)
        self.assertIn("cup_u_player_manager_players_set",source)
        actor_set=selected[0x06004270]["instructions"][3]
        prior=actor_set["operand"]
        actor_set["operand"]={**prior,"owner_type_spec_hex":"151225020812a749"}
        with self.assertRaisesRegex(aot.Unsupported,"dictionary scope changed"):
            aot.emit_c(selected,roots,**options)
        actor_set["operand"]=prior
        cc=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); obj=p/"manager.o"; ld=p/"entry.ld"; elf=p/"check.elf"; main=p/"main.c"
            aot.compile_object(source,obj,cc)
            main.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char arena[512];
extern void cup_aot_06004255(void);
extern void cup_aot_06004270(uint32_t,unsigned char *);
extern void cup_aot_06004271(uint32_t);
extern unsigned char *cup_aot_06004273(uint32_t);
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4), *actor=cup_rt_new(0x02000a1d,4);
    if (!owner || !actor || !cup_u_register(owner,owner) || !cup_u_register(actor,owner)) return 2;
    cup_aot_06004255();
    if (cup_aot_06004273(0) || cup_aot_06004273(1)) return 3;
    cup_aot_06004270(1,actor);
    if (cup_aot_06004273(0) || cup_aot_06004273(1)!=actor) return 4;
    cup_aot_06004271(1);
    return cup_aot_06004273(1)!=0;
}
""",encoding="ascii")
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",str(main),str(obj),
                            *[str(native/name) for name in ("cuphead_player_manager_players.c",
                                                           "cuphead_object_arena.c","cuphead_unity_objects.c")],
                            "-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
