"""Preserve PlanePlayerController.StartDead, not just the initial blocker."""
import os
from pathlib import Path
from types import SimpleNamespace as S
from unittest import TestCase, skipUnless
import shlex
import subprocess
import tempfile

try:
    from . import cuphead_arm11_aot as aot, cuphead_plane_player_startdead_proof as p
    from . import test_cuphead_fixed_time as arm
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_plane_player_startdead_proof as p
    import test_cuphead_fixed_time as arm
    from cuphead_collision_layout import Metadata


def audit():
    if os.getenv("CUPHEAD_PRIVATE_AUDIT"):
        return Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
    if os.getenv("CUPHEAD_LOCAL_ARCHIVE"):
        return Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
    return None


def raw(body):
    table={"Field":4,"MethodDef":6,"MemberRef":10}
    return [S(offset=i["offset"],opcode=S(name=i["opcode"]),
              operand=S(value=table[(i["operand"])["table"]]<<24|i["operand"]["rid"])
                  if isinstance(i.get("operand"),dict) else i.get("operand"),
              get_bytes=lambda b=bytes.fromhex(i["bytes"]):b) for i in body]


def fixture(original):
    tf,pid,inp,stats,deaths,create=0x06000956,0x06003b14,0x06003b10,0x06003b11,0x060042a8,0x06003cab
    pre,rev,add_pre,add_rev=0x06003b37,0x06003b3a,0x06003cad,0x06003caf
    methods={t:dict(original[t]) for t in (p.METHOD,tf,pid,inp,stats,deaths,create,pre,rev,add_pre,add_rev)}
    methods[0x060012c4]={}
    plane,base,mb,effect="0x02000a99","0x020009d2","0x0200035c","0x02000a09"
    fields={}
    def field(rid,tag,owner,name,signature,offset,size):
        symbol=owner+"::"+name
        fields[f"0x04{rid:06x}"]=dict(owner=owner,owner_token=tag,symbol=symbol,
            signature_hex=signature,offset=offset,object_size=size)
        return dict(kind="metadata_token",table="Field",rid=rid,symbol=symbol,declaring_type_token=tag)
    def ins(op,operand=None,rawcode=""):
        return dict(opcode=op,operand=operand,bytes=rawcode)
    def body(t,*sequence):
        methods[t].update(local_signature_hex="",instructions=[dict(i,offset=j)
                         for j,i in enumerate((*sequence,ins("ret")))])
    a=field(0xfff0,mb,"AbstractMonoBehaviour","fixtureTransform","06120d",0,4)
    b=field(0xfff1,base,"AbstractPlayerController","fixtureStats","0612ab4c",4,8)
    field(0x47a4,plane,"PlanePlayerController","deathEffect","0612a824",8,12)
    mode=field(0xfff2,effect,"PlayerDeathEffect","fixtureMode","0608",0,16)
    world_y=field(0xfff3,effect,"PlayerDeathEffect","fixtureWorldY","060c",4,16)
    pre_event=field(0xfff4,effect,"PlayerDeathEffect","fixturePre","0612a74c",8,16)
    rev_event=field(0xfff5,effect,"PlayerDeathEffect","fixtureRev","0612a74c",12,16)
    body(tf,ins("ldarg.0"),ins("ldfld",a))
    body(stats,ins("ldarg.0"),ins("ldfld",b))
    body(pid,ins("ldc.i4.0"))
    body(inp,ins("ldnull"))
    body(deaths,ins("ldc.i4.2"))
    y=dict(kind="metadata_token",table="MemberRef",symbol="UnityEngine.Vector2::y",
           signature_hex="060c",scope_assembly="UnityEngine.CoreModule",scope_public_key_token="")
    body(create,ins("ldarg.0"),ins("ldarg","argument(0x0005)"),ins("stfld",mode),
                ins("ldarg","argument(0x0003)"),ins("stloc.0"),
                ins("ldarg.0"),ins("ldloca.s",0),ins("ldfld",y),ins("stfld",world_y),
                ins("ldarg.0"))
    methods[create]["local_signature_hex"]="0701112d"
    for t in (pre,rev):
        body(t)
    for t,f in ((add_pre,pre_event),(add_rev,rev_event)):
        body(t,ins("ldarg.0"),ins("ldarg.1"),ins("stfld",f))
    ground=dict(method=p.GROUND,owner=p.GROUND_OWNER,sites=(0x21d205,0x21d20b),
                core=(0x06000360,0x06000489),disabled=0,covers_original_death_effect=False)
    pos=dict(method=p.GROUND,world_site=0x21d216,y_sites=(0x21d21f,0x21d22a),
             conversion_site=0x21d242,offset_bits=0x447a0000,local=0)
    slots=dict(caller=p.GROUND,effect=0x02000a09,delegate=0x020009d3,ctor=0x06003b3c,
        invoke=0x06003b3d,signature_hex="2001011121",sites=aot.PLAYER_REVIVE_SITES,event_add=aot.PLAYER_REVIVE_EVENTS,
        targets={slot:{r:slot for r in (0x02000a1d,0x02000a99,0x020009dd)} for slot in (pre,rev)},
        covers_event_slot_runtime=False,covers_callback_execution=False)
    receipt=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
        player_startdead=ground,player_startdead_position=pos,player_revive_slots=slots,
        plane_player_startdead=dict(method=p.METHOD,owner=p.OWNER,site_delta=p.DELTA,
            death_effect_field=p.DEATH_FIELD,factory_plane_flag=True,requires_ground_shared_engine_and_slot_proofs=True))
    external={"0x01000012":"UnityEngine.GameObject","0x01000003":"UnityEngine.Transform",
              "0x01000008":"UnityEngine.Vector3","0x0100000b":"UnityEngine.Vector2"}
    refs={k:v for k,v in external.items() if k in ("0x01000003","0x01000012")}
    refs.update({plane:"PlanePlayerController",base:"AbstractPlayerController",mb:"AbstractMonoBehaviour",
                 "0x02000a1d":"LevelPlayerController",effect:"PlayerDeathEffect","0x020009d3":"OnReviveHandler",
                 "0x02000ac9":"PlayerInput","0x02000ad3":"PlayerStatsManager"})
    return methods,dict(unity_registry=True,arena_ref_writes=True,value_types={"0x01000008":12,"0x0100000b":8,"0x0100003a":16},
        external_types={**external,"0x0100003a":"UnityEngine.Quaternion"},fields=fields,ref_types=refs,
        enum32={"0x02000ac8":"08","0x02000ad0":"08"},base_prefixes={plane:base,base:mb},
        vector2_math="0x0100000b",camera_values={"UnityEngine.Vector3":"0x01000008","UnityEngine.Quaternion":"0x0100003a"},
        player_find_proof=receipt)


