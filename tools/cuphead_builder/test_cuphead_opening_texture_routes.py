import unittest
from copy import deepcopy

from tools.cuphead_builder import cuphead_opening_texture_routes as t


def texture(name_id=7, slot=3, sampler=5, multi=False):
    return {"m_NameIndex": name_id, "m_Index": slot, "m_SamplerIndex": sampler,
            "m_Dim": 2, "m_MultiSampled": multi}


def fixture():
    stage = "progFragment"
    entry = {"m_BlobIndex": 15, "m_GpuProgramType": 18, "m_ShaderHardwareTier": 0,
             "m_TextureParams": [texture()]}
    authored = {"m_NameIndices": [("_Fixture", 7), ("_Alias", 9)],
                stage: {"m_SubPrograms": [entry]}}
    shader = dict(entry_index=0, index=15, unity_type=18, tier=0, shader_sha256="test")
    record = dict(entry=0, sha256="test", textures={3: dict(control=3)},
                  samplers={5: dict(control=0)},
                  samples=[dict(texture=3, sampler=5, offset=19, opcode=72, control=0,
                                extensions=(5121,))])
    tree = {"m_ParsedForm": {"m_SubShaders": [{"m_Passes": [deepcopy(authored) for _ in range(3)]}]}}
    return (tree, [{stage: [deepcopy(shader)]} for _ in range(3)],
            [{stage: [deepcopy(record)]} for _ in range(3)])


class TextureRoutes(unittest.TestCase):
    def test_exact_pair_and_sample_metadata(self):
        routes = t.opening_texture_routes(*fixture())
        site, = routes[0]["progFragment"][0]["sites"]
        self.assertEqual(site["route"]["name"], "_Fixture")
        self.assertEqual((site["offset"], site["opcode"], site["extensions"]), (19, 72, (5121,)))
        self.assertEqual(site["texture_declaration"]["control"], 3)
        self.assertIsNone(site["unresolved"])

    def test_no_guessing_sampler_or_texture_alias(self):
        for bindings, reason in [
            ([texture(sampler=-1)], "sampler_or_sample_kind_unproven"),
            ([texture(sampler=4)], "sampler_or_sample_kind_unproven"),
            ([texture(multi=True)], "sampler_or_sample_kind_unproven"),
            ([texture(), texture(name_id=9)], "texture_slot_ambiguous"),
            ([], "texture_not_named"),
        ]:
            tree, compiled, registers = fixture()
            tree["m_ParsedForm"]["m_SubShaders"][0]["m_Passes"][1]["progFragment"]["m_SubPrograms"][0]["m_TextureParams"] = bindings
            out = t.opening_texture_routes(tree, compiled, registers)
            self.assertEqual(out[0]["progFragment"][0]["sites"][0]["route"]["name"], "_Fixture")
            site = out[1]["progFragment"][0]["sites"][0]
            self.assertEqual(site["unresolved"], reason)
            self.assertIsNone(site["route"])

    def test_rejects_register_record_from_different_variant(self):
        tree, compiled, registers = fixture()
        registers[1]["progFragment"][0]["sha256"] = "another shader"
        with self.assertRaisesRegex(ValueError, "^opening_texture_route_identity$"):
            t.opening_texture_routes(tree, compiled, registers)
