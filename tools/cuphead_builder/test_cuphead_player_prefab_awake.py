"""Bounded prefab-role and ARM11 fixture-source tests; original run needs the fresh private DLL."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from .cuphead_player_prefab_awake import fixture_source, prefab_roles, read_private_plan
    from .cuphead_player_template_native import PlayerTemplateNativeError
    from .cuphead_player_template import plan_private_player_template, summarize_player_template
    from .test_player_template import fixture
except ImportError:
    from cuphead_player_prefab_awake import fixture_source, prefab_roles, read_private_plan
    from cuphead_player_template_native import PlayerTemplateNativeError
    from cuphead_player_template import plan_private_player_template, summarize_player_template
    from test_player_template import fixture


class PlayerPrefabAwakeTests(unittest.TestCase):
    def plan(self):
        return plan_private_player_template(fixture()[0])

    def test_requires_exact_script_and_shared_original_owner(self):
        plan=self.plan()
        tables, motor, controller=prefab_roles(plan)
        self.assertNotEqual(motor,controller)
        self.assertEqual(tables[-1][motor][0],tables[-1][controller][0])
        role=next(c for c in plan["owners"][0]["components"] if c.get("script")
                  and c["script"][2]=="LevelPlayerMotor")
        original=role["script"]
        role["script"]=("Wrong.dll",*original[1:])
        with self.assertRaisesRegex(PlayerTemplateNativeError,"wrong_script_identity"):
            prefab_roles(plan)
        role["script"]=original
        plan["source_controller"]=("wrong",42,"MonoBehaviour")
        with self.assertRaisesRegex(PlayerTemplateNativeError,"wrong_shared_owner"):
            prefab_roles(plan)

    def test_private_plan_round_trip(self):
        plan = self.plan()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"plan.json"
            self.assertTrue(summarize_player_template(fixture()[0],private_output=path)["private_plan_written"])
            self.assertEqual(prefab_roles(read_private_plan(path)), prefab_roles(plan))
            # Windows uses the destination directory ACL; stat mode is not a POSIX privacy check.
            if os.name != "nt":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            again = summarize_player_template(fixture()[0],private_output=path)
            self.assertFalse(again["private_plan_written"])
            self.assertEqual(prefab_roles(read_private_plan(path)), prefab_roles(plan))

    @unittest.skipUnless(os.getenv("ARM11_CC"), "set ARM11_CC")
    def test_synthetic_structure_compiles_without_exposing_game_inputs(self):
        source=fixture_source(self.plan())
        self.assertNotIn("resources.assets",source)
        self.assertNotIn("LevelPlayerMotor",source)
        self.assertIn("cup_aot_06003cdf",source)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            c=p/"fixture.c"
            c.write_text(source,encoding="ascii")
            native=Path(__file__).with_name("native")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm","-mfloat-abi=hard",
                            "-mfpu=vfp","-ffreestanding","-Wall","-Wextra","-Werror",
                            "-I",str(native),"-c",str(c),"-o",str(p/"fixture.o")],check=True)
            self.assertEqual((p/"fixture.o").read_bytes()[18:20],b"\x28\x00")
