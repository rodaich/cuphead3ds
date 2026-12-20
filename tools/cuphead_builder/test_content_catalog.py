import unittest
from types import SimpleNamespace

from tools.cuphead_builder.cuphead_content_catalog import classify, pptr_id, safe_name


class ContentCatalogTests(unittest.TestCase):
    def test_boss_classification(self):
        self.assertEqual(classify("atlas_boss_devil", "Devil_Phase_2", "Sprite"), "boss")

    def test_enemy_classification(self):
        self.assertEqual(classify("atlas_enemies", "Bee_Enemy_Fly", "GameObject"), "enemy")

    def test_menu_classification(self):
        self.assertEqual(classify("atlas_frontend", "MainMenu_Button_Start", "Sprite"), "menu_ui")

    def test_audio_type_is_isolated(self):
        self.assertEqual(classify("atlas_misc", "MainTheme", "AudioClip"), "audio")

    def test_pointer_path_id(self):
        self.assertEqual(pptr_id(SimpleNamespace(path_id=1234)), 1234)
        self.assertEqual(pptr_id(None), 0)

    def test_name_fallback(self):
        obj = SimpleNamespace(peek_name=lambda: "FromPeek")
        self.assertEqual(safe_name(obj, SimpleNamespace(m_Name="FromData")), "FromPeek")


if __name__ == "__main__":
    unittest.main()
