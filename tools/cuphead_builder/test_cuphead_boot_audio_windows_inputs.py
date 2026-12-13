import unittest
from tools.cuphead_builder.cuphead_boot_audio_windows_inputs import parse_listing


def listed(paths):
    return "Type = Rar5\n----------\n"+ "\n\n".join(f"Path = {p}\nSize = 8\nAttributes = A\nFolder = -\nAlternate Stream = -\nEncrypted = -\nSymbolic Link = \nHard Link = \nCopy Link = " for p in paths)


ITEMS=("Game/Cuphead.exe","Game/Cuphead_Data/Managed/Assembly-CSharp.dll",
       "Game/Cuphead_Data/Managed/UnityEngine.CoreModule.dll",
       "Game/Cuphead_Data/Managed/UnityEngine.AudioModule.dll","Game/UnityPlayer.dll")


class BootWindowsInputsTest(unittest.TestCase):
    def test_selects_only_original_game_subtree(self):
        selected=parse_listing(listed((*ITEMS,"Game/unneeded.txt","Another/extra.dll")))
        self.assertEqual(len(selected),5)
        self.assertEqual(selected[0],(("Cuphead.exe",),ITEMS[0],8))

    def test_refuses_unsafe_or_ambiguous_archive(self):
        for extra in ("../bad","C:/bad","Game/Cuphead_Data/aux.txt","Game/Cuphead_Data/ok.dll:Bad",
                      "Game/Cuphead_Data/-switch","Game//bad","Game/cuphead.exe","Other/Cuphead.exe"):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                parse_listing(listed((*ITEMS,extra)))
    def test_rejects_populated_link_metadata_and_nonfalse_stream(self):
        mutations=(
            ("Symbolic Link = ", "Symbolic Link = elsewhere", "linked_archive_entry"),
            ("Hard Link = ", "Hard Link = elsewhere", "linked_archive_entry"),
            ("Copy Link = ", "Copy Link = elsewhere", "linked_archive_entry"),
            ("Alternate Stream = -", "Alternate Stream = +", "alternate_stream_entry"),
            ("Alternate Stream = -", "Alternate Stream = ", "alternate_stream_entry"),
            ("Attributes = A", "Attributes = AL", "linked_archive_attributes"),
            ("Attributes = A", "Attributes = A lrwxrwxrwx", "linked_archive_attributes"),
            ("Encrypted = -", "Encrypted = +", "encrypted_archive_entry"),
        )
        for before,after,label in mutations:
            with self.subTest(after=after),self.assertRaisesRegex(ValueError,f"^{label}$"):
                parse_listing(listed(ITEMS).replace(before,after,1))

    def test_separate_fx_archive_selects_one_exact_regular_member(self):
        from tools.cuphead_builder.cuphead_boot_audio_windows_inputs import parse_fx_listing
        route="Assets/AssetBundles/tex_screen_fx"
        self.assertEqual(parse_fx_listing(listed(("other.bin",route))),(route,8))
        for paths in (("screen_fx",),("../tex_screen_fx",),(route,"Elsewhere/TEX_SCREEN_FX"),
                      ("AssetBundles/TEX_SCREEN_FX",)):
            with self.assertRaises(ValueError):
                parse_fx_listing(listed(paths))
        with self.assertRaises(ValueError):
            parse_fx_listing(listed((route,)).replace("Symbolic Link = ","Symbolic Link = target"))

    def test_directory_with_additional_flags_is_not_a_file(self):
        raw=listed(ITEMS)+"\n\nPath = Other/Cuphead.exe\nSize = 0\nAttributes = HD"
        self.assertEqual(len(parse_listing(raw)),len(ITEMS))

    def test_fx_archive_budget_admits_observed_archive_and_still_limits_transfer(self):
        import io
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from tools.cuphead_builder import cuphead_boot_audio_windows_inputs as stage

        self.assertGreaterEqual(stage.FX_ARCHIVE_MAX,4599480439)
        self.assertLessEqual(stage.FX_ARCHIVE_MAX,6*1024**3)
        class Reply(io.BytesIO):
            def geturl(self):
                return "https://example.invalid/input"

        def read(data):
            return lambda *_args,**_kw: Reply(data)

        with TemporaryDirectory() as directory:
            root=Path(directory)
            with patch.object(stage,"FX_ARCHIVE_MAX",8), patch.object(stage,"FX_CHUNK",4):
                self.assertEqual(stage.fetch_fx_archive("https://example.invalid/a",root/"ok",
                    opener=read(b"abcdefgh"),now=lambda:0),8)
                with self.assertRaisesRegex(ValueError,"^transfer_budget$"):
                    stage.fetch_fx_archive("https://example.invalid/a",root/"too_big",
                        opener=read(b"abcdefghx"),now=lambda:0)
                self.assertEqual((root/"too_big").stat().st_size,8)
                steps=iter((0,stage.FX_TRANSFER_SECONDS))
                with self.assertRaisesRegex(ValueError,"^transfer_budget$"):
                    stage.fetch_fx_archive("https://example.invalid/a",root/"too_slow",
                        opener=read(b"a"),now=lambda:next(steps))

    def test_fx_staging_reports_safe_fixed_phase_and_removes_temp(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from tools.cuphead_builder import cuphead_boot_audio_windows_inputs as stage

        def fetch(_url,path):
            path.write_bytes(b"archive")

        with TemporaryDirectory() as directory:
            root=Path(directory)
            with patch.object(stage,"fetch_fx_archive",side_effect=fetch), \
                 patch.object(stage.subprocess,"run",side_effect=OSError("do not leak")):
                with self.assertRaisesRegex(ValueError,"^list$"):
                    stage.stage_fx(root,"https://example.invalid/a","7z")
                self.assertEqual(list(root.iterdir()),[])
