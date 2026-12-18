from contextlib import redirect_stdout
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.cuphead_builder import cuphead_prepare_local_title as local


class LocalTitleTests(unittest.TestCase):
    def setUp(self):
        temporary=TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root=Path(temporary.name).resolve()
        self.game=root/"game"
        self.data=self.game/"Cuphead_Data"
        (self.data/"Managed").mkdir(parents=True)
        (self.data/"globalgamemanagers").write_bytes(b"test")
        (self.data/"Managed/Assembly-CSharp.dll").write_bytes(b"test")
        self.bundles=root/"separate-bundles"
        self.bundles.mkdir()
        self.output=root/"output"
        self.methods=root/"methods.jsonl"
        self.methods.write_text("private fixture",encoding="ascii")

    def title_structure(self,args):
        self.assertEqual(Path(args[0]),self.data)
        self.assertEqual(Path(args[args.index("--bundle-root")+1]),self.bundles)
        Path(args[args.index("--private-page-dir")+1]).mkdir()
        return 0

    def title_preload(self,args):
        self.assertEqual(Path(args[0]),self.data)
        self.assertEqual(Path(args[args.index("--bundle-root")+1]),self.bundles)
        self.assertTrue(Path(args[args.index("--private-sd-pages")+1]).is_dir())
        title=Path(args[args.index("--private-sd-title")+1])
        for name in ("bundles","music"):
            (title/name).mkdir(parents=True)
        (title/"title-pages.bin").write_bytes(b"fixture pages")
        music=Path(args[args.index("--private-music-pcm")+1])
        music.mkdir()
        (music/"music-0000.pcm16").write_bytes(b"fixture PCM")
        (music/"music-0000.c").write_text("/* native inputs stay private */",encoding="ascii")
        (title/"music/music-0000.pcm16").write_bytes(b"fixture PCM")
        return 0

    def test_uses_original_local_sources_and_outputs_only_prep(self):
        with patch.object(local.structure,"main",side_effect=self.title_structure), \
             patch.object(local.preload,"main",side_effect=self.title_preload) as preload, \
             patch.object(local.scan,"scan_managed_assemblies") as scan:
            receipt=local.prepare(self.game,self.output,bundle_root=self.bundles,methods=self.methods)
        self.assertFalse(receipt["azahar_boot_verified"])
        self.assertFalse(receipt["startup_linked"])
        self.assertEqual(Path(preload.call_args.args[0][1]),self.methods)
        scan.assert_not_called()
        self.assertTrue((self.output/"status.json").is_file())
        self.assertTrue((self.output/"private/music/music-0000.c").is_file())
        self.assertFalse((self.output/"private/music/music-0000.pcm16").exists())
        self.assertFalse(list(self.output.rglob("*.3dsx")))

    def test_scans_locally_if_missing_audit_and_rolls_back_partial_output(self):
        def scan(managed,output):
            self.assertEqual(managed,self.data/"Managed")
            (output/"methods.jsonl").write_text("fixture",encoding="ascii")
            return dict(dnfile_available=True,dncil_available=True,methods_with_il=1,il_dump="methods.jsonl")
        with patch.object(local.structure,"main",side_effect=self.title_structure), \
             patch.object(local.preload,"main",return_value=1) as preload, \
             patch.object(local.scan,"scan_managed_assemblies",side_effect=scan):
            with self.assertRaisesRegex(local.LocalTitleError,"title_preload"):
                local.prepare(self.game,self.output,bundle_root=self.bundles)
        self.assertEqual(Path(preload.call_args.args[0][1]).name,"methods.jsonl")
        self.assertFalse(self.output.exists())

    def test_existing_output_is_not_removed_and_failure_prints_no_path(self):
        self.output.mkdir()
        marker=self.output/"keep"
        marker.write_text("existing",encoding="ascii")
        with redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(local.main([str(self.game),"--output",str(self.output),
                                         "--bundle-root",str(self.bundles)]),1)
        self.assertEqual(marker.read_text(),"existing")
        self.assertIn("phase=local_output prepared=false",stdout.getvalue())
        self.assertNotIn(str(self.output),stdout.getvalue())
