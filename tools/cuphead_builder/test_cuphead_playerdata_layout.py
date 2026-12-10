"""Canonical layout checks without reading actual save files."""
import hashlib
import json
import os
from pathlib import Path
import unittest

try:
    from . import cuphead_playerdata_layout as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_playerdata_layout as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


def digest(records):
    return hashlib.sha256(json.dumps([(t,n,s.hex(),f) for t,n,s,f in records],
                                     separators=(",",":"),ensure_ascii=True).encode()).hexdigest()


class PlayerDataLayoutTests(unittest.TestCase):
    def test_int32_array_slot_keeps_packed_bool_and_full_span(self):
        records=[
            ("static","ignore",b"\x06\x08",True),
            ("boolean","flag",b"\x06\x02",False),
            (p.SLOT_KEY,"curseCharmPuzzleOrder",b"\x06\x1d\x08",False),
            ("enum","second",bytes.fromhex("06118f80"),False),
            ("list","refs",p.LIST_SIG,False),
        ]
        seen=[]
        out=p.layout_rows(records,lambda n:f"ref-{n}",seen.append,lambda *indices:seen.append(indices),
                          expected_digest=digest(records))
        self.assertEqual(seen,[0xf80,(1,0x24cc)])
        self.assertEqual(out["fields"][p.SLOT_KEY]["offset"],4)
        self.assertEqual(out["object_sizes"][p.BASE_KEY],16)
        self.assertEqual(out["reference_slot_shapes"][p.SLOT_KEY],
                         {"shape":"int32_szarray","raw_type_token":"0x01000090","width":4})
        self.assertNotIn("enum",out["reference_slot_shapes"])
        self.assertNotIn("static",out["fields"])

    def test_list_metadata_coded_indices_include_kind_and_single_byte_rid(self):
        self.assertEqual(p.decode_zone_list(bytes.fromhex("061512050111a4cc")),(1,0x24cc))
        for raw in ("061512040111a4cc","061512050211a4cc","061512050112a4cc","0615120501118f80"):
            with self.subTest(raw=raw), self.assertRaisesRegex(p.PlayerDataLayoutError,"wrong_list"):
                p.decode_zone_list(bytes.fromhex(raw))

    def test_reordered_or_changed_complete_metadata_refuses(self):
        records=[("a","flag",b"\x06\x02",False),
                 ("b","array",b"\x06\x1d\x08",False)]
        expected=digest(records)
        with self.assertRaisesRegex(p.PlayerDataLayoutError,"field_order_changed"):
            p.layout_rows(list(reversed(records)),None,None,None,expected_digest=expected)
        records[1]=("b","array",b"\x06\x1d\x09",False)
        with self.assertRaisesRegex(p.PlayerDataLayoutError,"unsupported_field"):
            p.layout_rows(records,None,None,None,expected_digest=digest(records))

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "needs untouched linked original assemblies")
    def test_exact_original_full_playerdata_payload_and_puzzle_array(self):
        md=None
        try:
            archive=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
            game=read_methods(archive,p.GAME)
            md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
            proof=p.prove_playerdata_puzzle_layout(md,md.game.net.mdtables,game)
        except p.PlayerDataLayoutError as exc:
            self.fail(str(exc))
        except Exception:
            self.fail("playerdata_layout_original_fixture_unavailable")
        finally:
            if md is not None:
                md.close()
        self.assertEqual(proof,{"playerdata_puzzle_layout_verified":True,"owner":0x0200040b,
                               "field":0x040017cf,"offset":16,"payload_bytes":104,"int32_array_stride":4})


if __name__=="__main__":
    unittest.main()
