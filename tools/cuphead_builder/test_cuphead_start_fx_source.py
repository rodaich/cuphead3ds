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
