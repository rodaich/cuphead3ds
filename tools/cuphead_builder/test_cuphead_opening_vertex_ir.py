import unittest

from tools.cuphead_builder import cuphead_opening_vertex_ir as v


def inst(opcode, *arguments, control=0):
    return dict(opcode=opcode, arguments=arguments, control=control, extensions=())


def reg(kind, shape, dim=1):
    return (kind << 12) | shape | (dim << 20)


def dest(kind, bits=15):
    return reg(kind, 2 | (bits << 4))


def src(kind, bits=0xe4, dim=1):
    return reg(kind, 6 | (bits << 4), dim)


def program(*body):
    return dict(kind=1, model=(4, 0), instructions=body)


class OpeningVertexIR(unittest.TestCase):
    def test_public_opcode_summary_has_no_order_counts_or_operands(self):
        self.assertEqual(v.unknown_opcodes(program(inst(58, 6789), inst(14),
                                                  inst(58, 9876), inst(62))), (14, 58))

    def test_reads_old_temp_and_only_written_output_lanes(self):
        p = program(inst(95, dest(1), 0), inst(103, dest(2, 3), 1, 1),
                    inst(104, 1), inst(54, dest(0), 0, src(1), 0),
                    inst(54, dest(0, 3), 0, src(0, 0xe1), 0),
                    inst(54, dest(2, 3), 1, src(0), 0), inst(62))
        plan = v.lower_vertex(p)
        self.assertEqual(plan["outputs"][1]["semantic"], (1,))
        self.assertEqual(v.evaluate(plan, {0: [10, 20, 30, 40]}, {}), {1: {0: 20.0, 1: 10.0}})

    def test_dot_constant_and_saturate(self):
        p = program(inst(95, dest(1), 0), inst(101, dest(2, 1), 0),
                    inst(89, reg(8, 0, 2), 0, 1),
                    inst(17, dest(2, 1), 0, src(1), 0, src(8, dim=2), 0, 0, control=4), inst(62))
        plan = v.lower_vertex(p)
        self.assertEqual(v.evaluate(plan, {0: [1, 2, 3, 4]}, {0: [[0.5, 0, 0, 0]]}), {0: {0: 0.5}})
        self.assertEqual(v.evaluate(plan, {0: [1, 2, 3, 4]}, {0: [[5, 0, 0, 0]]}), {0: {0: 1.0}})
        self.assertIn(0, v.reference_fixture(plan))

    def test_refuses_partial_output_unsupported_op_and_unwritten_temp(self):
        for suffix, instructions in [
            ("output", [inst(54, dest(2, 1), 0, src(1), 0), inst(62)]),
            ("opcode", [inst(14), inst(62)]),
            ("source_register", [inst(54, dest(2), 0, src(0), 0), inst(62)]),
        ]:
            with self.subTest(suffix=suffix), self.assertRaisesRegex(ValueError, "^opening_vertex_"+suffix+"$"):
                v.lower_vertex(program(inst(95, dest(1), 0), inst(101, dest(2), 0), *instructions))
