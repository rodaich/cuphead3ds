from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
from unittest.mock import patch

from tools.cuphead_builder.cuphead_arm11_aot import read_methods
from tools.cuphead_builder.cuphead_start_fx_source import GAME,verified_route,read_exact_texture_bundle
from tools.cuphead_builder.test_cuphead_player_camera_levelinit import audit


class StartFXSourceTests(TestCase):
    @skipUnless(audit(),"requires original CIL audit")
    def test_original_loader_exact_path_and_changed_il(self):
        methods=read_methods(audit(),GAME)
        route=verified_route(methods)
        self.assertTrue(route.isidentifier())
        methods[0x06000b61]["instructions"][0]["bytes"]="00"
        with self.assertRaisesRegex(ValueError,"loader_original_body_unverified"):
            verified_route(methods)

    def test_uses_canonical_file_only_and_rejects_symlink(self):
        with TemporaryDirectory() as tmp:
            data=Path(tmp).resolve()/"Cuphead_Data"
            target=data/"StreamingAssets"/"AssetBundles"/"tex_fixture"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"fixture")
            def loader(path,stamp,visit):
                self.assertEqual(path,target)
                self.assertEqual(stamp[2],7)
                return visit({},None)
            with patch("tools.cuphead_builder.cuphead_start_fx_source.data_directory",return_value=data), \
                 patch("tools.cuphead_builder.cuphead_start_fx_source.verified_route",return_value="tex_fixture"):
                self.assertEqual(read_exact_texture_bundle(data,{},lambda *_:7,loader=loader),7)
                target.unlink()
                with self.assertRaisesRegex(ValueError,"original_bundle_unavailable"):
                    read_exact_texture_bundle(data,{},lambda *_:7,loader=loader)
                other=data/"elsewhere"
                other.write_bytes(b"fixture")
                try:
                    target.symlink_to(other)
                except OSError:
                    self.skipTest("symlinks disabled")
                with self.assertRaisesRegex(ValueError,"namespace_unverified"):
                    read_exact_texture_bundle(data,{},lambda *_:7,loader=loader)

class StartFXOrderTests(TestCase):
    def test_join_follows_observed_order_not_cab_or_path_order(self):
        from tools.cuphead_builder.cuphead_start_fx_order import join_order,key,parse_order
        a=key("test",4,8,2)
        b=key("wide",16,32,1)
        receipt=(b"cuphead-screen-fx-order-v1 2\r\n"
                 b"T 0 16 32 1 U0077006900640065\r\n"
                 b"T 1 4 8 2 U0074006500730074\r\nend\r\n")
        self.assertEqual(parse_order(receipt),[b,a])
        self.assertEqual(join_order([(*a,"a",1),(*b,"b",9)],parse_order(receipt)),(("b",9),("a",1)))
        for bad in (receipt[:-6],receipt.replace(b"T 1",b"T 0"),receipt.replace(b"U0077",b"U007"),
                    receipt.replace(b" 32 ",b" 99999 "),receipt+b"trailing\n"):
            with self.assertRaises(ValueError):
                parse_order(bad)
        for bad in ([(*a,"a",1),(*a,"b",9)],[(*a,"a",1),(*b,"a",1)],[(*a,"a",1)]):
            with self.assertRaises(ValueError):
                join_order(bad,[b,a])

    def test_unicode_units_and_same_name_different_dimensions(self):
        from tools.cuphead_builder.cuphead_start_fx_order import join_order,key,parse_order
        x=key("🧪",2,2,1)
        y=key("🧪",2,4,1)
        self.assertEqual(x[0],"d83eddea")
        receipt=b"cuphead-screen-fx-order-v1 2\nT 0 2 4 1 Ud83eddea\nT 1 2 2 1 Ud83eddea\nend\n"
        self.assertEqual(join_order([(*x,"same",5),(*y,"same",7)],parse_order(receipt)),(("same",7),("same",5)))

    def test_emits_hash_bound_opaque_ids_in_observed_order(self):
        from tools.cuphead_builder.cuphead_start_fx_order import emit_plan,key
        a=(*key("a",4,8,1),"a-cab",4)
        b=(*key("b",8,4,2),"b-cab",-(1<<63))
        source={"bundle_sha":"2"*64,"textures":[a,b]}
        c=emit_plan(source,(b[4:],a[4:]))
        self.assertLess(c.index('"b-cab"'),c.index('"a-cab"'))
        self.assertIn("(-INT64_C(9223372036854775807)-1)",c)
        self.assertIn('"'+"2"*64+'"',c)
        with self.assertRaises(ValueError):
            emit_plan(dict(source,bundle_sha="x"*64),(b[4:],a[4:]))
        with self.assertRaises(ValueError):
            emit_plan(source,(a[4:],a[4:]))

    def test_ordered_managed_array_and_same_generation_cache_on_arm11(self):
        from os import environ
        from tools.cuphead_builder.cuphead_start_fx_order import emit_plan,key,verify_cache_arm11
        if not environ.get("ARM11_CC"):
            self.skipTest("requires ARM11 compiler")
        a=(*key("a",4,8,1),"a-cab",4)
        b=(*key("b",8,4,2),"b-cab",-9)
        verify_cache_arm11(emit_plan({"bundle_sha":"2"*64,"textures":[a,b]},(b[4:],a[4:])),environ["ARM11_CC"])
