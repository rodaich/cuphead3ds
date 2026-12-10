"""Check the original StartDead owner/activation prefix without replacing the tail."""
import os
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
