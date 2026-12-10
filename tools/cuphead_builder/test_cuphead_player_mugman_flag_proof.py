import os
from pathlib import Path
from unittest import TestCase, skipUnless

try:
    from . import cuphead_player_mugman_flag_proof as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_player_mugman_flag_proof as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


class MugmanFlagProofTests(TestCase):
    def test_audit_must_scope_same_field_owner(self):
        game={p.WRITER: {"instructions":[{"offset":p.WRITER_SITE,"opcode":"stsfld","operand":{
            "kind":"metadata_token","table":"Field","rid":0x48ca,"declaring_type_token":"0x02000aca",
            "symbol":"PlayerManager::player1IsMugman"}}]}}
        with self.assertRaisesRegex(p.PlayerMugmanFlagError,"identity_unverified"):
            p.audit_sites(game)

    @skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"requires authorized original audit")
    def test_original_audit_sites_are_complete_and_no_default_write_is_invented(self):
        path=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
        game=read_methods(path,p.GAME)
        sites=p.audit_sites(game)
        p.verify_sites(sites,sites)
        for mutate in (
            {p.CCTOR:((0x23c122,"stsfld"),)},
            {p.WRITER:((0x20e6e1,"ldsflda"),(0x20e6f1,"ldsfld"))},
            {0x06003d0a:((0x21b088,"ldsfld"),(0x21b0a3,"ldsfld"))},
            {0x060040b8:((0x2313ff,"ldsfld"),(0x231445,"ldsflda"))},
        ):
            with self.subTest(mutate=mutate),self.assertRaises(p.PlayerMugmanFlagError):
                altered={**sites,**mutate}
                p.verify_sites(altered,altered)
        with self.assertRaisesRegex(p.PlayerMugmanFlagError,"raw_audit_mismatch"):
            p.verify_sites(sites,{k:v for k,v in sites.items() if k!=p.WRITER})

    @skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                "requires the original game image and private audit")
    def test_original_raw_flag_and_selection_provider(self):
        path=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            facts=p.prove_player_mugman_flag(md,read_methods(path,p.GAME))
        finally:
            md.close()
        self.assertEqual(facts["field"],0x040048ca)
        self.assertTrue(facts["default_zero"])
        self.assertEqual(facts["sole_writer"],(0x06003a10,0x20e6e1))
        self.assertEqual(facts["writer_read"],(0x06003a10,0x20e6f1))
        self.assertFalse(facts["covers_runtime_storage"])
        self.assertFalse(facts["covers_cross_assembly_writes"])
