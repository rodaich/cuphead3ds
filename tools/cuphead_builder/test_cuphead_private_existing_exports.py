import json
from pathlib import Path
import tempfile
import unittest

from .cuphead_private_existing_exports import GAME, TRANSFORM_INPUTS, read_transform_records


class TransformRecordTests(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path=Path(work.name)/"methods.jsonl"
        self.rows=[
            {"assembly":assembly,"metadata_token":f"0x{token:08x}"}
            for assembly,tokens in TRANSFORM_INPUTS.items() for token in tokens
        ]

    def read(self,rows):
        self.path.write_text("\n\n"+"\n".join(map(json.dumps,rows)),encoding="utf-8")
        return read_transform_records(self.path)

    def test_exact_slice_in_compiler_order_with_unrelated_rows(self):
        irrelevant={"assembly":"Unrelated.dll","metadata_token":self.rows[0]["metadata_token"]}
        self.assertEqual(self.read([irrelevant,*reversed(self.rows),irrelevant]),self.rows)

    def test_missing_and_cross_assembly_decoy_are_rejected(self):
        missing,*remaining=self.rows
        with self.assertRaisesRegex(ValueError,"private_transform_missing_method"):
            self.read([dict(missing,assembly="Unrelated.dll"),*remaining])

    def test_duplicate_even_outside_the_slice_is_rejected(self):
        extra={"assembly":GAME,"metadata_token":"0x06000005"}
        for duplicate in (self.rows[0],extra):
            with self.subTest(duplicate=duplicate["metadata_token"]):
                with self.assertRaisesRegex(ValueError,"private_transform_ambiguous_method"):
                    self.read([*self.rows,extra,duplicate])
