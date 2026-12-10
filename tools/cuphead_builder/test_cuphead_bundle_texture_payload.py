"""Real synthetic UnityFS binary feeds the strict builder texture path."""
import struct

import tempfile
from pathlib import Path
import unittest

try:
    from . import cuphead_prefab_pica_textures as bridge
    from .cuphead_pica_texture import pack_rgba8
    from .test_cuphead_prefab_pica_textures import fixture
    from .test_stage_atlas import render_pair
except ImportError:
    import cuphead_prefab_pica_textures as bridge
    from cuphead_pica_texture import pack_rgba8
    from test_cuphead_prefab_pica_textures import fixture
    from test_stage_atlas import render_pair


CAB="CAB-private-fixture"
COMPANION=CAB+".resS"
TEXID=("players", CAB, 77, "Texture2D")
TAG="private-atlas-tag"
PAYLOAD=bytes((i*13+7)&255 for i in range(256))
VERSION="2017.4.40f1"


def atlas():
    return {"m_Name":"fixture", "m_Tag":TAG,"m_IsVariant":False,"m_PackedSprites":[],
            "m_PackedSpriteNamesToIndex":[],"m_RenderDataMap":[(render_pair(), {
                "texture":{"m_FileID":0,"m_PathID":77},"alphaTexture":{"m_FileID":0,"m_PathID":0},
                "textureRect":{"x":0.0,"y":0.0,"width":8.0,"height":8.0},
                "textureRectOffset":{"x":0.0,"y":0.0},"atlasRectOffset":{"x":0.0,"y":0.0},
                "uvTransform":{"x":1.0,"y":1.0,"z":0.0,"w":0.0},
                "downscaleMultiplier":1.0,"settingsRaw":0})]}


def serialized(tree):
    from UnityPy.helpers.Tpk import get_typetree_node
    from UnityPy.helpers.TypeTreeHelper import write_typetree
    from UnityPy.helpers.UnityVersion import UnityVersion
    from UnityPy.streams import EndianBinaryWriter
    meta=EndianBinaryWriter(endian="<")
    data=EndianBinaryWriter(endian="<")
    meta.write_string_to_null(VERSION)
    meta.write_int(19)
    meta.write_boolean(False)
    classes=(687078895,28)
    meta.write_int(len(classes))
    for cid in classes:
        meta.write_int(cid)
        meta.write_boolean(False)
        meta.write_short(-1)
        meta.write(bytes(16))
    meta.write_int(len(classes))
    version=UnityVersion.from_str(VERSION)
    for i,(cid,obj,pid) in enumerate(zip(classes,(atlas(),tree),(91,77))):
        data.align_stream(16)
        offset=data.Position
        write_typetree(obj,get_typetree_node(cid,version),data)
        meta.align_stream()
        meta.write_long(pid)
        meta.write_u_int(offset)
        meta.write_u_int(data.Position-offset)
        meta.write_int(i)
    meta.write_int(0)
    meta.write_int(0)
    meta.write_string_to_null("")
    offset=(20+len(meta.bytes)+15)&~15
    return (struct.pack(">4I",len(meta.bytes),offset+len(data.bytes),17,offset)
            + bytes(4) + meta.bytes + bytes(offset-20-len(meta.bytes)) + data.bytes)


def unityfs(members):
    # A v6 UnityFS archive with a single raw block and an exact directory.
    prefix=b"UnityFS\0"+struct.pack(">I",6)+b"5.x.x\0"+VERSION.encode()+b"\0"
    payload=b"".join(raw for _,raw in members)
    directory=bytes(16)+struct.pack(">IIIHI",1,len(payload),len(payload),0,len(members))
    offset=0
    for name,raw in members:
        directory+=struct.pack(">QQI",offset,len(raw),0)+name.encode()+b"\0"
        offset+=len(raw)
    header=struct.pack(">QIII",len(prefix)+20+len(directory)+len(payload),
                       len(directory),len(directory),64)
    return prefix+header+directory+payload


