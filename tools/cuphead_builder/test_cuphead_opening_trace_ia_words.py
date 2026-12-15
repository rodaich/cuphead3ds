import struct
import unittest

from tools.cuphead_builder.cuphead_opening_trace_ia_words import decode_ia


class OpeningInputWordsTests(unittest.TestCase):
    def fixture(self):
        ia={"topology":"triangle_strip","count":4,"vertex_streams":[[0,1,1,20,0,80]],
            "layout_elements":[["Position",0,"DXGI_FORMAT_R32G32B32_FLOAT",0,0],
                               ["TexCoord",0,"DXGI_FORMAT_R32G32_FLOAT",0,0xffffffff]]}
        geometry={"source_vertex_indices":[0,1,2,3],"draw_indices":[0,1,2,3],
                  "streams":[{"slot":0,"rows":[struct.pack("<5I",0x80000000,i,0x7fc00041,0x3f000000,i+10).hex()
                                               for i in range(4)]}]}
        sig=[{"name":"POSITION","index":0,"system":0,"kind":3,"register":0,"mask":15,"used":9},
             {"name":"TEXCOORD","index":0,"system":0,"kind":3,"register":1,"mask":3,"used":3}]
        return ia,geometry,sig

    def test_binary32_bits_and_append_are_preserved_and_strip_winding_is_exact(self):
        ia,geometry,sig=self.fixture()
        got=decode_ia(ia,geometry,sig)
        self.assertEqual(got["lanes"],[(0,0),(0,3),(1,0),(1,1)])
        self.assertEqual(got["triangle_indices"],[0,1,2,2,1,3])
        self.assertEqual(got["vertex_words"][3],[0x80000000,0x3f800000,0x3f000000,13])

    def test_refuses_missing_stream_wrong_semantic_and_packed_signature(self):
        ia,geometry,sig=self.fixture()
        sig[1]["name"]="NORMAL"
        with self.assertRaises(ValueError):
            decode_ia(ia,geometry,sig)
        ia,geometry,sig=self.fixture()
        sig[1]["mask"]=6
        with self.assertRaises(ValueError):
            decode_ia(ia,geometry,sig)
        ia,geometry,sig=self.fixture()
        geometry["streams"][0]["rows"][0]="00000000"
        with self.assertRaises(ValueError):
            decode_ia(ia,geometry,sig)

    def test_normalized_and_half_formats_use_float32_conversion(self):
        from tools.cuphead_builder.cuphead_opening_trace_ia_words import fetch_word
        self.assertEqual(fetch_word(b"\xff",0,1,"unorm"),0x3f800000)
        self.assertEqual(fetch_word(b"\x80",0,1,"snorm"),0xbf800000)
        self.assertEqual(fetch_word(b"\x00\x80",0,2,"half"),0x80000000)
        self.assertEqual(fetch_word(b"\x00\x38",0,2,"half"),0x3f000000)
        with self.assertRaises(ValueError):
            fetch_word(b"\x00\x7e",0,2,"half")
