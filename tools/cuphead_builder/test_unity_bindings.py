import json
import pathlib
import tempfile
import unittest
from cuphead_unity_bindings import analyze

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

if __name__=="__main__":
    unittest.main()
