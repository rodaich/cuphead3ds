import json
import pathlib
import tempfile
import unittest
from tools.cuphead_builder.cuphead_dependency_map import analyze

class DependencyMapTests(unittest.TestCase):
    def test_builds_priority_and_call_graph(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            (root / "CUPHEAD-AUDIT-SUMMARY.json").write_text(json.dumps({"managed_classes": 2}), encoding="utf-8")
            types = {"classes": [
                {"assembly": "Assembly-CSharp.dll", "namespace": "", "name": "LevelPlayerMotor",
                 "full_name": "LevelPlayerMotor", "fields": ["velocity"], "methods": ["FixedUpdate", "Jump"]},
                {"assembly": "Assembly-CSharp.dll", "namespace": "", "name": "PlayerStatsManager",
                 "full_name": "PlayerStatsManager", "fields": ["Health"], "methods": ["TakeDamage"]},
            ]}
            (root / "CUPHEAD-MANAGED-TYPE-INDEX.json").write_text(json.dumps(types), encoding="utf-8")
            scene = {"gameobjects": [{}], "transforms": [{}], "script_components": [{}], "prefabs": []}
            (root / "CUPHEAD-SCENE-GRAPH.json").write_text(json.dumps(scene), encoding="utf-8")
            (root / "CUPHEAD-OBJECT-INDEX.csv").write_text(
                "bundle,bundle_path,path_id,type,name,category,reference_count\n"
                "level0,Cuphead_Data\\level0,1,MonoScript,LevelPlayerMotor,player,0\n", encoding="utf-8")
            methods = [
                {"assembly": "Assembly-CSharp.dll", "type": "LevelPlayerMotor", "name": "FixedUpdate",
                 "rva": 1, "body_status": "decoded", "instructions": [
                     {"opcode": "call", "operand": {"symbol": "PlayerStatsManager::TakeDamage"}}]},
                {"assembly": "Assembly-CSharp.dll", "type": "PlayerStatsManager", "name": "TakeDamage",
                 "rva": 2, "body_status": "decoded", "instructions": [{"opcode": "ret", "operand": None}]},
            ]
            (root / "CUPHEAD-MANAGED-METHODS.jsonl").write_text(
                "\n".join(json.dumps(x) for x in methods) + "\n", encoding="utf-8")
            report = analyze(root, root / "out")
            self.assertEqual(report["managed_scan"]["method_records_read"], 2)
            self.assertEqual(len(report["priority_classes"]), 2)
            self.assertEqual(report["unity_scene_graph"]["script_components"], 1)
            self.assertTrue(any(e["source_type"] == "LevelPlayerMotor" and
                                e["target_type"] == "PlayerStatsManager"
                                for e in report["priority_call_edges"]))
            self.assertTrue((root / "out" / "CUPHEAD-IMPLEMENTATION-TASKS.md").is_file())

if __name__ == "__main__":
    unittest.main()
