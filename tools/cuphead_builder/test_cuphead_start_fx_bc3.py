from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.cuphead_builder.cuphead_start_fx_bc3 import RestoreError,restore
from tools.cuphead_builder.cuphead_start_fx_order import key
from tools.cuphead_builder.cuphead_start_fx_payload import emit_payload_catalog


class RestoreBc3Test(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        root=Path(d.name)
        self.src=root/"source"
        self.out=root/"result"
        self.order=(("CAB-source",9),("CAB-source",-3))
        self.inputs=(b"a"*100,b"b"*101)
        self.blocks=(b"A"*80,b"B"*32)
        self.source={"bundle_sha":"a"*64,"textures":[
            (*key("b",4,4,2),*self.order[1]),(*key("a",8,8,2),*self.order[0])]}
        self.catalog=dict(schema=1,bundle_sha256=self.source["bundle_sha"],bytes=201,rows=[
            dict(offset=0,bytes=100,base_bytes=0,format=29,sha256=sha256(self.inputs[0]).hexdigest()),
            dict(offset=100,bytes=101,base_bytes=0,format=29,sha256=sha256(self.inputs[1]).hexdigest())])
        self.src.write_bytes(b"".join(self.inputs))
        self.seen=[]

    def unpack(self,tool,raw):
        self.assertEqual(tool,"fixture")
        self.seen.append(raw)
        return self.blocks[self.inputs.index(raw)]

    def base(self,raw):
        i=self.inputs.index(raw)
        return self.blocks[i][:(64,16)[i]]

    def run_restore(self,unpack=None):
        return restore(self.src,self.source,self.order,self.catalog,self.out,"fixture",
                       unpack=unpack or self.unpack,base_decoder=self.base)

    def test_raw_chain_order_and_explicit_bc3_catalog(self):
        catalog,levels=self.run_restore()
        self.assertEqual(self.out.read_bytes(),b"".join(self.blocks))
        self.assertEqual(self.seen,list(self.inputs))
        self.assertEqual(levels,4)
        self.assertEqual([(r["format"],r["offset"],r["bytes"],r["base_bytes"])
                          for r in catalog["rows"]],[(12,0,80,64),(12,80,32,16)])
        self.assertIn("cup_original_screen_fx_bc3=",emit_payload_catalog(catalog,bc3=True))

    def test_wrong_mip_span_or_base_fails_without_archive(self):
        for raw,cause in ((b"A"*64,"decoder_output_size"),(b"B"*80,"decoder_base_parity")):
            with self.subTest(cause=cause),self.assertRaisesRegex(RestoreError,cause):
                self.run_restore(lambda _,data:raw)
            self.assertFalse(self.out.exists())

    def test_tampered_second_input_removes_first_output_and_does_not_decode_second(self):
        self.src.write_bytes(self.inputs[0]+b"c"*101)
        with self.assertRaisesRegex(RestoreError,"decoder_archive_hash"):
            self.run_restore()
        self.assertEqual(self.seen,[self.inputs[0]])
        self.assertFalse(self.out.exists())
