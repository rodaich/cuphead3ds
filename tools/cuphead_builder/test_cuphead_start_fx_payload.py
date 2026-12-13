from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj
import unittest

from tools.cuphead_builder.cuphead_start_fx_order import key
from tools.cuphead_builder.cuphead_start_fx_payload import prepare_payload


class OpeningMipArchiveTests(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        route="tex_screen_fx"
        self.bundle=self.root/"Cuphead_Data"/"StreamingAssets"/"AssetBundles"/route
        self.bundle.parent.mkdir(parents=True)
        self.bundle.write_bytes(b"bounded test input")
        self.out=self.root/"private.bin"
        self.order=(("CAB-fixture",-2),("CAB-fixture",7))
        self.encoded=[b"B"*320,b"A"*320]
        self.source={"bundle_route":route,"bundle_sha":sha256(self.bundle.read_bytes()).hexdigest(),
                     "textures":[(*key(name,8,8,2),cab,pid)
                                 for name,(cab,pid) in reversed(list(zip("BA",self.order)))]}
        m=self.member=Obj(objects={})
        for (_,pid),raw in zip(self.order,self.encoded):
            companion=pid<0
            tree=dict(m_Width=8,m_Height=8,m_MipCount=2,m_TextureDimension=2,m_TextureFormat=4,
                      m_ImageCount=1,m_CompleteImageSize=320,
                      m_StreamData=dict(offset=91,size=320,path="CAB-fixture.resS") if companion
                      else dict(offset=0,size=0,path=""),image_data=b"" if companion else raw)
            obj=Obj(assets_file=m,path_id=pid,type=Obj(name="Texture2D"),platform=5,
                    version=Obj(major=2017),tree=tree,read_typetree=lambda *,check_read,t=tree:t if check_read else None)
            m.objects[pid]=obj

    def load(self,path,stamp,visit):
        self.assertEqual(path,self.bundle)
        self.assertEqual(stamp[2],len(self.bundle.read_bytes()))
        def companion(cab,name,off,n):
            self.assertEqual((cab,name,off,n),("CAB-fixture","CAB-fixture.resS",91,320))
            return self.encoded[0]
        return visit({"CAB-fixture":self.member},companion)

    def prepare(self,loader=None):
        return prepare_payload(self.root,self.source,self.order,self.out,loader=loader or self.load)

    def test_observed_order_including_original_mip_tails(self):
        catalog=self.prepare()
        self.assertEqual(self.out.read_bytes(),b"".join(self.encoded))
        self.assertEqual(catalog["bytes"],640)
        self.assertEqual(catalog["bundle_sha256"],self.source["bundle_sha"])
        self.assertEqual(catalog["rows"],[dict(offset=i*320,bytes=320,base_bytes=256,format=4,
                                              sha256=sha256(raw).hexdigest())
                                          for i,raw in enumerate(self.encoded)])
        with self.assertRaises(FileExistsError):
            self.prepare()
        self.assertEqual(self.out.read_bytes(),b"".join(self.encoded))

    def test_reject_authored_shape_or_exact_path_drift_without_partial_archive(self):
        second=self.member.objects[7]
        for field,wrong in (("m_MipCount",1),("m_Width",16),("m_CompleteImageSize",319),
                            ("m_TextureFormat",255)):
            old=second.tree[field]
            second.tree[field]=wrong
            with self.assertRaises(ValueError):
                self.prepare()
            self.assertFalse(self.out.exists())
            second.tree[field]=old
        second.assets_file=Obj()
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse(self.out.exists())

    def test_reject_unobserved_texture_or_source_replacement(self):
        self.member.objects[123]=Obj(type=Obj(name="Texture2D"))
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse(self.out.exists())
        del self.member.objects[123]
        def swapping(path,stamp,visit):
            self.load(path,stamp,visit)
            path.write_bytes(b"unrelated input")
        with self.assertRaises(ValueError):
            self.prepare(swapping)
        self.assertFalse(self.out.exists())
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse(self.out.exists())

    def test_refuses_route_escape(self):
        self.source["bundle_route"]="../tex_screen_fx"
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse(self.out.exists())