class PlaneStartDeadTests(TestCase):
    @skipUnless(audit(),"requires authorized original audit")
    def test_original_plane_disable_position_factory_and_revive_tuple(self):
        original=aot.read_methods(audit(),p.GAME)
        ground,plane=raw(original[p.GROUND]["instructions"]),raw(original[p.METHOD]["instructions"])
        p.verify_homology(ground,plane)
        wrong=next(x for x in plane if x.offset==p.DEATH_FIELD_LOAD)
        wrong.operand=S(value=0x040044af)
        with self.assertRaisesRegex(ValueError,"field_operand"):
            p.verify_homology(ground,plane)
        methods,options=fixture(original)
        source=aot.emit_c(methods,[p.METHOD],**options)
        for c in ("cup_u_read_component_gameobject(self","cup_u_set_gameobject_active_scoped(",
                  "cup_u_read_transform_world_position(","cup_player_revive_delegate_new(self,"):
            self.assertIn(c,source)
        self.assertEqual(source.count("=cup_player_revive_delegate_new(self,"),2)
        receipt=options["player_find_proof"].pop("plane_player_startdead")
        with self.assertRaisesRegex(aot.Unsupported,"IL_233ac9 call"):
            aot.emit_c(methods,[p.METHOD],**options)
        options["player_find_proof"]["plane_player_startdead"]=receipt
        shadow=methods[p.METHOD]["instructions"]
        methods[p.METHOD]["instructions"]=[dict(i,opcode="ldc.i4.0",bytes="16")
            if i["offset"]==p.PLANE_FLAG_LOAD else i for i in shadow]
        with self.assertRaisesRegex(aot.Unsupported,"StartDead body changed"):
            aot.emit_c(methods,[p.METHOD],**options)
        methods[p.METHOD]["instructions"]=[dict(i,opcode="ldc.i4.0")
            if i["offset"]==p.PLANE_FLAG_LOAD else i for i in shadow]
        with self.assertRaisesRegex(aot.Unsupported,"factory flags changed"):
            aot.emit_c(methods,[p.METHOD],**options)
        if os.getenv("ARM11_CC"):
            self.run_fixture(source)

    def run_fixture(self,source):
        cc=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            obj,elf,ld=(root/n for n in ("plane.o","plane.elf","entry.ld"))
            aot.compile_object(source,obj,cc)
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            units=("cuphead_plane_player_startdead_test","cuphead_gameobject_activation","cuphead_player_revive_delegate",
                   "cuphead_delegate","cuphead_unity_objects","cuphead_managed_string","cuphead_object_arena")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                *[str(native/(u+".c")) for u in units],str(obj),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=200000)

    @skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and audit(),"requires linked original images")
    def test_linked_original_plane_layout_and_shared_effect_homology(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            receipt=p.prove_plane_player_startdead(md,aot.read_methods(audit(),p.GAME))
        finally:
            md.close()
        self.assertTrue(receipt["factory_plane_flag"])
        self.assertEqual(receipt["death_effect_field"],p.DEATH_FIELD)
