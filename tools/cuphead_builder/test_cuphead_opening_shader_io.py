import struct
import unittest

from tools.cuphead_builder import cuphead_opening_shader_io as io


def wire(*rows):
    data = struct.pack("<II", len(rows), 8)
    strings = b""
    for name, index, system, kind, slot, mask, use in rows:
        data += struct.pack("<6I", 8 + len(rows) * 24 + len(strings), index, system, kind, slot, mask | use << 8)
        strings += name.encode("ascii") + b"\0"
    return data + strings


def stage(inputs, outputs, sha):
    return dict(shader_sha256=sha, signatures=io.shader_signatures({b"ISGN": inputs, b"OSGN": outputs}))


class SignatureTests(unittest.TestCase):
    def test_link_semantics_with_different_registers_and_position(self):
        vs = stage(wire(), wire(("TEXCOORD", 1, 0, 3, 0, 3, 0),
                               ("SV_Position", 0, 1, 3, 2, 15, 0)), "vs")
        ps = stage(wire(("texcoord", 1, 0, 3, 3, 3, 1),
                        ("SV_POSITION", 0, 1, 3, 4, 15, 3),
                        ("UNUSED", 0, 0, 3, 5, 1, 0)), wire(), "ps")
        result = io.link_pass(vs, ps)
        self.assertEqual(len(result["links"]), 2)
        a, b = result["links"]
        self.assertEqual((a["vertex_register"], a["pixel_register"], a["mask"]), (0, 3, 1))
        self.assertFalse(a["rasterized"])
        self.assertTrue(b["rasterized"])
        self.assertEqual(result["pixel_sha256"], "ps")

    def test_reject_never_written_lane_kind_mismatch_and_bad_format(self):
        vs = stage(wire(), wire(("TEXCOORD", 0, 0, 3, 0, 3, 2)), "vs")
        for kind, use in [(3, 2), (1, 1)]:
            ps = stage(wire(("TEXCOORD", 0, 0, kind, 0, 3, use)), wire(), "ps")
            with self.assertRaisesRegex(ValueError, "^opening_shader_io_link$"):
                io.link_pass(vs, ps)
        with self.assertRaisesRegex(ValueError, "^opening_shader_io_format$"):
            io.shader_signatures({b"ISG1": wire(), b"OSGN": wire()})

    def test_refuse_table_name_pointer_and_overlapping_lanes(self):
        raw = bytearray(wire(("POSITION", 0, 0, 3, 1, 3, 3)))
        struct.pack_into("<I", raw, 8, 12)
        with self.assertRaisesRegex(ValueError, "^opening_shader_io_name$"):
            io.signature(bytes(raw), b"ISGN")
        with self.assertRaisesRegex(ValueError, "^opening_shader_io_slot$"):
            io.signature(wire(("A", 0, 0, 3, 1, 3, 1), ("B", 0, 0, 3, 1, 2, 2)), b"ISGN")
