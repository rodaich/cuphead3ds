"""Run the untouched plane character selection against a controlled ARM11 world."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
from types import SimpleNamespace as NS
import unittest

try:
    from . import cuphead_arm11_aot as aot, cuphead_plane_player_activation_proof as p
    from . import test_cuphead_fixed_time as arm
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_plane_player_activation_proof as p
    import test_cuphead_fixed_time as arm
    from cuphead_collision_layout import Metadata


def audit():
    if os.getenv("CUPHEAD_PRIVATE_AUDIT"):
        return Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
    if os.getenv("CUPHEAD_LOCAL_ARCHIVE"):
        return Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
    return None


def fixture(game):
    current, setter=0x06001269,0x0600126a
    methods={k:dict(game[k]) for k in (p.METHOD,0x060040a4,0x06003b14,0x06003b11,current,setter,0x0600129b)}
    methods[0x060012c4]={}
    # Leave the actual cached-field read, but don't exercise the cold
    # GetComponent branch of get_stats: this is a fixture with preloaded stats.
    stats=methods[0x06003b11]["instructions"]
    methods[0x06003b11]["instructions"]=[*stats[:2],dict(stats[-1])]
    fields={}
    for tok,name,owner,sig,offset,size in (
        (0x475a,"<player>k__BackingField","AbstractPlanePlayerComponent","0612aa64",0,4),
        (0x42cb,"<id>k__BackingField","AbstractPlayerController","0611ab20",0,8),
        (0x42c8,"_stats","AbstractPlayerController","0612ab4c",4,8),
        (0x4903,"isChalice","PlayerStatsManager","0602",0,4),
        (0x1c10,"<Started>k__BackingField","Level","0602",0,4),
        *((t&0xffffff,n,"PlanePlayerAnimationController","06120d",4+4*i,20)
          for i,(_,_,t,_) in enumerate(p.SITES) for n in [("cuphead","mugman","chalice","playerSprite")[i]]),
    ):
        owners={"AbstractPlanePlayerComponent":"0x02000a90","AbstractPlayerController":"0x020009d2",
                "PlayerStatsManager":"0x02000ad3","Level":"0x02000491","PlanePlayerAnimationController":"0x02000a91"}
        fields[f"0x04{tok:06x}"]=dict(owner=owner,owner_token=owners[owner],symbol=f"{owner}::{name}",
                                     signature_hex=sig,offset=offset,object_size=size)
    receipt=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
        level_current=dict(getter=current,setter=setter,field=0x04001bda),
        player_mugman_flag=dict(field=0x040048ca,owner=0x02000acb,field_signature="0602",
            cctor=0x06004280,default_zero=True,levelinit_reads={0x06003d0a:(0x21b088,0x21b0a2),
            p.METHOD:(0x2313ff,0x231445)},sole_writer=(0x06003a10,0x20e6e1),
            writer_value_getter=0x06003a1a,writer_value_field=0x04004258,
            writer_read=(0x06003a10,0x20e6f1),covers_cross_assembly_writes=False),
        plane_player_activation=dict(caller=p.METHOD,owner=p.OWNER,sites=p.SITES,engine=(p.NATIVE_GET,p.NATIVE_SET)))
    external={"0x01000003":"UnityEngine.Transform","0x01000012":"UnityEngine.GameObject"}
    refs={**external,"0x02000a91":"PlanePlayerAnimationController","0x02000a90":"AbstractPlanePlayerComponent",
          "0x02000a99":"PlanePlayerController","0x020009d2":"AbstractPlayerController",
          "0x02000ad3":"PlayerStatsManager","0x02000491":"Level"}
    return methods,[p.METHOD,setter],dict(fields=fields,unity_registry=True,arena_ref_writes=True,
        enum32={"0x02000ac8":"08"},ref_types=refs,external_types=external,
        base_prefixes={"0x02000a91":"0x02000a90","0x02000a99":"0x020009d2"},player_find_proof=receipt)


class PlaneActivationTests(unittest.TestCase):
    @unittest.skipUnless(audit(),"requires authorized original audit")
    def test_original_plane_body_keeps_these_four_owner_reads_and_activation_calls(self):
        game=aot.read_methods(audit(),p.GAME)
        methods,roots,opts=fixture(game)
        original=methods[p.METHOD]["instructions"]
        source=aot.emit_c(methods,roots,**opts)
        self.assertEqual(source.count("|| cup_u_read_component_gameobject("),4)
        self.assertEqual(source.count("if (!cup_u_set_gameobject_active_scoped("),4)
        table={"Field":4,"MethodDef":6,"MemberRef":10}
        raw=[]
        for row in original:
            item=row.get("operand")
            if isinstance(item,dict):
                item=NS(value=table[item["table"]]<<24|item["rid"])
            raw.append(NS(offset=row["offset"],opcode=NS(name=row["opcode"]),operand=item,
                          get_bytes=lambda b=bytes.fromhex(row["bytes"]):b))
        p.check_activation_body(raw)
        for site,change,reason in (
            (0x231470,{"scope_assembly":"Assembly-CSharp"},"sprite owner changed"),
            (0x2314b8,{"rid":0x15c},"sprite activation changed"),
            (0x2314a7,0x2314ac,"LevelInit branch changed"),
        ):
            altered=[]
            for row in original:
                operand=row.get("operand")
                if row["offset"]==site:
                    altered.append(dict(row,operand={**operand,**change} if isinstance(change,dict) else change))
                else:
                    altered.append(row)
            methods[p.METHOD]["instructions"]=altered
            with self.subTest(site=site), self.assertRaisesRegex(aot.Unsupported,reason):
                aot.emit_c(methods,roots,**opts)
        methods[p.METHOD]["instructions"]=original
        if os.getenv("ARM11_CC"):
            self.run_original_body(source)

    def run_original_body(self,source):
        cc=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            obj,ld,elf=(root/x for x in ("plane.o","entry.ld","check.elf"))
            aot.compile_object(source,obj,cc)
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            units=("cuphead_plane_player_activation_test","cuphead_gameobject_activation","cuphead_level_current",
                   "cuphead_player_manager_players","cuphead_component_cast","cuphead_unity_objects",
                   "cuphead_object_arena","cuphead_managed_string")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                            *[str(native/(name+".c")) for name in units],str(obj),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=350000)

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and audit(),"requires linked original images")
    def test_linked_original_plane_activation_core_icalls(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            linked=p.prove_plane_player_activation(md,aot.read_methods(audit(),p.GAME))
        finally:
            md.close()
        self.assertEqual(linked["engine"],(0x06000360,0x06000489))
        self.assertEqual(linked["sites"],p.SITES)
