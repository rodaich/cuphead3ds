import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.cuphead_builder.cuphead_boot_noise_observation import BootNoiseObservationError, read_preawake_storage


PAYLOAD={
    "channel":-1,"autoplayBGM":1,"autoplayBGMPlaylist":0,
    "bgmSources":[],"bgmAlternates":[],
    "sounds":[{"key":"M💡","trigger":-9,"sources":[{"noLoop":0},{"noLoop":1}]}],
    "bgmPlaylist":[],
}
CAPTURE=b"""cuphead-boot-audio-preawake-v1 -1 1 0
L 0 0 0 0 0 1
L 1 0 0 0 101 1
L 2 1 1 12 -2147483648 0
G 0 -9 3 77 55357 56481
L 3 2 2 4 -1 0
S 1 0
S 2 1
L 4 3 0 7 0 0
end
"""


class BootAudioObservationTests(unittest.TestCase):
    def test_uses_observed_storage_words_not_size_or_default_capacity(self):
        rows=read_preawake_storage(CAPTURE,PAYLOAD)
        self.assertEqual([r.path for r in rows],[("bgmSources",),("bgmAlternates",),("sounds",),
                                                ("sounds",0,"sources"),("bgmPlaylist",)])
        self.assertEqual([r.capacity for r in rows],[0,0,12,4,7])
        self.assertEqual([r.version_bits for r in rows],[0,101,0x80000000,0xffffffff,0])
        self.assertEqual([r.backing_identity for r in rows],[0,0,1,2,3])

    def test_refuses_order_and_identity_mismatches(self):
        for before,after,label in (
            (b"77 55357 56481",b"77 56481 55357","group_mismatch"),
            (b"S 2 1",b"S 2 0","source_mismatch"),
            (b"S 2 1",b"S 1 1","inline_alias"),
            (b"L 3 2 2 4",b"L 3 1 2 4","backing_alias"),
            (b"L 4 3 0 7 0 0",b"L -1","null_mismatch"),
            (b"end\n",b"end\nL -1\n","trailing"),
        ):
            with self.subTest(label=label),self.assertRaisesRegex(BootNoiseObservationError,label):
                read_preawake_storage(CAPTURE.replace(before,after),PAYLOAD)

    def test_absent_and_empty_are_separate(self):
        changed={**PAYLOAD,"bgmPlaylist":None}
        self.assertEqual(len(read_preawake_storage(CAPTURE.replace(b"L 4 3 0 7 0 0",b"L -1"),changed)),4)


class BootAudioSelectionTests(unittest.TestCase):
    def test_selects_by_unique_authored_signature_not_by_array_position(self):
        scalars=[5,121,1,0x80000000,1065353216,0,1065353216,1090519040,0]
        def row(slot,clip):
            return {"slot":slot,"scalars":scalars,"links":{"clip":{"status":clip}}}
        leaf={"kinds":[["Transform","AudioSource","MonoBehaviour","AudioSource"],["AudioSource"]],
              "audio":[row(1,"authored_null"),row(3,"resolved_source_only"),row(4,"authored_null")]}
        data=b"""cuphead-noise-selection-v2 0 2
A 1 0 1 0 121 -2147483648 1065353216 1065353216 1090519040 1
A 1 0 1 0 121 -2147483648 1065353216 1065353216 1090519040 0
end
"""
        from tools.cuphead_builder.cuphead_boot_noise_observation import bind_selected_audio
        self.assertEqual(bind_selected_audio(data,leaf),3)
        self.assertEqual(bind_selected_audio(data.replace(b"v2 0 2",b"v2 1 2"),leaf),1)
        with self.assertRaisesRegex(BootNoiseObservationError,"unmatched_candidate"):
            bind_selected_audio(data.replace(b"9040 1",b"9040 0"),leaf)
        leaf["audio"][1]=row(3,"authored_null")
        with self.assertRaisesRegex(BootNoiseObservationError,"authored_collision"):
            bind_selected_audio(data,leaf)


