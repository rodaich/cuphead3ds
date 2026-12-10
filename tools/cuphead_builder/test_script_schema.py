from types import SimpleNamespace
import unittest

try:
    from .cuphead_script_schema import ScriptSchemaError, decode_strict, stock_plus_suffix
    from .cuphead_stage_graph import generate_script_payload
except ImportError:
    from cuphead_script_schema import ScriptSchemaError, decode_strict, stock_plus_suffix
    from cuphead_stage_graph import generate_script_payload


class ScriptSchemaTests(unittest.TestCase):
    def test_exact_monoscript_scope(self):
        ptr = {"m_Script": {"m_FileID": 0, "m_PathID": 4}}
        owner = object()
        script = object()
        decoder = SimpleNamespace(decode=lambda obj, data: (obj, data))
        self.assertEqual(generate_script_payload(owner, ptr, {4: "MonoScript"}, [], {4: script},
                                                 None, decoder), (owner, script))
        for kind in ("TextAsset", "MonoBehaviour"):
            with self.assertRaisesRegex(ScriptSchemaError, "monoscript_reference_unverified"):
                generate_script_payload(owner, ptr, {4: kind}, [], {4: script}, None, decoder)
        ptr["m_Script"]["m_FileID"] = 1
        with self.assertRaisesRegex(ScriptSchemaError, "monoscript_reference_unverified"):
            generate_script_payload(owner, ptr, {4: "MonoScript"}, [{}], {4: script}, None, decoder)

    def test_exact_stock_header_and_strict_length(self):
        try:
            from UnityPy.enums import ClassIDType
            from UnityPy.helpers.Tpk import get_typetree_node
            from UnityPy.helpers.TypeTreeNode import TypeTreeNode
            from UnityPy.helpers.TypeTreeHelper import read_typetree, write_typetree
            from UnityPy.helpers.UnityVersion import UnityVersion
            from UnityPy.streams import EndianBinaryReader, EndianBinaryWriter
        except ImportError:
            self.skipTest("UnityPy unavailable")

        stock = get_typetree_node(ClassIDType.MonoBehaviour, UnityVersion.from_str("2017.4.40f1"))
        generated = TypeTreeNode(0, stock.m_Type, stock.m_Name, -1, 1,
                                 [*stock.m_Children, TypeTreeNode(1, "int", "custom", 4, 1, [])])
        seeded = {"m_GameObject": {"m_FileID": 0, "m_PathID": 1}, "m_Enabled": 1,
                  "m_Script": {"m_FileID": 1, "m_PathID": 19}, "m_Name": "", "custom": 123}
        writer = EndianBinaryWriter(endian="<")
        write_typetree(seeded, generated, writer)
        def obj(raw):
            return SimpleNamespace(read_typetree=lambda nodes, check_read:
                                   read_typetree(nodes, EndianBinaryReader(raw, endian="<"),
                                                 byte_size=len(raw), check_read=check_read))
        decoded, keys = decode_strict(obj(writer.bytes), stock, generated)
        self.assertEqual(keys, ["custom"])
        self.assertEqual(decoded, seeded)
        with self.assertRaises((ValueError, TypeError, EOFError)):
            decode_strict(obj(writer.bytes[:-1]), stock, generated)
        with self.assertRaisesRegex(ScriptSchemaError, "missing_or_ambiguous_custom_schema"):
            stock_plus_suffix(stock, stock)
