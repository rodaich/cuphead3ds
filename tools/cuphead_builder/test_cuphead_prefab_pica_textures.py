"""Synthetic Unity 2017 bytes through strict Texture2D reading to GPU_RGBA8."""
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
import unittest

try:
    from . import cuphead_prefab_pica_textures as bridge
    from .cuphead_pica_texture import pack_rgba8
except ImportError:
    import cuphead_prefab_pica_textures as bridge
    from cuphead_pica_texture import pack_rgba8


NAME = "sharedassets6.assets"
ID = (NAME, -156, "Texture2D")


def fixture(raw, fmt=4, mips=1):
    return {"m_Name":"never-print-authored-name","m_ForcedFallbackFormat":0,"m_DownscaleFallback":False,
            "m_Width":8,"m_Height":8,"m_CompleteImageSize":len(raw),"m_TextureFormat":fmt,
            "m_MipCount":mips,"m_IsReadable":True,"m_ImageCount":1,"m_TextureDimension":2,
            "m_TextureSettings":{"m_FilterMode":0,"m_Aniso":1,"m_MipBias":0.0,
                                  "m_WrapU":0,"m_WrapV":0,"m_WrapW":0},
            "m_LightmapFormat":0,"m_ColorSpace":0,"image data":raw,
            "m_StreamData":{"offset":0,"size":0,"path":""}}


class PrefabPicaTextureTests(unittest.TestCase):
    def setUp(self):
        try:
            from UnityPy.helpers import TypeTreeHelper
            from UnityPy.helpers.Tpk import get_typetree_node
            from UnityPy.helpers.UnityVersion import UnityVersion
            from UnityPy.streams import EndianBinaryReader, EndianBinaryWriter
        except ImportError:
            self.skipTest("UnityPy not installed")
        self.version = UnityVersion.from_str("2017.4.40f1")
        self.node = get_typetree_node(28,self.version)
        self.tree_helper = TypeTreeHelper
        self.reader = EndianBinaryReader
        self.writer = EndianBinaryWriter
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / NAME
        self.source.touch()

    def resolver(self, data, trailing=b"", platform=19):
        writer = self.writer(endian="<")
        self.tree_helper.write_typetree(data,self.node,writer)
        raw = writer.bytes + trailing

        def parse_as_dict(*, check_read):
            self.assertIs(check_read, True)
            return self.tree_helper.read_typetree(self.node, self.reader(raw, endian="<"),
                                                  as_dict=True, byte_size=len(raw), check_read=check_read)
        serialized = NS(name=NAME,externals=[])
        obj = NS(path_id=ID[1],type=NS(name="Texture2D"),assets_file=serialized,
                 parse_as_dict=parse_as_dict,version=self.version,platform=platform)
        env = NS(file=serialized,objects=[obj])
        return bridge.LocalExternalResolver(self.root,lambda _:env)

    def test_inline_exact_rgba_no_vertical_flip_and_strict_full_read(self):
        base = bytes((i*17+7)&255 for i in range(256))
        tree = fixture(base+bytes(64),mips=2)
        origin, gpu = bridge.prepare_texture(ID,self.resolver(tree))
        self.assertEqual(origin,"inline")
        self.assertEqual(gpu,pack_rgba8(8,8,base))
        with self.assertRaisesRegex(bridge.PayloadError,"unverified_texture_identity"):
            bridge.prepare_texture(ID,self.resolver(tree,trailing=b"\x12"))
        with self.assertRaisesRegex(bridge.PayloadError,"unverified_unity_platform"):
            bridge.prepare_texture(ID,self.resolver(tree,platform=38))

    def test_dxt5_preserves_rgb_and_explicit_alpha(self):
        # Four standard BC3/DXT5 blocks: alpha index 0, color index 0,
        # opaque-red RGB565 endpoint and an authored alpha byte of 17.
        block = bytes((17,2)) + bytes(6) + bytes.fromhex("00f8e007") + bytes(4)
        origin, out = bridge.prepare_texture(ID,self.resolver(fixture(block*4,fmt=12)))
        self.assertEqual(origin,"inline")
        self.assertEqual(out.payload,bytes((17,0,0,255))*64)

    def test_companion_in_root_bound_and_exact_case_only(self):
        tree = fixture(b"")
        filename = NAME + ".resS"
        base = bytes((250-i)&255 for i in range(256))
        tree["m_CompleteImageSize"] = len(base)
        tree["m_StreamData"] = {"offset":9,"size":len(base),"path":filename}
        (self.root / filename).write_bytes(b"header..." + base + b"tail")
        origin, out = bridge.prepare_texture(ID,self.resolver(tree))
        self.assertEqual(origin,"companion")
        self.assertEqual(out,pack_rgba8(8,8,base))
        for invalid in ("../"+filename, filename.upper(), "archive:/a/"+filename,
                        "another.resS", str(self.root / filename)):
            with self.subTest(path=invalid):
                bad = deepcopy(tree)
                bad["m_StreamData"]["path"] = invalid
                with self.assertRaisesRegex(bridge.PayloadError,"unverified_stream_namespace"):
                    bridge.prepare_texture(ID,self.resolver(bad))
        tree["m_StreamData"]["offset"] = 1000
        with self.assertRaisesRegex(bridge.PayloadError,"unverified_texture_byte_span"):
            bridge.prepare_texture(ID,self.resolver(tree))

    def test_reports_deduplicated_fixed_counts_and_no_paths_or_bytes(self):
        raw = bytes((1,2,3,4))*64
        fake_bundle = ("bundle", "cab", 22, "Texture2D")
        rows = [
            ("resolved",{"texture":ID,"alpha_texture":None},True,
             (("resolved",{"textures":{"private-property":{"texture":ID}}}),)),
            ("resolved",{"texture":fake_bundle,"alpha_texture":ID},True,()),
        ]
        facts = bridge.inspect(rows,self.resolver(fixture(raw)))
        self.assertEqual(facts["distinct_resolved_textures"],2)
        self.assertEqual(facts["payload_result_counts"],
                         {"packed_inline":1,"unsupported_bundle_texture_payload":1})
        self.assertEqual(facts["packed_base_level_bytes"],256)
        self.assertNotIn("private-property",repr(facts))
        self.assertNotIn(NAME,repr(facts))
        self.assertNotIn("never-print-authored-name",repr(facts))
        self.assertFalse(facts["covers_native_uv"])
        self.assertFalse(facts["covers_runtime_rendering"])