class PartialSourceJoinTests(unittest.TestCase):
    def test_does_not_require_or_admit_manager_data_for_selection_only(self):
        from tools.cuphead_builder.cuphead_boot_noise_observation import verify_join
        scalars=[5,121,1,0x80000000,1065353216,0,1065353216,1090519040,0]
        leaf={"kinds":[["Transform","AudioSource","AudioSource"]],
              "audio":[{"slot":i,"scalars":scalars,"links":{"clip":{"status":clip}}}
                       for i,clip in enumerate(("authored_null","resolved_source_only"),1)]}
        observations=(b"cuphead-noise-selection-v2 0 2\n"
                      b"A 1 0 1 0 121 -2147483648 1065353216 1065353216 1090519040 1\n"
                      b"A 1 0 1 0 121 -2147483648 1065353216 1065353216 1090519040 0\nend\n")
        authored={"source_sha":"a"*64,"noise":{"leaf":leaf,"manager_authored":PAYLOAD}}
        with TemporaryDirectory() as folder:
            root=Path(folder)
            receipt=root/"receipts"
            receipt.mkdir()
            id_text=f"prepatch_managed_sha256={'A'*64}\nloaded_engine_sha256={'B'*64}\n"
            (receipt/"selection.private.txt").write_bytes(observations)
            (receipt/"manager.private.txt.refused").touch()
            identity=receipt/"identity.private.txt"
            identity.write_text(id_text+"manager_complete=false\n",encoding="ascii")
            self.assertEqual(verify_join(root,authored),
                             {"scope_matches":False,"selection_matches":True,"slot":2,"lists":None})
            identity.write_text(id_text+"manager_complete=true\n",encoding="ascii")
            with self.assertRaisesRegex(BootNoiseObservationError,"manager_refused"):
                verify_join(root,authored)
            (receipt/"manager.private.txt.refused").unlink()
            (receipt/"manager.private.txt").write_bytes(CAPTURE)
            result=verify_join(root,authored)
            self.assertTrue(result["scope_matches"])
            self.assertEqual(len(result["lists"]),5)
            (receipt/"selection.private.txt").write_bytes(b"bad selection")
            partial=verify_join(root,authored,partial=True)
            self.assertEqual(partial["manager_phase"],"joined")
            self.assertEqual(partial["selection_phase"],"selection_record_unverified")
            self.assertIsNone(partial["slot"])
            self.assertFalse(partial["scope_matches"])
            self.assertEqual(len(partial["lists"]),5)
            (receipt/"selection.private.txt.duplicate").touch()
            with self.assertRaisesRegex(BootNoiseObservationError,"ambiguous_observer"):
                verify_join(root,authored)


class CompleteSelectionStateTests(unittest.TestCase):
    def test_extended_words_disambiguate_only_when_all_root_rows_match(self):
        from tools.cuphead_builder.cuphead_boot_noise_observation import bind_selected_audio
        neutral=[5,121,1,0x80000000,1065353216,0,1065353216,1090519040,0]
        doppler=[*neutral]
        doppler[5]=1065353216
        def row(slot,scalars):
            return {"slot":slot,"scalars":scalars,
                    "links":{"clip":{"status":"authored_null"},"mixer":{"status":"resolved_source_only"}}}
        leaf={"kinds":[["Transform","AudioSource","AudioSource"]],
              "audio":[row(1,neutral),row(2,doppler)]}
        observed=(b"cuphead-noise-selection-v3 0 2\n"
                  b"A 5 121 1 -2147483648 1065353216 1065353216 1065353216 1090519040 0 0 1\n"
                  b"A 5 121 1 -2147483648 1065353216 0 1065353216 1090519040 0 0 1\nend\n")
        self.assertEqual(bind_selected_audio(observed,leaf),2)
        with self.assertRaisesRegex(BootNoiseObservationError,"unmatched_candidate"):
            bind_selected_audio(observed.replace(b"9040 0 0 1",b"9040 0 0 0",1),leaf)
        leaf["audio"][1]=row(2,neutral)
        with self.assertRaisesRegex(BootNoiseObservationError,"authored_collision"):
            bind_selected_audio(observed,leaf)


