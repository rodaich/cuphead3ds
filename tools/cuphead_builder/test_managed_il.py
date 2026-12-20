import unittest

from tools.cuphead_builder.cuphead_full_audit import extract_method_il


class FakePE:
    def __init__(self, data):
        self.data = data

    def get_data(self, rva, size):
        return self.data[rva:rva + size]


class ManagedILTests(unittest.TestCase):
    def test_tiny_method_header(self):
        code = bytes([0x2A, 0x2B, 0x2C])
        image = bytes([0]) + bytes([(len(code) << 2) | 0x02]) + code
        result = extract_method_il(FakePE(image), 1)
        self.assertEqual(result["header"], "tiny")
        self.assertEqual(result["code_size"], 3)
        self.assertEqual(result["max_stack"], 8)
        self.assertEqual(result["il_hex"], code.hex())

    def test_fat_method_header(self):
        code = bytes([0x16, 0x2A])
        header = (
            (0x3003).to_bytes(2, "little")
            + (4).to_bytes(2, "little")
            + len(code).to_bytes(4, "little")
            + (0x11000001).to_bytes(4, "little")
        )
        result = extract_method_il(FakePE(bytes([0]) + header + code), 1)
        self.assertEqual(result["header"], "fat")
        self.assertEqual(result["code_size"], 2)
        self.assertEqual(result["max_stack"], 4)
        self.assertEqual(result["local_signature_token"], 0x11000001)
        self.assertEqual(result["il_hex"], code.hex())

    def test_abstract_method_has_no_body(self):
        self.assertIsNone(extract_method_il(FakePE(b""), 0))


if __name__ == "__main__":
    unittest.main()
