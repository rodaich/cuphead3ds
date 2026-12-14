import unittest

from tools.cuphead_builder import cuphead_opening_shader_registers as r


def token(kind, dims=1, components=2):
    return components | kind << 12 | dims << 20


def inst(opcode, *arguments, offset=2, control=0):
    return dict(opcode=opcode, arguments=arguments, offset=offset, control=control, extensions=())


def program(*instructions, model=(5, 0)):
    return dict(instructions=instructions, model=model)


TEXTURE = inst(88, token(7), 3, 0x5555, control=3)
SAMPLER = inst(90, token(6, components=0), 5)
BUFFER = inst(89, token(8, 2), 2, 11)
SAMPLE = inst(69, token(0), 0, token(1), 2, token(7), 3, token(6, components=0), 5, offset=17)


class Registers(unittest.TestCase):
    def test_exact_distinct_register_files_and_sample_pair(self):
        actual = r.shader_registers(program(TEXTURE, SAMPLER, BUFFER, SAMPLE))
        self.assertEqual(actual["textures"][3]["payload"], (0x5555,))
        self.assertEqual(actual["buffers"][2]["extent"], [11])
        row, = actual["samples"]
        self.assertEqual((row["offset"], row["texture"], row["sampler"]), (17, 3, 5))

    def test_immediate_and_relative_indices_preserve_wire_bits(self):
        address = token(0, components=1)
        words = (token(8, 2) | (3 << 25), 1, 0xFFFFFFFF, address, 7)
        row, end = r.operand(words, 0)
        self.assertEqual(end, len(words))
        self.assertEqual(row["indices"][1][1], (0xFFFFFFFF,))
        self.assertEqual(row["indices"][1][2]["indices"], [(0, (7,), None)])
        row, end = r.operand((token(4, 0, 1) | (1 << 31), 1, 0x80000000), 0)
        self.assertEqual((row["extensions"], row["literal"], end), ([1], (0x80000000,), 3))

    def test_unsupported_or_invalid_rows_fail_closed(self):
        for source, reason in [
            (program(TEXTURE, SAMPLE), "undeclared"),
            (program(SAMPLER, SAMPLER), "duplicate"),
            (program(TEXTURE, model=(5, 1)), "model"),
            (program(inst(88, token(6), 3, 0x5555)), "slot"),
            (program(inst(88, token(7), 3)), "declaration"),
            (program(inst(69, token(0), 0)), "extent"),
            (program(inst(90, token(6) | (3 << 22), 5, token(0), 0)), "slot"),
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, "^opening_register_"+reason+"$"):
                r.shader_registers(source)

    def test_no_cross_stage_binding(self):
        one = dict(entry_index=0, shader_sha256="vertex", **program(TEXTURE, SAMPLER))
        two = dict(entry_index=0, shader_sha256="pixel", **program(SAMPLE))
        with self.assertRaisesRegex(ValueError, "^opening_register_undeclared$"):
            r.opening_registers([{"progVertex":[one], "progFragment":[two]}])
