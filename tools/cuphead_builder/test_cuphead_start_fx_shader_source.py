import unittest

from tools.cuphead_builder import cuphead_start_fx_shader_source as fx


class OpeningShaderTests(unittest.TestCase):
    def test_original_search_requires_a_unique_exact_script_across_both_worlds(self):
        match={"script":fx.SCOPE[0],"component":("test",123)}
        foreign={"script":("wrong.dll","",fx.FX)}
        self.assertIs(fx.select_group((foreign,),(match,)),match)
        for scene,prefab in (((),(foreign,)),((match,),(match,))):
            with self.assertRaisesRegex(fx.ShaderSourceError,"^effect_site$"):
                fx.select_group(scene,prefab)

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
