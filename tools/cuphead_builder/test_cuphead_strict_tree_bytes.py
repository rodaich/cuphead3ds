"""Independently bounded release typetree decoding against authored Unity bytes."""
import struct
from types import SimpleNamespace
import unittest

try:
    from .cuphead_strict_tree_bytes import ALIGN, TreeBytesError, exact_tree_bytes
    from .cuphead_script_schema import ScriptSchemaError, decode_strict, linked_dialoguer_decode
except ImportError:
    from cuphead_strict_tree_bytes import ALIGN, TreeBytesError, exact_tree_bytes
    from cuphead_script_schema import ScriptSchemaError, decode_strict, linked_dialoguer_decode


def node(name,typ,*children,align=False):
    return SimpleNamespace(m_Name=name,m_Type=typ,m_Children=children,m_MetaFlag=ALIGN if align else 0)


def vector(name,item):
    return node(name,"vector",node("Array","Array",node("size","int"),item))


class StrictTreeBytesTests(unittest.TestCase):
    def test_bounded_nested_arrays_and_alignment(self):
        typ=node("Base","Root",
            vector("bits",node("data","bool",align=True)),
            vector("dialogues",node("data","Dialogue",node("name","string"),node("id","int"))))
        data=(struct.pack("<i",3)+bytes((1,0,1,0))+struct.pack("<i",2)+
              struct.pack("<i",1)+b"A\0\0\0"+struct.pack("<i",9)+struct.pack("<ii",0,11))
        self.assertEqual(exact_tree_bytes(typ,data,"<"),{"bits":[True,False,True],"dialogues":[
            {"name":"A","id":9},{"name":"","id":11}]})
        for raw,label in (
            (data[:-1],"stock_scalar_underrun"),(data+b"\0","trailing_bytes"),(struct.pack("<i",0x7fffffff)+data[4:],"budget"),
            (data[:4]+b"\x03"+data[5:],"boolean"),(data[:16]+b"\xff"+data[17:],"text"),
        ):
            with self.subTest(label=label),self.assertRaisesRegex(TreeBytesError,f"payload_local_{label}_unverified"):
                exact_tree_bytes(typ,raw,"<")
        with self.assertRaisesRegex(TreeBytesError,"schema"):
            exact_tree_bytes(node("Base","Base",node("bad","ReferencedObject",node("id","int"))),b"1234","<")

    def test_fixed_bounds_labels_identify_serialization_group_not_bytes(self):
        tree=node("Base","Root",node("data","ScriptData",
            vector("dialogues",node("data","Dialogue",
                vector("phases",node("data","Phase",node("unused_private_name","string")))))))
        prefix=struct.pack("<ii",1,1)
        for raw,label in (
            (prefix+struct.pack("<i",-1),"phases_negative_text_length"),
            (prefix+struct.pack("<i",5)+b"A","phases_text_underrun"),
            (prefix+struct.pack("<i",1)+b"A","phases_pad_underrun"),
            (struct.pack("<ii",1,-1),"phases_negative_vector_length"),
            (struct.pack("<ii",2,0)[:6],"phases_scalar_underrun"),
            (struct.pack("<i",9)+b"A","dialogues_vector_extent"),
        ):
            with self.subTest(label=label),self.assertRaises(TreeBytesError) as got:
                exact_tree_bytes(tree,raw,"<")
            self.assertEqual(str(got.exception),f"payload_local_{label}_unverified")

    def test_linked_dialoguer_generator_fallback_can_only_agree_on_complete_parse(self):
        invalid="payload_local_phases_text_underrun_unverified"
        value=({"data":{"dialogues":[{"id":3}]}},["data"])
        def fail(label):
            def run():
                raise ScriptSchemaError(label)
            return run
        self.assertIs(linked_dialoguer_decode(lambda:value,
            (lambda:self.fail("an exact primary must short-circuit"),)),value)
        self.assertIs(linked_dialoguer_decode(fail(invalid),
            (fail("generator_construct_unverified"),lambda:value)),value)
        self.assertIs(linked_dialoguer_decode(fail(invalid),(lambda:value,lambda:value)),value)
        with self.assertRaisesRegex(ScriptSchemaError,"^dialoguer_backend_disagreement_unverified$"):
            linked_dialoguer_decode(fail(invalid),(lambda:value,lambda:({"data":{}},["data"])))
        with self.assertRaisesRegex(ScriptSchemaError,"^"+invalid+"$"):
            linked_dialoguer_decode(fail(invalid),(fail(invalid),fail("generator_lookup_unverified")))
        with self.assertRaisesRegex(ScriptSchemaError,"^generated_payload_mismatch$"):
            linked_dialoguer_decode(fail("generated_payload_mismatch"),(lambda:value,))

    def test_linked_path_preserves_stock_header_when_boost_reports_an_error(self):
        try:
            from UnityPy.enums import ClassIDType
            from UnityPy.helpers.Tpk import get_typetree_node
            from UnityPy.helpers.TypeTreeNode import TypeTreeNode
            from UnityPy.helpers.TypeTreeHelper import read_typetree, write_typetree
            from UnityPy.helpers.UnityVersion import UnityVersion
            from UnityPy.streams import EndianBinaryReader, EndianBinaryWriter
        except ImportError:
            self.skipTest("UnityPy unavailable")
        stock=get_typetree_node(ClassIDType.MonoBehaviour,UnityVersion.from_str("2017.4.40f1"))
        suffix=TypeTreeNode(1,"ScriptData","data",-1,1,
            [TypeTreeNode(2,"string","title",-1,1,[]),TypeTreeNode(2,"SInt32","count",4,1,[])])
        generated=TypeTreeNode(0,stock.m_Type,stock.m_Name,-1,1,[*stock.m_Children,suffix])
        value={"m_GameObject":{"m_FileID":0,"m_PathID":0},"m_Script":{"m_FileID":1,"m_PathID":12},
               "m_Enabled":1,"m_Name":"","data":{"title":"ação","count":12}}
        writer=EndianBinaryWriter(endian="<")
        write_typetree(value,generated,writer)
        class Object:
            byte_size=len(writer.bytes)
            byte_start=0
            reader=SimpleNamespace(endian="<")

            def get_raw_data(self):
                return writer.bytes

            def read_typetree(self,nodes,check_read):
                if check_read:
                    raise RuntimeError("private raw payload omitted by the public label")
                return read_typetree(nodes,EndianBinaryReader(writer.bytes,endian="<"),byte_size=self.byte_size,
                                     check_read=False)

        obj=Object()
        decoded,keys=decode_strict(obj,stock,generated,linked_dialoguer=True)
        self.assertEqual((decoded,keys),(value,["data"]))
        with self.assertRaisesRegex(ScriptSchemaError,"^payload_decode_unverified$"):
            decode_strict(obj,stock,generated)
        obj.byte_start=1
        with self.assertRaisesRegex(ScriptSchemaError,"^payload_local_input_unverified$"):
            decode_strict(obj,stock,generated,linked_dialoguer=True)
