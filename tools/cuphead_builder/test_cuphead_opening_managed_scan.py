import json
from pathlib import Path
import tempfile
import unittest
from tools.cuphead_builder.cuphead_opening_managed_scan import NAMES,stage


class OpeningManagedScan(unittest.TestCase):
    def test_scanner_emits_both_outputs_before_hand_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            data=root/"install"/"game"/"Cuphead_Data"
            (data/"Managed").mkdir(parents=True)
            (data/"level0").touch()
            for name in (*NAMES,"Unneeded.dll"):
                (data/"Managed"/name).write_bytes(name.encode("ascii"))
            def scan(managed,out):
                self.assertEqual(sorted(p.name for p in managed.iterdir()),sorted(NAMES))
                (out/"CUPHEAD-MANAGED-METHODS.jsonl").write_text("{}\n")
                return dict(assemblies=[dict(file=name,methods_with_il=1) for name in NAMES],
                            classes=[{"metadata_token":"test"}],type_references=["scoped"],
                            il_dump="CUPHEAD-MANAGED-METHODS.jsonl",method_count=3,
                            methods_with_il=3,method_body_errors=[],errors=[])
            stage(root,scan)
            record=json.loads((root/"CUPHEAD-MANAGED-TYPE-INDEX.json").read_bytes())
            self.assertEqual(record["type_references"],["scoped"])
            self.assertEqual(Path((root/"game-path").read_text()).resolve(strict=True),
                             data.parent.resolve(strict=True))

    def test_rejects_a_scoped_assembly_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            data=root/"install"/"Cuphead_Data"
            (data/"Managed").mkdir(parents=True)
            (data/"level0").touch()
            for name in NAMES[:2]:
                (data/"Managed"/name).touch()
            (data/"Managed"/NAMES[2]).symlink_to(data/"Managed"/NAMES[0])
            with self.assertRaisesRegex(ValueError,"opening_scan_source"):
                stage(root,None)
            self.assertFalse((root/"managed").exists())
