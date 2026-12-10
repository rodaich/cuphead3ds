"""Exact class, file namespaces, ordered slots and no published identities."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

try:
    from . import cuphead_prefab_sprite_links as links
except ImportError:
    import cuphead_prefab_sprite_links as links


def ptr(path_id, file_id=0):
    return {"m_FileID": file_id, "m_PathID": path_id}


class PrefabSpriteLinksTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = self.root / "Cuphead_Data"
        self.data.mkdir()
        self.plan = {
            "status": "verified_original_player_template_structure",
            "covers_runtime_instantiation": False, "covers_reference_materialization": False,
            "source_level": ["level12", 91001, "MonoBehaviour"],
            "owners": [{"owner": ["sharedassets7.assets", 91002, "GameObject"], "components": [
                {"identity": ["sharedassets7.assets", 91003, "SpriteRenderer"],
                 "ordinal": 0, "metadata_status": "decoded"},
            ]}],
        }
        self.renderer = {"m_GameObject": ptr(91002), "m_Sprite": ptr(91004, 1),
                         "m_Materials": [ptr(91005, 1), ptr(0), ptr(91006), ptr(91005, 1)]}
        self.owner = {"m_Component": [{"component": ptr(91003)}]}
        self.externals = [SimpleNamespace(path="sharedassets8.assets", guid=bytes(16), type=0)]
        self.files = {}
        self.file("sharedassets7.assets", [
            (91002, "GameObject", self.owner), (91003, "SpriteRenderer", self.renderer),
            (91004, "Texture2D", {}), (91005, "Sprite", {}), (91006, "Material", {}),
        ], self.externals)
        self.file("sharedassets8.assets", [(91004, "Sprite", {}), (91005, "Material", {})], [])

    def file(self, name, rows, externals):
        (self.data / name).touch()
        serialized = SimpleNamespace(name=name, externals=externals)
        def strict(tree):
            def parse_as_dict(*, check_read):
                self.assertIs(check_read, True)
                return tree
            return parse_as_dict
        objects = [SimpleNamespace(path_id=pid, type=SimpleNamespace(name=kind),
                                   assets_file=serialized, parse_as_dict=strict(tree))
                   for pid, kind, tree in rows]
        self.files[name] = SimpleNamespace(file=serialized, objects=objects)

    def rows(self):
        return links.inspect(self.root, self.plan, loader=lambda p: self.files[Path(p).name])

    def test_order_duplicate_material_and_null_positions_are_exact(self):
        row, = self.rows()
        self.assertEqual(row.sprite.target, ("sharedassets8.assets", 91004, "Sprite"))
        self.assertEqual([value.target for value in row.materials], [
            ("sharedassets8.assets", 91005, "Material"), None,
            ("sharedassets7.assets", 91006, "Material"),
            ("sharedassets8.assets", 91005, "Material"),
        ])
        self.assertEqual(links.summary([row])["fully_resolved_authored_rows"], 1)
        self.assertFalse(links.summary([row])["covers_runtime_asset_binding"])
        self.assertNotIn("9100", repr(row) + str(links.summary([row])))
        self.assertNotIn("sharedassets", repr(row) + str(links.summary([row])))

    def test_missing_wrong_type_and_bad_null_never_become_an_asset(self):
        self.renderer["m_Sprite"] = ptr(91004) # Same path ID, different file and class.
        self.renderer["m_Materials"] = [ptr(0, 1), ptr(91008), ptr(91005)]
        row, = self.rows()
        self.assertEqual(row.sprite.status, "wrong_target_class")
        self.assertEqual([x.status for x in row.materials],
                         ["invalid_pointer", "missing_local", "wrong_target_class"])
        self.assertTrue(all(item.target is None for item in [row.sprite, *row.materials]))
        self.assertEqual(links.summary([row])["fully_resolved_authored_rows"], 0)

    def test_external_guid_and_duplicate_case_fail_closed(self):
        self.externals[0].guid = b"1" * 16
        row, = self.rows()
        self.assertEqual(row.sprite.status, "unverified_external")
        self.externals[0].guid = bytes(16)
        # A case-insensitive filesystem cannot create both names. Inject
        # the same directory listing without relaxing collision handling.
        entries = [*self.data.iterdir(), self.data / "SHAREDASSETS8.ASSETS"]
        iterdir = Path.iterdir
        with patch.object(Path, "iterdir",
                          lambda path: iter(entries) if path == self.data else iterdir(path)):
            row, = self.rows()
        self.assertEqual(row.sprite.status, "unverified_external")

    def test_invalid_vector_is_not_an_authored_empty_array(self):
        self.renderer["m_Materials"] = {"0": ptr(91005, 1)}
        row, = self.rows()
        self.assertFalse(row.material_vector_verified)
        self.assertEqual(links.summary([row])["fully_resolved_authored_rows"], 0)
        self.renderer["m_Materials"] = []
        row, = self.rows()
        self.assertTrue(row.material_vector_verified)
        self.assertEqual(links.summary([row])["fully_resolved_authored_rows"], 1)

    def test_mismatch_of_authored_component_slot_cannot_admit_renderer(self):
        self.owner["m_Component"] = [{"component": ptr(91004)}]
        row, = self.rows()
        self.assertFalse(row.source_verified)
        self.assertEqual(row.sprite.status, "unverified_source")

    def test_real_parser_error_cannot_publish_private_fields(self):
        def raise_private(*args):
            raise ValueError("private path 91001")
        out = io.StringIO()
        export = self.root / "private-plan.json"
        export.write_text(json.dumps({"schema": 1, "plan": self.plan}))
        with patch.object(links, "inspect", raise_private), contextlib.redirect_stdout(out):
            self.assertEqual(links.main([str(self.root), str(export)]), 1)
        self.assertEqual(out.getvalue(), '{"status":"original_player_sprite_link_inventory_unverified"}\n')


if __name__ == "__main__":
    unittest.main()