class RootAudioRoleTests(unittest.TestCase):
    def test_uses_reference_identity_not_runtime_component_order(self):
        from tools.cuphead_builder.cuphead_boot_noise_observation import bind_selected_audio
        scalar=[5,121,1,0,1065353216,0,1065353216,1090519040,0]
        links={"clip":{"status":"authored_null"},"mixer":{"status":"resolved_source_only"}}
        leaf={"kinds":[["Transform","AudioSource","AudioSource"],["AudioSource"]],
              "audio":[{"slot":i,"scalars":scalar,"links":links} for i in (1,2,3)]}
        selection=(b"cuphead-noise-selection-v4 0 2\n"
                   b"A 5 121 1 0 1065353216 0 1065353216 1090519040 0 0 1 -200\n"
                   b"A 5 121 1 0 1065353216 0 1065353216 1090519040 0 0 1 -201\nend\n")
        manager={"bgmSources":[],"bgmAlternates":None,"sounds":[{"key":"M","trigger":-4,"sources":[
                   {"audio_slot":1,"noLoop":0},{"audio_slot":3,"noLoop":1},{"audio_slot":None,"noLoop":0}]}],
                 "bgmPlaylist":[]}
        roles=(b"cuphead-noise-source-roles-v1\nV 0\nV 0\nG 1\nK -4 1 77\nV 3\n"
               b"S -201 0\nS -202 1\nS 0 0\nG 0\nend\n")
        self.assertEqual(bind_selected_audio(selection,leaf,roles,manager),2)
        self.assertEqual(bind_selected_audio(selection.replace(b"v4 0 2",b"v4 1 2"),leaf,roles,manager),1)
        with self.assertRaisesRegex(BootNoiseObservationError,"roles_not_observed"):
            bind_selected_audio(selection,leaf)
        for before,after,reason in (
            (b"S -202 1", b"S -200 1", "wrong_reference"),
            (b"S 0 0", b"S -203 0", "wrong_reference"),
            (b"K -4 1 77", b"K -4 1 78", "bad_graph"),
            (b"S -201 0", b"S -201 1", "bad_graph"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(BootNoiseObservationError,reason):
                bind_selected_audio(selection,leaf,roles.replace(before,after),manager)
        manager["sounds"][0]["sources"][0]["audio_slot"]=3
        with self.assertRaisesRegex(BootNoiseObservationError,"no_root_witness"):
            bind_selected_audio(selection,leaf,roles.replace(b"S -201 0",b"S -202 0"),manager)


class ObservedStorageReplayTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_replays_layout_with_exact_backing_and_version(self):
        from contextlib import redirect_stdout
        import io
        from tools.cuphead_builder.cuphead_boot_noise_storage_replay import verify_storage_replay
        output=io.StringIO()
        with redirect_stdout(output):
            verify_storage_replay([vars(row) for row in read_preawake_storage(CAPTURE,PAYLOAD)],
                                  compiler=os.environ["ARM11_CC"])
        self.assertIn("arm11_layout_replay=true objects_materialized=false lifecycle=false",output.getvalue())


class NamedAssetSelectionTests(unittest.TestCase):
    def test_private_exact_clip_group_pair_requires_a_complete_bijection(self):
        from tools.cuphead_builder.cuphead_boot_noise_observation import bind_selected_audio
        scalar=[5,121,1,0,1065353216,0,1065353216,1090519040,0]
        links={kind:{"status":"resolved_source_only"} for kind in ("clip","mixer")}
        leaf={"kinds":[["Transform","AudioSource","AudioSource"]],
              "audio":[{"slot":i,"scalars":scalar,"links":links} for i in (1,2)]}
        def asset(kind,idx,label):
            return {"identity":("original",idx,kind),"status":"resolved_local","name":label}
        assets=[{"slot":i,"clip":asset("AudioClip",i,"🎵"),"mixer":asset("AudioMixerGroup",i,label)}
                for i,label in ((1,"A"),(2,"B"))]
        prefix=b"A 5 121 1 0 1065353216 0 1065353216 1090519040 0 1 1 "
        data=(b"cuphead-noise-selection-v5 0 2\n"+prefix+b"-200 Ud83cdfb5 U0042\n"+
              prefix+b"-201 Ud83cdfb5 U0041\nend\n")
        self.assertEqual(bind_selected_audio(data,leaf,assets=assets),2)
        self.assertEqual(bind_selected_audio(data.replace(b"v5 0 2",b"v5 1 2"),leaf,assets=assets),1)
        for changed,reason in ((data.replace(b"U0042",b"U0043"),"unmatched_candidate"),
                               (data.replace(b"U0042",b"N"),"asset_name_unverified"),
                               (data.replace(b"U0042",b"U42"),"asset_name_unverified")):
            with self.subTest(reason=reason),self.assertRaisesRegex(BootNoiseObservationError,reason):
                bind_selected_audio(changed,leaf,assets=assets)
        assets[1]["mixer"]["name"]="A"
        with self.assertRaisesRegex(BootNoiseObservationError,"roles_not_observed"):
            bind_selected_audio(data.replace(b"U0042",b"U0041"),leaf,assets=assets)
        with self.assertRaisesRegex(BootNoiseObservationError,"asset_name_unverified"):
            bind_selected_audio(data,leaf,assets=assets[:1])


class QualifiedRoleTests(unittest.TestCase):
    def test_distinguishes_child_routes_with_exact_asset_names(self):
        from tools.cuphead_builder.cuphead_boot_noise_observation import verify_qualified_roles
        null={"status":"explicit_null","identity":None}
        noise={"leaf":{"spatial":[{"parent":None},{"parent":0},{"parent":1},{"parent":0}],
                       "kinds":[["Transform","AudioSource"],
                                ["Transform","AudioManagerComponent"],
                                ["Transform","AudioSource"],["Transform","AudioSource"]],
                       "manager":{"slot":3}},
               "audio_assets":[{"slot":i,"clip":{"status":"resolved_local",
                                                "identity":("fixture",i,"AudioClip"),"name":name},
                                "mixer":null} for i,name in ((1,"R"),(5,"X"),(7,"X"))],
               "manager_authored":{"bgmSources":[],"bgmAlternates":[],"bgmPlaylist":[],
                                    "sounds":[{"key":"M","trigger":-1,"sources":[
                                        {"audio_slot":7,"noLoop":1},{"audio_slot":5,"noLoop":0},
                                        {"audio_slot":None,"noLoop":0}]}]}}
        observed=(b"cuphead-noise-source-roles-v2\nM 1 0\nV 0\nV 0\nG 1\nK -1 1 77\nV 3\n"
                  b"S -201 1 1 1 U0058 N\nS -200 0 2 0 0 U0058 N\nS 0 0\nG 0\nend\n")
        self.assertEqual(verify_qualified_roles(observed,noise),{})
        v3=(observed.replace(b"roles-v2",b"roles-v3").replace(b"1 1 U0058",b"1 1 0 U0058")
            .replace(b"0 0 U0058",b"0 0 1 U0058"))
        self.assertEqual(verify_qualified_roles(v3,noise),{7:(0,1),5:(1,1)})
        with self.assertRaisesRegex(BootNoiseObservationError,"wrong_deferred_count"):
            verify_qualified_roles(v3.replace(b"0 0 1 U0058",b"0 0 49 U0058"),noise)
        for before,after,reason in ((b"M 1 0",b"M 1 1","wrong_owner"),
                                   (b"1 1 U0058 N",b"1 0 U0058 N","wrong_owner"),
                                   (b"0 0 U0058 N",b"0 0 U0059 N","wrong_asset"),
                                   (b"S -200",b"S -201","wrong_reference"),
                                   (b"S 0 0",b"S -202 0","wrong_reference")):
            with self.subTest(reason=reason),self.assertRaisesRegex(BootNoiseObservationError,reason):
                verify_qualified_roles(observed.replace(before,after),noise)
        noise["leaf"]["kinds"][3].append("AudioSource")
        noise["audio_assets"].append({**noise["audio_assets"][-1],"slot":8})
        with self.assertRaisesRegex(BootNoiseObservationError,"wrong_asset"):
            verify_qualified_roles(observed,noise)



class OriginalPreawakeScalarTests(unittest.TestCase):
    def test_optional_fields_require_genuine_observed_bits_and_unique_keys(self):
        data=(CAPTURE.replace(b"preawake-v1",b"preawake-v2")
              .replace(b"G 0 -9 3 77 55357 56481",b"G 0 -9 3 77 55357 56481 0 1 0 -2147483648 0 0")
              .replace(b"S 1 0",b"S 1 0 0 0 0").replace(b"S 2 1",b"S 2 1 0 0 0"))
        authored={**PAYLOAD,"sounds":[{**PAYLOAD["sounds"][0],"activatedManually":1,"volume":0x80000000}]}
        self.assertEqual(len(read_preawake_storage(data,authored,require_state=True)),5)
        for before,after,reason in (
            (b"-2147483648 0 0",b"0 0 0","group_state_mismatch"),
            (b"-2147483648 0 0",b"-2147483648 0 1","key_alias"),
            (b"S 2 1 0 0 0",b"S 2 1 1 0 0","source_state_mismatch"),
        ):
            changed=data.replace(before,after)
            self.assertEqual(len(read_preawake_storage(changed,authored)),5)
            with self.assertRaisesRegex(BootNoiseObservationError,reason):
                read_preawake_storage(changed,authored,require_state=True)
        with self.assertRaisesRegex(BootNoiseObservationError,"state_not_observed"):
            read_preawake_storage(CAPTURE,PAYLOAD,require_state=True)


class BootEventReceiptTests(unittest.TestCase):
    def test_complete_ordered_tail_and_optional_completions(self):
        from tools.cuphead_builder.cuphead_boot_noise_observation import event_receipt
        manager={"autoplayBGM":False,"autoplayBGMPlaylist":0}
        rows=["E "+str(x)+" 0 1" for x in range(25)]
        rows[9]="E 9 2 1"
        def receipt(head,entries):
            return "\r\n".join(["cuphead-boot-audio-add-events-v1 "+head,*entries,"end",""])
        self.assertEqual(event_receipt(receipt("0 0",rows),manager)[9],(2,1))
        with self.assertRaisesRegex(ValueError,"boot_audio_events_observation_unverified"):
            event_receipt(receipt("0 0",rows+["E 25 0 1"]),manager)
        manager={"autoplayBGM":1,"autoplayBGMPlaylist":True}
        self.assertEqual(event_receipt(receipt("1 1",rows+["E 25 3 2"]),manager)[25],(3,2))
        for bad in ("E 25 3 1","E 24 3 2","E 25 127 2","E 25 03 2"):
            with self.assertRaisesRegex(ValueError,"boot_audio_events_observation_unverified"):
                event_receipt(receipt("1 1",rows+[bad]),manager)


class OpeningMaterialBlitTests(unittest.TestCase):
    def test_phase_bounded_and_no_implied_backbuffer(self):
        from tools.cuphead_builder.cuphead_boot_noise_observation import opening_blit_phase
        input_row=b"R 400 240 0 1 0 0\n"
        prefix=b"cuphead-opening-material-blit-v1 "
        end=b"end\n"
        self.assertEqual(opening_blit_phase(prefix+b"0 1 2 0\n"+input_row+end),
                         ("opening_scene0","d3d11","implicit"))
        self.assertEqual(opening_blit_phase(prefix+b"1 0 1 1\n"+input_row*2+end),
                         ("title_scene1","other_api","explicit"))
        for head,rows in ((b"0 1 3 0",input_row),(b"0 1 0 1",input_row),
                          (b"0 1 0 0",input_row*2),(b"0 1 0 0",b"R 0 240 0 1 0 0\n"),
                          (b"0 1 0 0",b"R 400 240 0 3 0 0\n")):
            with self.subTest(head=head,rows=rows),self.assertRaises(ValueError):
                opening_blit_phase(prefix+head+b"\n"+rows+end)


    def test_private_readback_pair_validates_exact_dimensions_hash_and_order(self):
        from hashlib import sha256
        from tools.cuphead_builder.cuphead_boot_noise_observation import opening_readback
        blit=b"cuphead-opening-material-blit-v1 0 1 2 1\nR 2 1 0 1 0 0\nR 1 2 0 1 0 0\nend\n"
        with TemporaryDirectory() as d:
            root=Path(d)
            (root/"opening-rgba.private.txt.entered").touch()
            content={"source":b"abcdabcd","destination":b"abcddcba"}
            for label,rgba in content.items():
                (root/f"opening-{label}.private.rgba").write_bytes(rgba)
            receipt=root/"opening-rgba.private.txt"
            src,dst=(sha256(data).hexdigest() for data in content.values())
            raw=f"cuphead-opening-rgba-v1\nsource 2 1 {src}\ndestination 1 2 {dst}\nend\n"
            receipt.write_text(raw,encoding="ascii")
            self.assertEqual(opening_readback(root,blit),("uniform","varied"))
            for corrupt in (raw.replace("source 2 1","source 1 2"),raw.replace(dst,src),
                            raw.replace("destination","source")):
                receipt.write_text(corrupt,encoding="ascii")
                with self.assertRaises(ValueError): opening_readback(root,blit)
            receipt.write_text(raw,encoding="ascii")
            (root/"opening-destination.private.rgba").write_bytes(b"abcddcb")
            with self.assertRaises(ValueError): opening_readback(root,blit)


    def test_opening_material_joins_pass_dimensions_and_ordered_texture(self):
        from tools.cuphead_builder.cuphead_boot_noise_observation import opening_material_values
        blit=(b"cuphead-opening-material-blit-v1 0 1 2 1\n"
              b"R 2 1 0 1 0 0\nR 1 2 0 1 0 0\nend\n")
        raw=(b"cuphead-opening-material-values-v1 2\nV 0 -2147483648 3 4\nF -9\nT 6\n"
             b"V 1073741824 1065353216 0 0\nV 1 2 3 4\nV 1 2 3 4\nV 0 0 0 0\nend\n")
        values=opening_material_values(raw,blit,7)
        self.assertEqual(values[0][1],-(1<<31))
        self.assertEqual(values[2],(6,))
        for corrupt in (raw.replace(b"T 6",b"V 6"),raw.replace(b"T 6",b"T 7"),
                        raw.replace(b"v1 2",b"v1 1"),raw.replace(b"1073741824",b"1065353216")):
            with self.assertRaises(ValueError): opening_material_values(corrupt,blit,7)
