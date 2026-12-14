import struct
import unittest

from tools.cuphead_builder import cuphead_opening_rdef as r


def fixture(model):
    major = model[0]
    h = 60 if major == 5 else 28
    cb, resource, var = h, h + 24, h + 56
    type_off = var + (40 if major == 5 else 24)
    cb_name = type_off + 16
    member = cb_name + 8
    header = struct.pack("<7I", 1, cb, 1, resource, 0xfffe0000 | major << 8 | model[1], 0, 0)
    buf = struct.pack("<6I", cb_name, 1, var, 48, 0, 0)
    bind = struct.pack("<8I", cb_name, 0, 0, 0, 0, 2, 1, 0)
    variable = struct.pack("<6I", member, 16, 12, 0, type_off, 0)
    return header.ljust(h, b"\0") + buf + bind + variable.ljust(type_off-var, b"\0") + (
        b"\0" * 16 + b"$Global\0Thing\0")


class OpeningRdefTests(unittest.TestCase):
    def test_links_only_live_lanes_to_original_byte_spans(self):
        for model in ((4, 1), (5, 0)):
            shader = dict(reflection=r.parse(fixture(model), model), shader_sha256="x")
            registers = dict(sha256="x", buffers={2: {"extent": [3]}})
            plan = dict(nodes=[("constant", 2, 1, 2), ("constant", 2, 1, 0)])
            routes = r.bind_vertex_buffers(shader, registers, plan)
            self.assertEqual([v["byte_offset"] for v in routes], [16, 24])
            self.assertEqual([v["variable_offset"] for v in routes], [0, 8])
            self.assertEqual(routes[0]["buffer_name"], "$Global")
            self.assertEqual(routes[0]["variable"], "Thing")

    def test_refuses_padding_and_cross_program_binding(self):
        shader = dict(reflection=r.parse(fixture((5, 0)), (5, 0)), shader_sha256="x")
        registers = dict(sha256="x", buffers={2: {"extent": [3]}})
        plan = dict(nodes=[("constant", 2, 1, 3)])
        with self.assertRaisesRegex(ValueError, "^opening_rdef_padding_read$"):
            r.bind_vertex_buffers(shader, registers, plan)
        with self.assertRaisesRegex(ValueError, "^opening_rdef_missing$"):
            r.bind_vertex_buffers(shader, dict(registers, sha256="other"), plan)

    def test_rejects_truncated_and_index_mismatch(self):
        with self.assertRaisesRegex(ValueError, "^opening_rdef_version$"):
            r.parse(fixture((5, 0)), (4, 0))
        with self.assertRaisesRegex(ValueError, "^opening_rdef_name$"):
            r.parse(fixture((4, 0))[:-2], (4, 0))
