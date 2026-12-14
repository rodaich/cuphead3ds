import os
import unittest

from tools.cuphead_builder import cuphead_opening_pica_vertex as p


def fixture():
    nodes = [("input", 0, 0), ("input", 1, 1), ("literal", 0), ("literal", 0x3f800000),
             ("lt", 0, 2), ("movc", 4, 1, 3), ("constant", 2, 8, 3), ("dp2", 0, 1, 6, 5)]
    plan = dict(nodes=nodes, outputs={4: dict(lanes=dict(enumerate((7, 1, 2, 3)))),
                                     5: dict(lanes={0: 5, 1: 1})})
    stage = dict(shader_sha256="test", signatures=dict(outputs=[
        dict(name="SV_POSITION", index=0, system=1, used=15, kind=3, register=4)]))
    links = dict(vertex_sha256="test", links=[dict(semantic=("TEXCOORD",0), rasterized=False,
                     component_type=3, mask=3, vertex_register=5)])
    return plan, stage, links


class OpeningPicaVertexTests(unittest.TestCase):
    def test_keeps_constants_and_authenticated_output_map(self):
        asm, constants = p.emit_vertex(*fixture())
        self.assertEqual(constants, [(2, 8)])
        self.assertIn(".out - position o0.xyzw", asm)
        self.assertIn(".out - texcoord0 o1.xy", asm)
        self.assertIn("ifc cmp.x", asm)

    def test_clip_depth_uses_homogeneous_w_at_position_output_only(self):
        plan, stage, links = fixture()
        plan["nodes"].extend([("input", 0, 2), ("input", 0, 3)])
        plan["outputs"][4]["lanes"].update({2: 8, 3: 9})
        plan["outputs"][5]["lanes"][0] = 8
        asm, _ = p.emit_vertex(plan, stage, links)
        self.assertIn("mov r15.x, -v0.wwww\n    add o0.z, v0.zzzz, r15.xxxx", asm)
        self.assertIn("mov o0.w, v0.wwww", asm)
        self.assertIn("mov o1.x, v0.zzzz", asm)
        self.assertEqual(sum(" o0.z," in line for line in asm.splitlines()), 1)
        if os.environ.get("CUPHEAD_PICASSO"):
            self.assertEqual(p.assemble(asm, os.environ["CUPHEAD_PICASSO"])[:4], b"DVLB")

    def test_rejects_unproven_raw_predicate_and_identity(self):
        plan, stage, links = fixture()
        plan["nodes"][5] = ("movc", 0, 1, 3)
        with self.assertRaisesRegex(ValueError, "^opening_pica_predicate$"):
            p.emit_vertex(plan, stage, links)
        links["vertex_sha256"] = "different"
        with self.assertRaisesRegex(ValueError, "^opening_pica_signature$"):
            p.emit_vertex(plan, stage, links)

    @unittest.skipUnless(os.environ.get("CUPHEAD_PICASSO"), "Picasso assembler unavailable")
    def test_real_picasso_serializes_dvlb(self):
        asm, _ = p.emit_vertex(*fixture())
        raw = p.assemble(asm, os.environ["CUPHEAD_PICASSO"])
        self.assertEqual(raw[:4], b"DVLB")
