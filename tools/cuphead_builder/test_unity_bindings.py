import json
import pathlib
import tempfile
import unittest
from tools.cuphead_builder.cuphead_unity_bindings import analyze

class UnityBindingsTests(unittest.TestCase):
    def test_resolves_monoscript_and_keeps_unresolved_components(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td)
            typetrees=[
                {"container_path":"Cuphead_Data\\globalgamemanagers.assets","path_id":515,"type":"MonoScript",
                 "typetree":{"m_ClassName":"CupheadStartScene","m_Namespace":"","m_AssemblyName":"Assembly-CSharp.dll"}},
                {"container_path":"Cuphead_Data\\globalgamemanagers.assets","path_id":1669,"type":"MonoScript",
                 "typetree":{"m_ClassName":"LevelPlayerMotor","m_Namespace":"","m_AssemblyName":"Assembly-CSharp.dll"}},
                {"container_path":"Cuphead_Data\\StreamingAssets\\AssetBundles\\shared.assets","path_id":1669,"type":"MonoScript",
                 "typetree":{"m_ClassName":"LevelPlayerMotor","m_Namespace":"","m_AssemblyName":"Assembly-CSharp.dll"}}
            ]
            (root/"CUPHEAD-UNITY-TYPETREES.jsonl").write_text(
                "\n".join(json.dumps(x) for x in typetrees)+"\n",encoding="utf-8")
            graph={
                "gameobjects":[{"container_path":"Cuphead_Data\\level0","path_id":1,"name":"Player","active":True}],
                "script_components":[
                    {"container_path":"Cuphead_Data\\level0","path_id":11,"script_file_id":1,"script_path_id":1669,
                     "references":[{"field":"$.m_GameObject","file_id":0,"path_id":1}]},
                    {"container_path":"Cuphead_Data\\level0","path_id":12,"script_file_id":1,"script_path_id":9999,
                     "references":[{"field":"$.m_GameObject","file_id":0,"path_id":1}]}
                ]
            }
            (root/"CUPHEAD-SCENE-GRAPH.json").write_text(json.dumps(graph),encoding="utf-8")
            index={"classes":[{"full_name":"LevelPlayerMotor","assembly":"Assembly-CSharp.dll",
                               "fields":["velocity"],"methods":["FixedUpdate","Move"]}]}
            (root/"CUPHEAD-MANAGED-TYPE-INDEX.json").write_text(json.dumps(index),encoding="utf-8")
            report=analyze(root,root/"out")
            self.assertEqual(report["summary"]["resolved_script_bindings"],1)
            self.assertEqual(report["summary"]["duplicate_monoscript_path_ids"],1)
            self.assertEqual(report["script_bindings"][0]["class_name"],"LevelPlayerMotor")
            self.assertEqual(report["summary"]["unresolved_script_components"],1)
            self.assertEqual(report["script_bindings"][0]["gameobject_name"],"Player")
            self.assertEqual(report["managed_class_details"][0]["full_name"],"LevelPlayerMotor")
            self.assertTrue((root/"out"/"CUPHEAD-UNITY-SCRIPT-BINDINGS.csv").is_file())

    def test_file_table_beats_wrong_local_path_id_and_rejects_ambiguous_external(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            scene = "Cuphead_Data/level0"
            def obj(container, serialized, path_id, kind, cls=""):
                return {"container_path": container, "serialized_file": serialized,
                        "path_id": path_id, "type": kind, "typetree": {"m_ClassName": cls}}

            records = [
                obj(scene, "level0", 44, "MonoScript", "WrongLocal"),
                obj("Cuphead_Data/sharedassets0.assets", "sharedassets0.assets", 44,
                    "MonoScript", "LevelPlayerMotor"),
                obj("Cuphead_Data/other/sharedassets0.assets", "sharedassets0.assets", 44,
                    "MonoScript", "WrongOther"),
                obj("bundles/a", "CAB-duplicate", 44, "MonoScript", "WrongArchive"),
                obj("bundles/b", "CAB-duplicate", 12, "GameObject"),
            ]
            (root / "CUPHEAD-UNITY-TYPETREES.jsonl").write_text(
                "\n".join(map(json.dumps, records)), encoding="utf-8")

            def component(path, file_id, external=None):
                return {"container_path": scene, "serialized_file": "level0", "path_id": path,
                        "script_file_id": file_id, "script_path_id": 44,
                        "script_external_path": external}

            graph = {"script_components": [
                component(1, 1, "sharedassets0.assets"),
                component(2, 2, "archive:/CAB-duplicate/CAB-duplicate"),
                component(3, 0),
                component(4, 3),
            ]}
            (root / "CUPHEAD-SCENE-GRAPH.json").write_text(json.dumps(graph), encoding="utf-8")
            report = analyze(root, root / "out")
            bindings = {row["component_path_id"]: row for row in report["script_bindings"]}
            self.assertEqual(bindings[1]["class_name"], "LevelPlayerMotor")
            self.assertEqual(bindings[1]["resolution"], "exact_external")
            self.assertEqual(bindings[3]["class_name"], "WrongLocal")
            self.assertEqual(bindings[3]["resolution"], "exact_local")
            self.assertEqual({row["resolution_status"] for row in report["unresolved_components"]},
                             {"ambiguous_external_file", "missing_external_file"})

if __name__=="__main__":
    unittest.main()
