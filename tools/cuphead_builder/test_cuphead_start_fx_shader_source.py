import os
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools.cuphead_builder import cuphead_start_fx_shader_source as fx


class OpeningShaderTests(unittest.TestCase):
    def test_cli_reports_missing_install_at_managed_route(self):
        stdout = StringIO()
        with patch.dict("sys.modules", {"UnityPy": object()}), patch.object(
            fx, "data_directory", side_effect=ValueError("fixture private path")
        ), redirect_stdout(stdout):
            result = fx.main(["missing", "unused", "--private-receipt", "unused",
                              "--private-dxbc-index", "unused"])
        self.assertEqual(result, 1)
        self.assertEqual(stdout.getvalue(), "Original opening FX shader: phase=managed_route; gpu_draw=false\n")

    def test_original_search_requires_a_unique_exact_script_across_both_worlds(self):
        match={"script":fx.SCOPE[0],"component":("test",123)}
        foreign={"script":("wrong.dll","",fx.FX)}
        self.assertIs(fx.select_group((foreign,),(match,)),match)
        for scene,prefab in (((),(foreign,)),((match,),(match,))):
            with self.assertRaisesRegex(fx.ShaderSourceError,"^effect_site$"):
                fx.select_group(scene,prefab)

    def test_nested_camera_is_in_the_original_find_scope(self):
        match={"script":fx.SCOPE[0],"site":2}
        self.assertIs(fx.select_group((),(),(match,)),match)
        with self.assertRaisesRegex(fx.ShaderSourceError,"^effect_site$"):
            fx.select_group((match,),(),(match,))

    def test_native_setup_has_exact_callback_and_field_order(self):
        cc=shutil.which("cc")
        native=Path(__file__).with_name("native")
        fixture=native/"cuphead_boot_renderer_setup_test.c"
        files=("cuphead_boot_renderer_setup.c","cuphead_unity_objects.c","cuphead_object_arena.c")
        ran=False
        if cc and os.name!="nt":
            with tempfile.TemporaryDirectory() as d:
                exe=Path(d)/"renderer-setup"
                subprocess.run([cc,"-Werror","-Wall","-Wextra","-O2","-std=c11","-no-pie",
                                "-fsanitize=undefined","-I",str(native),str(fixture),
                                *(str(native/name) for name in files),"-o",str(exe)],check=True)
                subprocess.run([str(exe)],check=True)
            ran=True
        compiler=os.getenv("ARM11_CC")
        if compiler:
            from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
            run_private_arm11(fixture.read_text(encoding="ascii"),compiler,extra_sources=(files[0],))
            ran=True
        if not ran:
            self.skipTest("requires host C or ARM11 compiler")

    def test_declared_uniforms_do_not_claim_all_shader_registers_or_draw(self):
        form={"m_PropInfo":{"m_Props":[{"m_Name":"_Fixture"}]},
              "m_SubShaders":[{"m_Passes":[{},{}]}]}
        shape=fx.shader_layout({"m_ParsedForm":form},("_Fixture","_NotInProperties"))
        self.assertEqual(shape["passes"],(2,))
        self.assertEqual(shape["declared_cil_properties"],1)
        form["m_PropInfo"]["m_Props"]*=2
        with self.assertRaisesRegex(fx.ShaderSourceError,"^shader_properties$"):
            fx.shader_layout({"m_ParsedForm":form},("_Fixture",))

    def test_authored_words_preserve_signed_zero_and_refuse_nonfinite_or_bad_bool(self):
        vector={"x":-0.0,"y":1.0}
        source=dict(intensity=-0.0,animated=1,earlyLoopPoint=-1,r=vector,g=vector,b=vector)
        self.assertEqual(fx.authored_words(source),dict(intensity=0x80000000,animated=1,
                         early=-1,channels=[(0x80000000,0x3f800000)]*3))
        for patch in ({"intensity":float("nan")},{"animated":2},{"earlyLoopPoint":True}):
            with self.assertRaisesRegex(fx.ShaderSourceError,"^effect_value$"):
                fx.authored_words({**source,**patch})

    def test_source_alias_cannot_replace_an_earlier_hash(self):
        known={"one":"a"}
        with self.assertRaisesRegex(fx.ShaderSourceError,"^source_stability$"):
            fx.merge_sources(known,{"one":"b"})
        self.assertEqual(known,{"one":"a"})
