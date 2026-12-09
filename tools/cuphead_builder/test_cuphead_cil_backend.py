import json, pathlib, tempfile, unittest
try:
    from .cuphead_cil_backend import analyze, is_simple_accessor
except ImportError:
    from cuphead_cil_backend import analyze, is_simple_accessor

class CilBackendProfileTests(unittest.TestCase):
    def test_field_getter_recognized(self):
        m={"name":"get_Value","instructions":[{"opcode":"ldarg.0"},{"opcode":"ldfld"},{"opcode":"ret"}]}
        self.assertEqual(is_simple_accessor(m),"field_getter")
    def test_field_setter_recognized(self):
        m={"name":"set_Value","instructions":[{"opcode":"ldarg.0"},{"opcode":"ldarg.1"},{"opcode":"stfld"},{"opcode":"ret"}]}
        self.assertEqual(is_simple_accessor(m),"field_setter")
    def test_report_counts_decoded_game_instructions_and_calls(self):
        rows=[
          {"assembly":"Assembly-CSharp.dll","type":"Player","name":"Update","body_status":"decoded","instructions":[
            {"opcode":"ldarg.0"},{"opcode":"callvirt","operand":{"symbol":"UnityEngine.Transform::get_position"}},{"opcode":"ret"}]},
          {"assembly":"UnityEngine.CoreModule.dll","type":"Transform","name":"get_position","body_status":"no_body","instructions":[]}
        ]
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/"methods.jsonl"
            p.write_text("\n".join(json.dumps(x) for x in rows),encoding="utf-8")
            r=analyze(p)
        self.assertEqual(r["source"]["method_records"],2)
        self.assertEqual(r["source"]["game_assembly_decoded"],1)
        self.assertEqual(r["instruction_count"],3)
        self.assertEqual(r["top_call_targets"][0],["UnityEngine.Transform::get_position",1])

if __name__=="__main__": unittest.main()
