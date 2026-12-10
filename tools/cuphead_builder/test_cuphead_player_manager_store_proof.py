"""Tests for fail-closed original PlayerManager dictionary evidence."""
import os
from pathlib import Path
from types import SimpleNamespace as Row
import unittest

try:
    from . import cuphead_player_manager_store_proof as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_player_manager_store_proof as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


def op(offset,kind,token):
    return Row(offset=offset,opcode=Row(name=kind),operand=Row(value=token) if token is not None else None)


class PlayerManagerStoreProofTests(unittest.TestCase):
    def test_awake_publish_before_two_distinct_null_slots(self):
        prefix=[op(0,"ldc.i4.0",None),op(1,"stsfld",0x040048c2)]
        raw=prefix+[op(*args) for args in p.AWAKE_SITES]
        p.verify_awake_prefix(raw)
        for position in (2,3,5,6,7,9,10,11):
            copy=raw[:]
            copy[position]=op(copy[position].offset,"ret",None)
            with self.subTest(position=position),self.assertRaisesRegex(ValueError,"awake_prefix"):
                p.verify_awake_prefix(copy)

    def test_scan_tiny_and_fat_cil_bodies_not_trailing_bytes(self):
        # Both representations contain a one-byte Ret; bytes beyond the
        # bounded CIL stream are not candidates for FieldDef uses.
        code=b"\x2a"
        fat=b"\x13\x30\x08\x00\x01\x00\x00\x00\x00\x00\x00\x00"
        for header in (b"\x06",fat):
            data=b"\x00"+header+code+p.BACKING.to_bytes(4,"little")
            pe=Row(get_data=lambda rva,n:data[rva:rva+n])
            self.assertEqual(p.body_code_bytes(pe,1),code)
            got=Row(get_data=lambda rva,n:data[:len(header)+1][rva:rva+n])
            with self.assertRaises(ValueError):
                p.body_code_bytes(got,1)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "requires the linked original assemblies and private audit")
    def test_linked_dictionary_and_complete_direct_field_uses(self):
        log=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            facts=p.prove_player_manager_store(md,read_methods(log,p.GAME),read_methods(log,p.CLR))
        finally:
            md.close()
        self.assertEqual(facts["seed_keys"],(0,1))
        self.assertEqual(facts["direct_field_uses"][facts["awake_method"]],
                         ((0x23aacb,"stsfld"),(0x23aad0,"ldsfld"),(0x23aadc,"ldsfld")))
        self.assertEqual(facts["live_value_view_site"],(0x0600427a,0x23bec0))
        self.assertEqual(facts["signed_key_equality"],"exact_bits")
        self.assertFalse(facts["covers_runtime_dictionary"])
