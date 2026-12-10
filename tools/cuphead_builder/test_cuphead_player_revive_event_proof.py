import os
import shlex
import tempfile
from pathlib import Path
from types import SimpleNamespace as S
from unittest import TestCase, skipUnless

try:
    from . import cuphead_player_revive_event_proof as p, cuphead_arm11_aot as aot
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_player_revive_event_proof as p
    import cuphead_arm11_aot as aot
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


class ReviveEventProofTests(TestCase):
    @skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"requires authorized original method audit")
    def test_exact_original_sources_and_explicit_null_clears(self):
        path=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
        game=read_methods(path,p.GAME)
        def instruction(row):
            arg=row.get("operand")
            if isinstance(arg,dict) and arg.get("kind")=="metadata_token":
                table={"MethodDef":6,"MemberRef":10,"Field":4,"MethodSpec":43,"TypeDef":2,"TypeRef":1}
                arg=S(value=table[arg["table"]]<<24|arg["rid"])
            return S(offset=row["offset"],opcode=S(name=row["opcode"]),operand=arg)
        for method,spec in p.DISPATCH.items():
            il=[instruction(row) for row in game[method]["instructions"]]
            self.assertEqual(p.dispatch_flow(il,spec),
                             "controller_center" if method==0x06003cb9 else "effect_world_position")
            for off,arg in ((spec[2],S(value=p.REV if spec[1]==p.PRE else p.PRE)),
                            (spec[2]+5,spec[5]+1),(spec[4],S(value=0x06003cbc))):
                mutated=il.copy()
                index=next(i for i,x in enumerate(il) if x.offset==off)
                mutated[index]=S(**{**vars(il[index]),"operand":arg})
                with self.subTest(method=method,site=off),self.assertRaises(p.ReviveEventProofError):
                    p.dispatch_flow(mutated,spec)
            if spec[6]:
                at=next(i for i,x in enumerate(il) if x.offset==spec[6])-1
                il[at]=S(**{**vars(il[at]),"opcode":S(name="ldarg.1")})
                with self.assertRaisesRegex(p.ReviveEventProofError,"clear"):
                    p.dispatch_flow(il,spec)

    @skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE") or os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                "requires authorized original method audit")
    def test_compile_authored_cas_accessors_and_reach_past_the_exact_clear(self):
        local=os.getenv("CUPHEAD_LOCAL_ARCHIVE")
        path=Path(local)/"methods.jsonl" if local else Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        game=read_methods(path,p.GAME)
        field=dict(owner=0x02000a09,delegate=0x020009d3,invoke=0x06003b3d,cas=0x2b000288,native_cas=0x060038c4,
            payload_bytes=92,covers_field_layout=True,covers_event_execution=False,covers_runtime_instantiation=False,
            assembly_sha256="0"*64,field_abi={p.PRE:dict(name="OnPreReviveEvent",offset=84,width=4),
            p.REV:dict(name="OnReviveEvent",offset=88,width=4)},
            dispatch={m:dict(field=r[1],first_read=r[2],reload=r[3],invoke=r[4],explicit_clear=r[6],
                argument="controller_center" if m==0x06003cb9 else "effect_world_position") for m,r in p.DISPATCH.items()})
        # The scope/digest stand in for raw verification. The original byte
        # pins and the emitted ARM11 accessors are exercised below.
        receipt=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
                     player_revive_field=field)
        refs={"0x020009d2":"AbstractPlayerController","0x02000a09":"PlayerDeathEffect",
              "0x020009d3":"OnReviveHandler","0x02000a1d":"LevelPlayerController","0x0200035c":"AbstractMonoBehaviour",
              "0x01000003":"UnityEngine.Transform","0x01000012":"UnityEngine.GameObject"}
        external={"0x01000003":"UnityEngine.Transform","0x01000012":"UnityEngine.GameObject",
                  "0x01000008":"UnityEngine.Vector3","0x0100000b":"UnityEngine.Vector2","0x0100003a":"UnityEngine.Quaternion"}
        cfg=dict(player_find_proof=receipt,unity_registry=True,ref_types=refs,external_types=external,
            base_prefixes={"0x02000a09":"0x0200035c"},value_types={"0x01000008":12,"0x0100000b":8,"0x0100003a":16},
            vector2_math="0x0100000b",camera_values={"UnityEngine.Vector3":"0x01000008","UnityEngine.Quaternion":"0x0100003a"})
        roots=list(aot.PLAYER_REVIVE_ACCESSORS)
        selected={k:game[k] for k in roots+[0x06003cba,0x06000956]}
        selected[0x060012c4]={}
        source=aot.emit_c(selected,roots,**cfg)
        for verb in ("add","remove"):
            for slot in (0x06003b37,0x06003b3a):
                self.assertIn(f"cup_player_revive_field_{verb}(self,0x{slot:08x}u,arg0)",source)
        self.assertIn("cup_install_original_player_revive_field",source)
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as tmp:
                aot.compile_object(source,Path(tmp)/"checked-events.o",shlex.split(os.environ["ARM11_CC"]))
        receipt["player_startdead"]=dict(method=0x06003d66,owner=0x02000a1d,sites=(0x21d205,0x21d20b),
                                       core=(0x06000360,0x06000489),disabled=0,covers_original_death_effect=False)
        receipt["player_startdead_position"]=dict(method=0x06003d66,world_site=0x21d216,
            y_sites=(0x21d21f,0x21d22a),conversion_site=0x21d242,offset_bits=0x447a0000,local=0)
        with self.assertRaisesRegex(aot.Unsupported,"IL_1c917e call"):
            aot.emit_c(selected,[0x06003cba],**cfg)
        field["field_abi"][p.REV]["offset"]=84
        with self.assertRaisesRegex(aot.Unsupported,"invalid original player revive field proof"):
            aot.emit_c(selected,roots,**cfg)

    @skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                "requires original exact game and signed mscorlib")
    def test_linked_original_slots_cas_and_direct_uses(self):
        path=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            result=p.prove_player_revive_events(md,read_methods(path,p.GAME),read_methods(path,p.CLR))
        finally:
            md.close()
        self.assertEqual(set(result["slots"]),{0x0400440c,0x0400440d})
        self.assertEqual(result["native_cas"],0x060038c4)
        self.assertEqual(result["dispatch"][0x06003cb9]["argument"],"controller_center")
        self.assertEqual(result["dispatch"][0x06003cba]["explicit_clear"],0x1c9178)
        self.assertFalse(result["covers_field_layout"])
