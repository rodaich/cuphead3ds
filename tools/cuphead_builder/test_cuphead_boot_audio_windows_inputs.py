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
