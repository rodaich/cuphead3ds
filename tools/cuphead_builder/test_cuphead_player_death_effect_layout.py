import os
from pathlib import Path
from unittest import TestCase, skipUnless

try:
    from . import cuphead_player_death_effect_layout as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
    from .cuphead_transform_list_proof import CLR
except ImportError:
    import cuphead_player_death_effect_layout as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata
    from cuphead_transform_list_proof import CLR


class DeathEffectLayoutTests(TestCase):
    def test_port_offsets_require_exact_order_and_closed_event_type(self):
        own=p.canonical_effect_members(p.OWN_FIELDS)
        seen=set()
        base=[(f"prior{i}",f"word{i}",b"\x06\x08") for i in range(8)]
        def resolve(coded):
            return f"0x{(0x01000000 if coded&1 else 0x02000000)|(coded>>2):08x}"
        value=p.assemble(((p.BASE,"AbstractMonoBehaviour",base),(p.OWNER,p.TITLE,own)),resolve,seen.add)
        self.assertEqual(seen,{0x2b20,0x2b40})
        self.assertEqual(value["object_sizes"][p.OWNER],92)
        self.assertEqual([v["offset"] for v in p.checked_event_fields(value).values()],[84,88])
        paths=[p.OWN_FIELDS[:-1],tuple(reversed(p.OWN_FIELDS)),p.OWN_FIELDS[:-1]+((0x440d,"OnReviveEvent","0612a750"),)]
        for altered in paths:
            with self.assertRaisesRegex(p.DeathEffectLayoutError,"ordered_instance_schema"):
                p.canonical_effect_members(altered)
        value["reference_slot_shapes"]["0x0400440c"]["raw_type_token"]="0x020009d4"
        with self.assertRaisesRegex(p.DeathEffectLayoutError,"slot_layout"):
            p.checked_event_fields(value)

    @skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                "requires authorized original signed-linked DLLs and private audit")
    def test_linked_original_death_effect_layout_and_event_slots(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        log=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        try:
            result=p.prove_player_revive_event_abi(md,read_methods(log,p.GAME),read_methods(log,CLR))
        finally:
            md.close()
        self.assertEqual(result["payload_bytes"],92)
        self.assertEqual(result["field_abi"][0x0400440c]["offset"],84)
        self.assertEqual(result["field_abi"][0x0400440d]["offset"],88)
        self.assertTrue(result["covers_field_layout"])
        self.assertFalse(result["covers_runtime_instantiation"])
