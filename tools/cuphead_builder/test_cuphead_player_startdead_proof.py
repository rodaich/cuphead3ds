"""Check the original StartDead owner/activation prefix without replacing the tail."""
import os
import shlex
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest

try:
    from . import cuphead_player_startdead_proof as p, cuphead_arm11_aot as aot
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_player_startdead_proof as p
    import cuphead_arm11_aot as aot
    from cuphead_collision_layout import Metadata


def source_audit():
    private=os.getenv("CUPHEAD_PRIVATE_AUDIT")
    archive=os.getenv("CUPHEAD_LOCAL_ARCHIVE")
    return Path(private)/"CUPHEAD-MANAGED-METHODS.jsonl" if private else Path(archive)/"methods.jsonl" if archive else None


class PlayerStartDeadProofTests(unittest.TestCase):
    @unittest.skipUnless(source_audit(),"requires authorized original audit")
    def test_original_owner_and_literal_disable_are_compiled_not_skipped(self):
        methods=aot.read_methods(source_audit(),p.GAME)
        start=dict(methods[p.METHOD])
        rows=start["instructions"]
        # The archive pointer representations are independently checked against
        # raw bytes in private CI, then the exact prefix is compiled.
        raw=[]
        for row in rows:
            code=bytes.fromhex(row["bytes"])
            operand=(SimpleNamespace(value=int.from_bytes(code[1:],"little"))
                     if row["opcode"] in ("call","callvirt") else None)
            raw.append(SimpleNamespace(offset=row["offset"],opcode=SimpleNamespace(name=row["opcode"]),
                                       operand=operand,get_bytes=lambda b=code:b))
        p.check_prefix(raw)
        raw[3].operand=SimpleNamespace(value=0x0a00015c)
        with self.assertRaisesRegex(ValueError,"prefix_unverified"):
            p.check_prefix(raw)
        receipt=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
                     player_startdead={"method":p.METHOD,"owner":p.TYPE,"sites":(0x21d205,0x21d20b),
                                       "core":(0x06000360,0x06000489),"disabled":0,"covers_original_death_effect":False})
        options=dict(unity_registry=True,value_types={"0x01000008":12,"0x0100000b":8,"0x0100003a":16},
                     external_types={"0x01000008":"UnityEngine.Vector3","0x01000012":"UnityEngine.GameObject",
                                     "0x0100000b":"UnityEngine.Vector2","0x0100003a":"UnityEngine.Quaternion"},
                     vector2_math="0x0100000b",camera_values={"UnityEngine.Vector3":"0x01000008",
                         "UnityEngine.Quaternion":"0x0100003a"},
                     ref_types={"0x01000012":"UnityEngine.GameObject","0x02000a1d":"LevelPlayerController",
                                "0x020009d2":"AbstractPlayerController","0x02000a09":"PlayerDeathEffect"},
                     player_find_proof=receipt)
        partial={p.METHOD:start,0x060012c4:{}}  # deliberately do not provide the later transform method
        with self.assertRaisesRegex(aot.Unsupported,"IL_21d211 call"):
            aot.emit_c(partial,[p.METHOD],**options)
        # Give the compiler the original accessor signatures and checked test
        # receiver shapes. The later effect factory is deliberately absent;
        # a hard failure there is not a claim that StartDead is executable.
        partial.update({t:methods[t] for t in (0x06000956,0x06003b14,0x06003b10,0x06003b11,0x060042a8)})
        options["external_types"]["0x01000003"]="UnityEngine.Transform"
        options["ref_types"].update({"0x01000003":"UnityEngine.Transform","0x0200035c":"AbstractMonoBehaviour",
                                     "0x02000ac9":"PlayerInput","0x02000ad3":"PlayerStatsManager"})
        options["enum32"]={"0x02000ac8":"08"}
        options["base_prefixes"]={"0x02000a1d":"0x020009d2","0x020009d2":"0x0200035c"}
        with self.assertRaisesRegex(aot.Unsupported,"IL_21d216 callvirt"):
            aot.emit_c(partial,[p.METHOD],**options)
        receipt["player_startdead_position"]=dict(method=p.METHOD,world_site=0x21d216,
            y_sites=(0x21d21f,0x21d22a),conversion_site=0x21d242,offset_bits=0x447a0000,local=0)
        with self.assertRaisesRegex(aot.Unsupported,"IL_21d230 ldfld"):
            aot.emit_c(partial,[p.METHOD],**options)
        options["fields"]={"0x040044af":dict(owner="LevelPlayerController",owner_token="0x02000a1d",
                    symbol="LevelPlayerController::deathEffect",signature_hex="0612a824",offset=0,object_size=4)}
        with self.assertRaisesRegex(aot.Unsupported,"IL_21d254 callvirt"):
            aot.emit_c(partial,[p.METHOD],**options)
        options["enum32"]["0x02000ad0"]="08"
        options["ref_types"]["0x020009d3"]="OnReviveHandler"
        factory=0x06003cab
        partial[factory]=methods[factory]
        with self.assertRaisesRegex(aot.Unsupported,"IL_21d25d ldvirtftn"):
            aot.emit_c(partial,[p.METHOD],**options)
        slots=(0x06003b37,0x06003b3a)
        partial.update({key:methods[key] for key in slots})
        receipt["player_revive_slots"]=dict(caller=p.METHOD,effect=0x02000a09,delegate=0x020009d3,ctor=0x06003b3c,
            invoke=0x06003b3d,signature_hex="2001011121",sites=aot.PLAYER_REVIVE_SITES,event_add=aot.PLAYER_REVIVE_EVENTS,
            targets={slot:{r:slot for r in (0x02000a1d,0x02000a99,0x020009dd)} for slot in slots},
            covers_event_slot_runtime=False,covers_callback_execution=False)
        with self.assertRaisesRegex(aot.Unsupported,"IL_21d268 callvirt"):
            aot.emit_c(partial,[p.METHOD],**options)
        partial[0x06003cad]=methods[0x06003cad]
        with self.assertRaisesRegex(aot.Unsupported,"IL_21d27b callvirt"):
            aot.emit_c(partial,[p.METHOD],**options)
        # Compile original StartDead with ABI-shaped synthetic dependencies.
        # This verifies the cross-module call adapters, not the original
        # event providers, effect prefab, or callback bodies.
        partial[0x06003caf]=methods[0x06003caf]
        blank={0x06000956,0x06003b10,0x06003b11,factory}
        scalar={0x06003b14,0x060042a8}
        for key in blank|scalar|{*slots,0x06003cad,0x06003caf}:
            r=dict(partial[key],local_signature_hex="")
            ops=[dict(offset=1,opcode="ret")]
            if key in blank|scalar:
                ops.insert(0,dict(offset=0,opcode="ldnull" if key in blank else "ldc.i4.0"))
            r["instructions"]=ops
            partial[key]=r
        image=aot.emit_c(partial,[p.METHOD],**options)
        self.assertIn("cup_install_original_player_revive_targets",image)
        self.assertIn("cup_player_revive_bind_targets(authored,6u)",image)
        self.assertEqual(image.count("=cup_player_revive_delegate_new(self,&revive_binding)"),2)
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as tmp:
                aot.compile_object(image,Path(tmp)/"revive-closure.o",shlex.split(os.environ["ARM11_CC"]))
        receipt.pop("player_revive_slots")
        receipt.pop("player_startdead_position")
        receipt.pop("player_startdead")
        with self.assertRaisesRegex(aot.Unsupported,"IL_21d205 call"):
            aot.emit_c(partial,[p.METHOD],**options)

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and source_audit(),"requires original images")
    def test_real_startdead_owner_scope_and_opaque_setactive(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            result=p.prove_player_startdead(md,aot.read_methods(source_audit(),p.GAME))
        finally:
            md.close()
        self.assertEqual(result["sites"],(0x21d205,0x21d20b))
        self.assertFalse(result["covers_original_death_effect"])
