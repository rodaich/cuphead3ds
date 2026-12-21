import unittest

from tools.cuphead_builder.cuphead_opening_camera_census import parse, parse_evidence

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

    def test_v2_preserves_binary32_words_in_private_row_major_order(self):
        v2=HEAD.replace(b"-v1 ",b"-v2 ")
        words=tuple(1065353216+i for i in range(16))
        row=b" ".join(str(n).encode() for n in words)
        projection=b" ".join(str(n).encode() for n in reversed(words))
        extra=b"pixels 0 -2147483648 1137180672 1131413504 -1\nview "+row+b"\nprojection "+projection+b"\n"
        result,private=parse_evidence(v2+CURRENT+extra+b"end\n",BLIT)
        self.assertTrue(result["camera_matrices_recorded"])
        self.assertNotIn("view",result)
        self.assertNotIn("pixel_rect",result)
        self.assertEqual((private["frame"],private["shader_pass"]),(240,2))
        self.assertEqual(private["viewport"],(0,-2147483648,1065353216,1065353216))
        self.assertEqual(private["view"],words)
        self.assertEqual(private["projection"],tuple(reversed(words)))
        self.assertEqual(private["pixel_rect"][1],-2147483648)
        self.assertEqual(private["culling_mask"],-1)
        self.assertIsNone(parse_evidence(v2+b"camera 0\nend\n",BLIT)[1])
        for payload in (
            v2+CURRENT+b"end\n",
            HEAD+CURRENT+extra+b"end\n",
            v2+b"camera 0\n"+extra+b"end\n",
            v2+CURRENT+extra.replace(b"1065353216",b"2139095040",1)+b"end\n",
            v2+CURRENT+extra.replace(b"-1\nview",b"-2147483649\nview")+b"end\n",
            v2+CURRENT+extra.replace(b"view ",b"projection ",1)+b"end\n",
        ):
            with self.subTest(),self.assertRaises(ValueError):
                parse_evidence(payload,BLIT)

    def test_rejects_other_pass_nan_truncated_and_impossible_count(self):
        for head,camera,tail in ((HEAD.replace(b"240 2",b"240 1"),CURRENT,b"end\n"),
                                 (HEAD,CURRENT.replace(b"-2147483648",b"2143289344"),b"end\n"),
                                 (HEAD,CURRENT,b""),
                                 (HEAD.replace(b"4 2 1",b"4 2 3"),CURRENT,b"end\n")):
            with self.subTest(),self.assertRaises(ValueError):
                parse(head+camera+tail,BLIT)

    def test_v3_records_camera_and_outside_scene_hazards(self):
        row=b" ".join([b"1065353216"]*16)
        v3=HEAD.replace(b"-v1 ",b"-v3 ")
        prefix=v3+CURRENT+b"pixels 0 0 1065353216 1065353216 -1\nview "+row+b"\nprojection "+row+b"\n"
        result,private=parse_evidence(prefix+b"hazards 1 2 3 4 5\nend\n",BLIT)
        self.assertEqual(private["render_hazards"],{
            "active_gui_layers":1,"active_flare_layers":2,"camera_command_buffers":3,
            "external_active_renderers":4,"external_active_canvases":5})
        self.assertEqual(result["camera_command_buffers"],3)
        self.assertNotIn("native_clear_authorized",result)
        self.assertIsNone(parse_evidence(v3+b"camera 0\nend\n",BLIT)[1])
        for tail in (b"",b"hazards 1 2 3 4\n",b"hazards -1 0 0 0 0\n",
                     b"hazards 0 0 4097 0 0\n",b"hazards 128 129 0 0 0\n",
                     b"hazards 0 0 0 16385 0\n",b"hazards 0 0 0 0 16385\n"):
            with self.subTest(tail=tail),self.assertRaises(ValueError):
                parse_evidence(prefix+tail+b"end\n",BLIT)
