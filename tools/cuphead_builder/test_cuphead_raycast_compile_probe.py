"""Compile probe must not print source data or substitute legacy metadata."""
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

try:
    from . import cuphead_raycast_compile_probe as probe
except ImportError:
    import cuphead_raycast_compile_probe as probe


class RaycastCompileProbeTests(unittest.TestCase):
    def test_frontier_does_not_emit_raw_inputs(self):
        error = probe.aot.Unsupported(
            "0x06003dae LevelPlayerMotor::HandleRaycasts: IL_01fA call: confidential text")
        self.assertNotIn("confidential", probe.safe_frontier(error))
        error = probe.aot.Unsupported(
            "0x06003dae LevelPlayerMotor::HandleRaycasts: IL_01fa call: confidential text")
        self.assertEqual(probe.safe_frontier(error),
                         "unsupported managed instruction: method 0x06003dae, IL_01fa, opcode call")
        self.assertNotIn("secret", probe.safe_frontier(probe.aot.Unsupported("secret payload")))
        report = probe.safe_frontier(probe.aot.Unsupported(
            "0x06003d66 ConfidentialType::ConfidentialMethod: MethodDef 0x06003b37: missing method body"))
        self.assertEqual(report,"unsupported managed closure: method 0x06003d66, dependency 0x06003b37; reason missing_body")
        self.assertEqual(probe.safe_frontier(probe.aot.Unsupported("invalid original player revive slot proof")),
            "unsupported managed closure or ABI (no instruction locator); reason revive_slot_proof")
        prefix = "0x06003dae LevelPlayerMotor::HandleRaycasts: IL_21e3fb callvirt: "
        result = probe.safe_frontier(probe.aot.Unsupported(prefix +
            "original platform lookup requires GameObject and LevelPlatform locals"))
        self.assertEqual(result, "unsupported managed instruction: method 0x06003dae, IL_21e3fb, opcode callvirt; reason platform_local_or_receiver_binding")
        self.assertNotIn("sensitive", probe.safe_frontier(probe.aot.Unsupported(prefix +
            "original platform lookup requires GameObject and LevelPlatform locals sensitive")))


    def test_integrated_startup_preflight_preserves_only_exact_categories(self):
        for reason,category in (
                ("invalid original ground center cached component field layout","ground_center_layout"),
                ("invalid original normal PlanePlayerController.OnDeath proof","plane_death_dispatch"),
                ("invalid original PlayerData dialogue layout","dialogue_layout"),
                ("invalid original private level manager registration","levels_registry"),
                ("original camera Rect and inherited Transform ABI required","camera_rect_abi")):
            with self.subTest(category=category):
                self.assertEqual(probe.safe_frontier(probe.aot.Unsupported(reason)),
                    "unsupported managed closure or ABI (no instruction locator); reason "+category)
                self.assertEqual(probe.safe_frontier(probe.aot.Unsupported(reason+"; private source details")),
                    "unsupported managed closure or ABI (no instruction locator)")
        prefix="0x06004228 Hidden::Hidden: "
        self.assertEqual(probe.safe_frontier(probe.aot.Unsupported(prefix+
            "original camera Rect and inherited Transform ABI required")),
            "unsupported managed closure: method 0x06004228; reason camera_rect_abi")

    def test_startup_fallback_coordinates_do_not_emit_untrusted_trace_details(self):
        from tools.cuphead_builder import cuphead_player_startup_probe as startup
        try:
            startup.aot.emit_c({},[],managed_strings="private arbitrary value")
        except startup.aot.Unsupported as exc:
            self.assertRegex(startup.safe_compiler_site(exc),r"^; compiler source line [0-9]+$")
            self.assertNotIn("private",startup.safe_compiler_site(exc))
        else:
            self.fail("invalid compiler input accepted")
        try:
            raise startup.aot.Unsupported("a private non-compiler exception")
        except startup.aot.Unsupported as exc:
            self.assertEqual(startup.safe_compiler_site(exc),"")

    def test_missing_canonical_files_are_refused_before_loading(self):
        with self.assertRaisesRegex(probe.aot.Unsupported, "canonical managed audit required"):
            probe.probe(Path("/nonexistent"), Path("/unused"), ["invalid"])

    def test_layout_rejects_tampered_field_binding(self):
        field = NS(Name="value", Signature=NS(value=b"\x06\x0c"), Flags=NS(fdStatic=False))
        owner = NS(TypeNamespace="", TypeName="Motor", FieldList=[NS(row=field)])
        tables = NS(TypeDef=NS(rows=[owner]), Field=NS(rows=[field]))
        fields = [dict(metadata_token="0x04000001",name="value",static=False,signature_hex="060c")]
        record = dict(metadata_token="0x02000001",full_name="Motor",base_type="System.Object",
                      assembly=probe.GAME,field_metadata=fields)
        bindings, _, _ = probe.dry_slots(dict(classes=[record]),tables)
        self.assertEqual(bindings["0x04000001"]["signature_hex"],"060c")
        fields[0]["signature_hex"]="0608"
        with self.assertRaisesRegex(probe.aot.Unsupported, "FieldDef identity mismatch"):
            probe.dry_slots(dict(classes=[record]),tables)
