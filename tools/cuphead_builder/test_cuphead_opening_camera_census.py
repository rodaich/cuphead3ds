import unittest

from tools.cuphead_builder.cuphead_opening_camera_census import parse

BLIT=b"cuphead-opening-material-blit-v1 0 1 2 1\nR 1 1 0 1 0 0\nR 1 1 0 1 0 0\nend\n"
HEAD=b"cuphead-opening-camera-census-v1 240 2 4 2 1 0 3\n"
CURRENT=b"camera 1 0 1 1 2 0 1 0 -2147483648 1065353216 1065353216 0 0 0 1065353216\n"


class CensusTests(unittest.TestCase):
    def test_camera_and_active_scene_census_are_distinct(self):
        row=parse(HEAD+CURRENT+b"end\n",BLIT)
        self.assertTrue(row["camera_current"])
        self.assertFalse(row["camera_in_scene0"])
        self.assertTrue(row["full_viewport"])
        self.assertEqual(row["enabled_bound_sprites"],1)
        self.assertEqual(row["clear_kind"],"solid")
        self.assertEqual(row["target_kind"],"source")
        self.assertNotIn("frame",row)

    def test_no_camera_is_a_real_classification_not_a_guess(self):
        row=parse(HEAD+b"camera 0\nend\n",BLIT)
        self.assertFalse(row["camera_current"])
        self.assertNotIn("target_kind",row)

    def test_rejects_other_pass_nan_truncated_and_impossible_count(self):
        for head,camera,tail in ((HEAD.replace(b"240 2",b"240 1"),CURRENT,b"end\n"),
                                 (HEAD,CURRENT.replace(b"-2147483648",b"2143289344"),b"end\n"),
                                 (HEAD,CURRENT,b""),
                                 (HEAD.replace(b"4 2 1",b"4 2 3"),CURRENT,b"end\n")):
            with self.subTest(),self.assertRaises(ValueError):
                parse(head+camera+tail,BLIT)
