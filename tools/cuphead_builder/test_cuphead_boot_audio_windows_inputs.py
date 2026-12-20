import unittest
from tools.cuphead_builder.cuphead_boot_audio_windows_inputs import parse_listing


def listed(paths):
    return "Type = Rar5\n----------\n"+ "\n\n".join(f"Path = {p}\nSize = 8\nAttributes = A\nFolder = -\nAlternate Stream = -\nEncrypted = -\nSymbolic Link = \nHard Link = \nCopy Link = " for p in paths)


ITEMS=("Game/Cuphead.exe","Game/Cuphead_Data/Managed/Assembly-CSharp.dll",
       "Game/Cuphead_Data/Managed/UnityEngine.CoreModule.dll",
       "Game/Cuphead_Data/Managed/UnityEngine.AudioModule.dll","Game/UnityPlayer.dll")


class BootWindowsInputsTest(unittest.TestCase):
    def test_local_observer_stages_only_selected_files_and_refuses_modified_inputs(self):
        import hashlib
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from tools.cuphead_builder import cuphead_boot_audio_windows_inputs as intake
        with TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            source=root/"owned"
            source.mkdir()
            dll=b"fixture only"
            items={
                "Cuphead.exe":b"MZ fake player; never run",
                "Cuphead_Data/Managed/Assembly-CSharp.dll":dll,
                "Cuphead_Data/Managed/mscorlib.dll":b"core",
                "Cuphead_Data/Managed/UnityEngine.CoreModule.dll":b"unity",
                "Cuphead_Data/Managed/UnityEngine.AudioModule.dll":b"audio",
                "Cuphead_Data/StreamingAssets/AssetBundles/tex_screen_fx":b"UnityFS\0fx",
            }
            for name,body in items.items():
                p=source/name
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(body)
            (source/"local-save.json").write_bytes(b"must not copy")
            dest=root/"private"
            with self.assertRaisesRegex(ValueError,"local_wrong_managed_edition"):
                intake.stage_local(dest,source)
            self.assertFalse(dest.exists())
            with patch.object(intake,"LOCAL_GAME_SHA256",hashlib.sha256(dll).hexdigest()):
                with self.assertRaisesRegex(ValueError,"local_scope_refused"):
                    intake.stage_local(source/"wrong",source)
                marker=source/"steam_emu.ini"
                marker.touch()
                with self.assertRaisesRegex(ValueError,"local_modified_player_marker"):
                    intake.stage_local(dest,source)
                self.assertFalse(dest.exists())
                marker.unlink()
                bad=source/"Cuphead_Data/StreamingAssets/AssetBundles/tex_screen_fx"
                bad.write_bytes(b"not a bundle")
                with self.assertRaisesRegex(ValueError,"local_fx_header"):
                    intake.stage_local(dest,source)
                self.assertFalse(dest.exists())
                bad.write_bytes(items[bad.relative_to(source).as_posix()])
                via=source/"Cuphead_Data/Managed/extra.dll"
                try:
                    via.symlink_to(source/"Cuphead.exe")
                except OSError:
                    pass
                else:
                    with self.assertRaisesRegex(ValueError,"local_link_refused"):
                        intake.stage_local(dest,source)
                    via.unlink()
                intake.stage_local(dest,source)
                self.assertEqual({p.relative_to(dest/"player").as_posix():p.read_bytes()
                    for p in (dest/"player").rglob("*") if p.is_file()},items)
                with self.assertRaisesRegex(ValueError,"local_output_exists"):
                    intake.stage_local(dest,source)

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

    def test_startup_scope_is_anchored_to_bundle_directory_and_loader_categories(self):
        from tools.cuphead_builder.cuphead_boot_audio_windows_inputs import parse_bundle_scope
        folder="Package/AssetBundles"
        categories=("tex_screen_fx","font_ui","tmpfont_title","music_menu","atlas_title")
        names=tuple(f"{folder}/{x}" for x in categories)
        raw=listed((*names,"Else/font_decoy",f"{folder}/unsupported_payload.dll",
                    f"{folder}/deep/tex_decoy"))
        self.assertEqual(set(parse_bundle_scope(raw)),set(categories))
        for extra in (f"{folder}/FONT_UI",f"{folder}/font_ui",f"{folder.upper()}/font_extra"):
            with self.subTest(extra=extra),self.assertRaisesRegex(ValueError,"^tree_scope$"):
                parse_bundle_scope(listed((*names,extra)))
        for raw in (listed((*names,folder)),listed(names)+"\n\nPath = "+folder+"\nFolder = +\nSymbolic Link = other"):
            with self.assertRaisesRegex(ValueError,"^tree_scope$"):
                parse_bundle_scope(raw)

    def test_startup_scope_validates_all_headers_before_publication(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from unittest.mock import patch
        from tools.cuphead_builder import cuphead_boot_audio_windows_inputs as stage

        folder="Package/AssetBundles"
        names=("tex_screen_fx","font_ui")
        raw=listed(tuple(f"{folder}/{x}" for x in names))
        def fetch(_url,path):
            path.write_bytes(b"archive")
        with TemporaryDirectory() as directory:
            root=Path(directory)
            target=root/"player/Cuphead_Data/StreamingAssets/AssetBundles"
            target.mkdir(parents=True)
            def run(args,**_):
                if args[1]=="l":
                    return SimpleNamespace(stdout=raw)
                include=next(Path(flag[3:]) for flag in args if flag.startswith("-i@"))
                self.assertEqual(include.read_text().splitlines(),[f"{folder}/{x}" for x in names])
                spool=next(Path(flag[2:]) for flag in args if flag.startswith("-o"))
                base=spool/folder
                base.mkdir(parents=True)
                for name in names:
                    (base/name).write_bytes(b"UnityFS\0" if good or name==names[0] else b"garbage!")
            with patch.object(stage,"fetch_fx_archive",side_effect=fetch), \
                 patch.object(stage.subprocess,"run",side_effect=run):
                good=False
                with self.assertRaisesRegex(ValueError,"^tree_verify$"):
                    stage.stage_bundle_scope(root,"https://example.invalid/a","7z")
                self.assertEqual(list(target.iterdir()),[])
                good=True
                self.assertEqual(stage.stage_bundle_scope(root,"https://example.invalid/a","7z"),(2,2))
                self.assertEqual(stage.stage_bundle_scope(root,"https://example.invalid/a","7z"),(2,0))
            self.assertEqual([x.name for x in root.iterdir()],["player"])
