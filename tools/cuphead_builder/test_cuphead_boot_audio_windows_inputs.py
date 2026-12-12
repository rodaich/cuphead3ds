import unittest
from tools.cuphead_builder.cuphead_boot_audio_windows_inputs import parse_listing


def listed(paths):
    return "Type = Rar5\n----------\n"+ "\n\n".join(f"Path = {p}\nSize = 8\nAttributes = A" for p in paths)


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
        with self.assertRaises(ValueError):
            parse_listing(listed(ITEMS)+"\nSymbolic Link = elsewhere")