class BundleTextureTests(unittest.TestCase):
    def setUp(self):
        try:
            import UnityPy
        except ImportError:
            self.skipTest("UnityPy unavailable")
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.bundle=self.root/"players"

    def make(self,name=None,resource=COMPANION,offset=7,others=()):
        tree=fixture(PAYLOAD if name is None else b"")
        if name is not None:
            tree["m_CompleteImageSize"]=len(PAYLOAD)
            tree["m_StreamData"]={"offset":offset,"size":len(PAYLOAD),"path":name}
        members=[(CAB,serialized(tree))]
        if resource is not None:
            members.append((resource,b"\xaa"*7+PAYLOAD+b"\xbb"*9))
        self.bundle.write_bytes(unityfs([*members,*others]))
        return bridge.BundleTextureSource(self.root,{TAG})

    def admit(self,source):
        self.assertFalse(source.atlases.index.issues, source.atlases.index.summary()["issue_counts"])
        _,tex,alpha,_=source.texture_row([TAG],render_pair())
        self.assertEqual(tex,TEXID)
        self.assertIsNone(alpha)

    def test_real_bundle_stream_and_inline_have_same_pica_bytes(self):
        for name,origin in ((None,"bundle_inline"),(COMPANION,"bundle_companion"),
                            (f"archive:/{CAB}/{COMPANION}","bundle_companion")):
            with self.subTest(origin=origin):
                source=self.make(name)
                with self.assertRaisesRegex(bridge.PayloadError,"unverified_bundle_texture_lineage"):
                    bridge.prepare_texture(TEXID,None,source)
                self.admit(source)
                provenance,tiled=bridge.prepare_texture(TEXID,None,source)
                self.assertEqual(provenance,origin)
                self.assertEqual(tiled,pack_rgba8(8,8,PAYLOAD))

    def test_oversize_bundle_passes_exact_page_decode_but_not_whole_texture(self):
        w,h=1031,8
        raw=bytes((7,11,19,211))*w*h
        tree=fixture(raw)
        tree.update(m_Width=w,m_Height=h)
        self.bundle.write_bytes(unityfs([(CAB,serialized(tree))]))
        source=bridge.BundleTextureSource(self.root,{TAG})
        self.admit(source)
        with self.assertRaisesRegex(bridge.PayloadError,"unsupported_pica_dimensions"):
            bridge.prepare_texture(TEXID,None,source)
        origin,stream=bridge.prepare_atlas_pages(TEXID,(w,h),None,source)
        rows=list(stream)
        self.assertEqual(origin,"bundle_inline")
        self.assertGreater(len(rows),1)
        self.assertEqual(sum(page.core_rect[2]*page.core_rect[3] for page,_ in rows),w*h)
        for _,texture in rows:
            self.assertEqual(texture.payload,bytes((211,19,11,7))*texture.width*texture.height)
        with self.assertRaisesRegex(bridge.PayloadError,"unverified_atlas_authored_size"):
            bridge.prepare_atlas_pages(TEXID,(w+1,h),None,source)

    def test_bc7_unity_bundle_preserves_rgba_and_only_decodes_base_mip(self):
        # Verified reference Mode-6 BC7 block for solid RGBA (19,47,211,173),
        # independent of the native packing code and generated by etcpak.
        base = bytes.fromhex("c044e27249a7add60100000000000000")
        tail = bytes.fromhex("40000000000000000000000000000000")
        tree = fixture(base*4+tail,fmt=25,mips=2)
        self.bundle.write_bytes(unityfs([(CAB,serialized(tree))]))
        source = bridge.BundleTextureSource(self.root,{TAG})
        self.admit(source)
        formats=[]
        origin,stream=bridge.prepare_atlas_pages(TEXID,(8,8),None,source,
                                                 observe_format=formats.append)
        self.assertEqual((origin,formats),("bundle_inline",[25]))
        rows=list(stream)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][1],pack_rgba8(8,8,bytes((19,47,211,173))*64))
        for raw,msg in ((base*4+b"\x00"*16,"invalid_bc7_block_mode"),
                        (base*4+tail[1:],"unverified_texture_byte_span")):
            self.bundle.write_bytes(unityfs([(CAB,serialized(fixture(raw,fmt=25,mips=2)))]))
            source = bridge.BundleTextureSource(self.root,{TAG})
            self.admit(source)
            with self.assertRaisesRegex(bridge.PayloadError,msg):
                bridge.prepare_atlas_pages(TEXID,(8,8),None,source)

    def test_bc7_random_access_windows_match_full_atlas_with_npot_and_unaligned_edges(self):
        from unittest.mock import patch
        from UnityPy.export import Texture2DConverter as converter
        from UnityPy.helpers.UnityVersion import UnityVersion

        w,h=1031,13
        blocks = tuple(bytes.fromhex(x) for x in (
            "c044e27249a7add60100000000000000", "c074da661308e6f30100000000000000",
            "c0c76336db6cdcee0100000000000000", "c04c0600b85c4ca60100000000000000"))
        encoded=b"".join(blocks[(i//258+i)%len(blocks)] for i in range(258*4))
        tree=fixture(encoded,fmt=25)
        tree.update(m_Width=w,m_Height=h)
        self.bundle.write_bytes(unityfs([(CAB,serialized(tree))]))
        source=bridge.BundleTextureSource(self.root,{TAG})
        self.admit(source)
        ref=converter.parse_image_data(encoded,w,h,25,UnityVersion.from_str(VERSION),19,flip=False)
        expected=list(bridge.pages.tiles(w,h,ref.tobytes()))
        reader=bridge.open_bc7_atlas_page_source(TEXID,(w,h),None,source)
        self.assertEqual(reader.stored_bytes,len(encoded))
        self.assertEqual(reader.page_count,len(expected))
        self.assertGreater(reader.page_count,1)
        self.assertTrue(any(page.source_rect[0]%4 for page,_ in expected))
        with patch.object(converter,"parse_image_data",wraps=converter.parse_image_data) as decode:
            for ordinal in reversed(range(reader.page_count)):
                self.assertEqual(reader.read(ordinal),expected[ordinal])
            for call in decode.call_args_list:
                self.assertLess(len(call.args[0]),len(encoded))
                self.assertNotEqual(call.args[1:3],(w,h))
            origin,stream=bridge.prepare_atlas_pages(TEXID,(w,h),None,source)
            self.assertEqual((origin,list(stream)),("bundle_inline",expected))
        for ordinal in (-1,False,reader.page_count):
            with self.assertRaisesRegex(bridge.PayloadError,"invalid_atlas_page_ordinal"):
                reader.read(ordinal)

    def test_unsupported_format_id_reported_without_attempting_payload_decode(self):
        self.bundle.write_bytes(unityfs([(CAB,serialized(fixture(b"",fmt=29)))]))
        source=bridge.BundleTextureSource(self.root,{TAG})
        self.admit(source)
        formats=[]
        with self.assertRaisesRegex(bridge.PayloadError,"unsupported_unity_texture_format"):
            bridge.prepare_atlas_pages(TEXID,(8,8),None,source,observe_format=formats.append)
        self.assertEqual(formats,[29])

    def test_other_resource_alias_and_oob_refuse(self):
        wrong=f"archive:/CAB-another/{COMPANION}"
        for name in (wrong,COMPANION.upper(),"../"+COMPANION,"archive:/"+COMPANION):
            source=self.make(name)
            self.admit(source)
            with self.assertRaisesRegex(bridge.PayloadError,"unverified_bundle_stream_namespace"):
                bridge.prepare_texture(TEXID,None,source)
        source=self.make(COMPANION,offset=18)
        self.admit(source)
        with self.assertRaisesRegex(bridge.PayloadError,"unverified_texture_byte_span"):
            bridge.prepare_texture(TEXID,None,source)

    def test_container_duplicates_and_replacement_fail_closed(self):
        source=self.make(COMPANION,others=((COMPANION.upper(),b"extra"),))
        with self.assertRaisesRegex(ValueError,"incomplete"):
            source.texture_row([TAG],render_pair())
        source=self.make(COMPANION)
        self.admit(source)
        self.bundle.write_bytes(self.bundle.read_bytes()+b"x")
        with self.assertRaisesRegex(bridge.PayloadError,"unverified_bundle_lineage"):
            bridge.prepare_texture(TEXID,None,source)
