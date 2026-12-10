import os
import shlex
import tempfile
from pathlib import Path
from types import SimpleNamespace as S
import unittest

try:
    from . import cuphead_player_revive_position_proof as p, cuphead_arm11_aot as aot
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_player_revive_position_proof as p
    import cuphead_arm11_aot as aot
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


class RevivePositionProofTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"requires authorized original audit")
    def test_original_bodies_have_exact_vector_setter_tail(self):
        path=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
        game=read_methods(path,"Assembly-CSharp.dll")
        for method,(_,site,pin) in p.CALLS.items():
            rows=[]
            for row in game[method]["instructions"]:
                code=bytes.fromhex(row["bytes"])
                arg=S(value=int.from_bytes(code[1:],"little")) if row["opcode"] in ("call","callvirt") else None
                rows.append(S(opcode=S(name=row["opcode"]),offset=row["offset"],operand=arg,get_bytes=lambda b=code:b))
            p.check_tail(rows,site,pin)
            rows[-2].operand=S(value=0x06000956)
            with self.assertRaisesRegex(ValueError,"position_flow_unverified"):
                p.check_tail(rows,site,pin)

    @unittest.skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE") or os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires an authorized original audit")
    def test_original_callback_emits_only_scoped_native_root_setter(self):
        local=os.getenv("CUPHEAD_LOCAL_ARCHIVE")
        path=Path(local)/"methods.jsonl" if local else Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        game=read_methods(path,"Assembly-CSharp.dll")
        root=0x06003b37
        m={root:game[root],0x060012c4:{}}
        # Only the tested callback uses original CIL here. Its unrelated
        # dependencies provide signatures while we verify code generation.
        for t in (0x06003b11,0x060042e4,0x06000956):
            m[t]=dict(game[t],local_signature_hex="",instructions=
                      [{"offset":0,"opcode":"ldnull"},{"offset":1,"opcode":"ret"}] if t!=0x060042e4
                      else [{"offset":0,"opcode":"ret"}])
        refs={"0x020009d2":"AbstractPlayerController","0x0200035c":"AbstractMonoBehaviour",
              "0x02000ad3":"PlayerStatsManager","0x01000003":"UnityEngine.Transform"}
        extern={"0x01000003":"UnityEngine.Transform","0x01000008":"UnityEngine.Vector3",
                "0x0100000b":"UnityEngine.Vector2","0x0100003a":"UnityEngine.Quaternion"}
        proof=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
                   player_revive_position=dict(sites={0x06003b37:0x21226c,0x06003b3a:0x212343},
                   member=0x17c,core_wrapper=0x0600113b,core_native=0x0600113d,covers_live_physics=False))
        field={"0x040042cd":dict(owner_token="0x020009d2",owner="AbstractPlayerController",
               symbol="AbstractPlayerController::_isReviving",signature_hex="0602",offset=0,object_size=4)}
        options=dict(unity_registry=True,player_find_proof=proof,ref_types=refs,external_types=extern,fields=field,
                     base_prefixes={"0x020009d2":"0x0200035c"},value_types={"0x01000008":12,"0x0100000b":8,"0x0100003a":16},
                     vector2_math="0x0100000b",camera_values={"UnityEngine.Vector3":"0x01000008","UnityEngine.Quaternion":"0x0100003a"})
        body=aot.emit_c(m,[root],**options)
        self.assertIn("if (!cup_u_set_revive_root_position(self,",body)
        self.assertNotIn("cup_u_set_spawn_root_position(",body)
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as tmp:
                aot.compile_object(body,Path(tmp)/"revive-pos.o",shlex.split(os.environ["ARM11_CC"]))
        proof.pop("player_revive_position")
        with self.assertRaisesRegex(aot.Unsupported,"IL_21226c callvirt"):
            aot.emit_c(m,[root],**options)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "requires exact linked original game and CoreModule DLLs")
    def test_linked_original_scoped_revive_position_setters(self):
        log=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            r=p.prove_player_revive_position(md,read_methods(log,"Assembly-CSharp.dll"),
                                               read_methods(log,"UnityEngine.CoreModule.dll"))
        finally:
            md.close()
        self.assertEqual(r["sites"],{0x06003b37:0x21226c,0x06003b3a:0x212343})
        self.assertFalse(r["covers_live_physics"])
