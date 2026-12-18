from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from .cuphead_boot_audio_launch_status import MAX_LOG, summarize
else:
    from cuphead_boot_audio_launch_status import MAX_LOG, summarize


class LaunchStatusTest(unittest.TestCase):
    def test_prefab_awake_pair_is_bounded_and_does_not_claim_full_order(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            receipt = root / "receipts"
            receipt.mkdir()
            path = receipt / "boot-prefab-awake.private.txt"
            self.assertIn("startup_prefab_awake_pair=not_observed", summarize(root))
            for value in ("cuphead_then_renderer", "renderer_then_cuphead", "incomplete"):
                path.write_bytes(f"cuphead-boot-prefab-awake-v1 {value}\nend\r\n".encode())
                self.assertIn(f"startup_prefab_awake_pair={value}", summarize(root))
            path.write_bytes(b"cuphead-boot-prefab-awake-v1 renderer_then_cuphead\nend\nprivate")
            self.assertIn("startup_prefab_awake_pair=refused", summarize(root))
            self.assertNotIn("private", summarize(root))
            path.write_bytes(b"cuphead-boot-prefab-awake-v1 cuphead_then_renderer\nend\n")
            path.with_name(path.name + ".duplicate").touch()
            self.assertIn("startup_prefab_awake_pair=refused", summarize(root))

    def test_known_milestones_do_not_echo_private_text(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "unity.private.log").write_text(
                "Initialize engine version: 2017.4.9f1 (private-token)\n"
                "Mono path[0] = C:/private/installation/Managed\n"
                "NullGfxDevice: private data\n"
                "  - Completed reload, in 0.135 seconds\n"
                "System.TypeLoadException: Private.Class\n"
                "player says Steam is not running in this example\n",
                encoding="utf-16",
            )
            receipt = root / "receipts"
            receipt.mkdir()
            (receipt / "manager.private.txt.entered").touch()
            (receipt / "manager.private.txt.refused").touch()
            (receipt / "manager.private.txt.refused_field").touch()
            (receipt / "manager.private.txt.refused_manager_sounds_reflection").touch()
            status = summarize(root)
            for token in ("log=present", "unity_start=1", "mono_started=1", "headless_graphics=1",
                          "mono_reload_complete=1", "managed_load_error=1", "platform_error=0",
                          "manager_entered=1", "manager_refused=1", "manager_refused_field=1", "selection_entered=0",
                          "manager_failure_stage=manager_sounds", "manager_failure_class=reflection"):
                self.assertIn(token, status)
            for private in ("2017.4", "private-token", "C:/private", "Private.Class"):
                self.assertNotIn(private, status)

    def test_absence_and_truncated_partial_line_are_not_evidence(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertIn("log=absent", summarize(root))
            path = root / "unity.private.log"
            path.touch()
            self.assertIn("log=empty", summarize(root))
            prefix = b"Steam is not running"
            path.write_bytes(b"a" * (MAX_LOG-len(prefix)-1) + b"\n" + prefix + b" not a complete line")
            status = summarize(root)
            self.assertIn("log=truncated", status)
            self.assertIn("platform_error=0", status)

    def test_classifiers_are_independent_and_do_not_imply_execution(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "unity.private.log").write_text(
                "Failed to initialize graphics: secret device\n"
                "Unable to read archive file: private archive\n"
                "[Steamworks.NET] SteamAPI_Init() failed. Private platform output\n",
                encoding="utf-8",
            )
            status = summarize(root)
            for token in ("graphics_error=1", "data_error=1", "platform_error=1", "mono_started=0",
                          "manager_entered=0"):
                self.assertIn(token, status)
            self.assertNotIn("secret", status)

    def test_init_exception_reports_only_fixed_class_with_original_frame(self):
        from tools.cuphead_builder.cuphead_boot_audio_launch_status import startup_init_errors
        self.assertEqual(startup_init_errors(
            "System.NullReferenceException: sensitive message\n"
            "  at PlayerManager.Awake () in [private]\n"
            "  at Cuphead.Init (Boolean lightInit) in [private]\n"),
            "null_reference")
        self.assertEqual(startup_init_errors(
            "System.DllNotFoundException: private library\n"
            "  at Another.Init () in [private]\n"),
            "none_observed")

    def test_late_steam_error_only_reports_fixed_class_and_context(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            data=(b"ordinary log contents\n"*(MAX_LOG//20+1) +
                  b"System.DllNotFoundException: sensitive module\n"
                  b"  at SteamManager.Awake () in [private]\n")
            (root/"unity.private.log").write_bytes(data)
            out=summarize(root)
            self.assertIn("startup_steam_error=native_library_unavailable",out)
            self.assertIn("startup_init_error=none_observed",out)
            self.assertNotIn("sensitive",out)
