"""Private title resource receipts never expose original object identities."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.cuphead_builder import cuphead_title_audio_observation as m


class TitleAudioObservationTests(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)

    def write(self,site,data):
        (self.root/f"title-{site}.private.txt").write_bytes((data+"\r\nend\r\n").encode("ascii"))

    def test_handoff_stages_require_complete_original_receipts(self):
        self.assertEqual(m.handoff(self.root),"boot_start_not_reached")
        self.write("boot-start","cuphead-title-boot-start-v1")
        self.assertEqual(m.handoff(self.root),"before_title_request")
        self.write("request","cuphead-title-request-v1 0")
        self.assertEqual(m.handoff(self.root),"title_request_returned_null")
        self.write("request","cuphead-title-request-v1 1")
        self.assertEqual(m.handoff(self.root),"title_request_returned_operation")
        self.write("awake","cuphead-title-awake-v1")
        self.assertEqual(m.handoff(self.root),"title_awake_entered")
        self.write("enter","cuphead-title-enter-v1")
        self.assertEqual(m.handoff(self.root),"title_start_entered")

    def test_handoff_refuses_changed_scope_unbounded_values_or_duplicate_capture(self):
        self.write("awake","cuphead-title-awake-v1")
        with self.assertRaisesRegex(m.Refused,"handoff_scope"):
            m.handoff(self.root)
        self.write("boot-start","cuphead-title-boot-start-v1")
        self.write("request","cuphead-title-request-v1 2050")
        with self.assertRaisesRegex(m.Refused,"handoff_shape"):
            m.handoff(self.root)
        self.write("request","cuphead-title-request-v1 1")
        (self.root/"title-awake.private.txt.duplicate").touch()
        with self.assertRaisesRegex(m.Refused,"capture_refused"):
            m.handoff(self.root)

    def test_startup_progress_short_circuit_and_refuses_nonempty_receipts(self):
        def mark(name):
            path=self.root/f"startup-{name}.private.mark"
            path.touch()
            return path
        self.assertEqual(m.startup_progress(self.root),"no_milestone")
        mark("fonts-returned")
        mark("bundles-pending")
        self.assertEqual(m.startup_progress(self.root),"fonts-returned,bundles-pending")
        mark("music-ready")
        with self.assertRaisesRegex(m.Refused,"progress_scope"):
            m.startup_progress(self.root)
        mark("bundles-not-pending")
        mark("atlas-ready")
        mark("textures-pending")
        self.assertIn("music-ready,textures-pending",m.startup_progress(self.root))
        mark("textures-ready")
        mark("init-returned").write_text("private")
        with self.assertRaisesRegex(m.Refused,"progress_shape"):
            m.startup_progress(self.root)

    def test_full_init_markers_never_use_light_scope(self):
        def mark(name,site):
            (self.root/f"startup-{name}-init-{site}.private.mark").touch()
        mark("light",0)
        mark("light",2)
        self.assertEqual(m.init_progress(self.root,True),"entered,instantiate-returned")
        self.assertEqual(m.init_progress(self.root,False),"not_entered")
        mark("full",2)
        with self.assertRaisesRegex(m.Refused,"init_scope"):
            m.init_progress(self.root,False)
        mark("full",0)
        self.assertEqual(m.init_progress(self.root,False),"entered,instantiate-returned")

    def test_reports_private_load_clone_cast_by_identity_only(self):
        self.assertEqual(m.observe(self.root),"start_not_reached")
        self.write("enter","cuphead-title-enter-v1")
        self.assertEqual(m.observe(self.root),"before_resource_choice")
        self.write("branch","cuphead-title-branch-v1 1")
        self.write("load","cuphead-title-object-v1 2 101 200 0")
        self.write("clone","cuphead-title-object-v1 2 103 201 1")
        self.write("cast","cuphead-title-object-v1 2 103 201 1")
        self.assertEqual(m.observe(self.root),"load=title_audio_component | clone=title_audio_component | cast=title_audio_component")
        self.write("cast","cuphead-title-object-v1 2 109 201 1")
        with self.assertRaisesRegex(m.Refused,"cast_identity"):
            m.observe(self.root)

    def test_preserves_wrong_cast_and_skipped_load(self):
        self.write("enter","cuphead-title-enter-v1")
        self.write("branch","cuphead-title-branch-v1 0")
        self.assertEqual(m.observe(self.root),"used_existing_singleton")
        self.write("branch","cuphead-title-branch-v1 1")
        self.write("load","cuphead-title-object-v1 3 100 100 0")
        self.write("clone","cuphead-title-object-v1 3 200 200 1")
        self.write("cast","cuphead-title-object-v1 0 0 0 -1")
        self.assertEqual(m.observe(self.root),"load=game_object | clone=game_object | cast=clr_null")

    def test_rejects_incomplete_or_reused_objects(self):
        self.write("load","cuphead-title-object-v1 2 1 2 1")
        with self.assertRaisesRegex(m.Refused,"stage_order"):
            m.observe(self.root)
        self.write("enter","cuphead-title-enter-v1")
        self.write("branch","cuphead-title-branch-v1 1")
        self.write("clone","cuphead-title-object-v1 2 1 2 1")
        with self.assertRaisesRegex(m.Refused,"clone_identity"):
            m.observe(self.root)
        (self.root/"title-load.private.txt.duplicate").touch()
        with self.assertRaisesRegex(m.Refused,"capture_refused"):
            m.observe(self.root)
