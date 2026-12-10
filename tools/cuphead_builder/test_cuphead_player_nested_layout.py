"""Original proof remains independent of fabricated prefab scopes and layouts."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import unittest

try:
    from . import cuphead_player_nested_layout as layout
    from .cuphead_collision_layout import Metadata
    from .cuphead_prefab_scalar_source import execute_scalar_writes_arm11
except ImportError:
    import cuphead_player_nested_layout as layout
    from cuphead_collision_layout import Metadata
    from cuphead_prefab_scalar_source import execute_scalar_writes_arm11


def fixture():
    labels = layout.MAPS
    result = {x: {} for x in labels}
    result["object_sizes"].update(layout.PARENT_SIZES)
    return result


def from_rows(rows):
    return [(rid,n,bytes.fromhex(sig)) for rid,n,sig in rows]


def rejects_unknown_reference(coded):
    if coded&3 != 1 or (coded>>2) not in layout.ENGINE_REFS:
        raise layout.NestedLayoutError("unrecognized_reference")
    return f"0x{0x01000000+(coded>>2):08x}"


class NestedLayoutTests(unittest.TestCase):
    def test_exact_size_and_ref_shape(self):
        shadow = fixture()
        recolor = fixture()
        self.assertEqual(layout.append_exact_fields(
            recolor,layout.RECOLOR,from_rows(layout.CONFIG[layout.RECOLOR][2]),rejects_unknown_reference),4)
        self.assertEqual(layout.append_exact_fields(
            shadow,layout.SHADOW,from_rows(layout.CONFIG[layout.SHADOW][2]),rejects_unknown_reference),76)
        self.assertEqual(shadow["inherited_prefixes"],{layout.SHADOW:layout.LEVEL_COMPONENT})
        self.assertEqual(shadow["fields"]["0x04004567"]["offset"],52)
        self.assertEqual(shadow["fields"]["0x0400456c"]["offset"],72)
        self.assertEqual(shadow["reference_slot_shapes"]["0x04004568"]["shape"],"szarray")
        self.assertEqual(recolor["reference_slot_shapes"]["0x040048f3"],
                         dict(shape="class",raw_type_token="0x01000010",width=4))
        self.assertEqual(recolor["inherited_prefixes"],{})

    def test_wrong_signature_field_order_or_absent_slot_never_installs(self):
        original = from_rows(layout.CONFIG[layout.SHADOW][2])
        rid,label,_ = original[-1]
        for members in (original[:-1],original[1:]+original[:1],original[:-1]+[(rid,label,b"\x06\x0c")]):
            with self.subTest(members=members):
                result = fixture()
                with self.assertRaisesRegex(layout.NestedLayoutError,"unverified_fields"):
                    layout.append_exact_fields(result,layout.SHADOW,members,rejects_unknown_reference)
                self.assertEqual(result,fixture())

    def extension_fixture(self):
        identity=("scope",11,"MonoBehaviour")
        plan=dict(status="verified_original_player_template_structure",covers_runtime_instantiation=False,
                  covers_reference_materialization=False,owners=[dict(components=[
                      dict(identity=identity,ordinal=0,metadata_status="script_generated",
                           script=("Assembly-CSharp","","PlayerScreenEffectController",("scope",12,"MonoScript")))
                  ])],private_strict_scalar_sources=[dict(identity=identity,words={
                      "dontCenter":(1,1),"spriteRenderers":(2,0),
                  })])
        asm=fixture()
        asm.update(assembly_sha256="example",ref_types={layout.SCREEN_EFFECT:"PlayerScreenEffectController"})
        layout.append_exact_fields(asm,layout.SCREEN_EFFECT,from_rows(layout.CONFIG[layout.SCREEN_EFFECT][2]),
                                   rejects_unknown_reference)
        return plan, [(layout.SCREEN_EFFECT,"PlayerScreenEffectController",asm)]

    def test_extension_has_real_space_and_only_authored_bool_writes(self):
        plan, proof = self.extension_fixture()
        found=layout.extension_scalars(plan,"example",proof)
        self.assertEqual(found.slots,((int(layout.SCREEN_EFFECT,16),40,32,1),))
        self.assertEqual(found.writes,((1,0,1),))
        self.assertEqual(found.unbound_word_count,1)
        plan["private_strict_scalar_sources"].clear()
        self.assertEqual(layout.extension_scalars(plan,"example",proof).writes,())
        plan["owners"][0]["components"][0]["script"]=("SameNameAssembly","","PlayerScreenEffectController",
                                                      ("scope",12,"MonoScript"))
        with self.assertRaisesRegex(layout.NestedLayoutError,"unverified_scalar_scope"):
            layout.extension_scalars(plan,"example",proof)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_scope_checked_extension_write_executes_on_arm11(self):
        plan, proof = self.extension_fixture()
        self.assertEqual(execute_scalar_writes_arm11(layout.extension_scalars(plan,"example",proof),
                                                      os.environ["ARM11_CC"]),1)

    def test_scopes_count_without_assuming_presence_or_accepting_same_named_other_assembly(self):
        plan = dict(status="verified_original_player_template_structure",covers_runtime_instantiation=False,
                    covers_reference_materialization=False,owners=[dict(components=[])])
        comp = plan["owners"][0]["components"]
        cases = [
            ("Assembly-CSharp","", "PlayerRecolorHandler"),
            ("Assembly-CSharp.dll","", "PlayerRecolorHandler"),
            ("Assembly-CSharp.dll","", "LevelPlayerShadow"),
            ("Other","", "PlayerRecolorHandler"),
            ("Assembly-CSharp","Lookalike", "PlayerRecolorHandler"),
        ]
        for i,scope in enumerate(cases):
            comp.append(dict(identity=("scope",i+1,"MonoBehaviour"),ordinal=i,
                             script=(*scope,("script",99,"MonoScript"))))
        self.assertEqual(layout.candidate_coverage(plan),(2,3))
        comp[-1]["script"] = (*comp[-1]["script"][:3],("script",99,"Transform"))
        with self.assertRaises(ValueError):
            layout.candidate_coverage(plan)
        bad = deepcopy(plan)
        bad["status"] = "not_verified"
        with self.assertRaisesRegex(layout.NestedLayoutError,"unverified_plan"):
            layout.candidate_coverage(bad)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT"),"requires archived scoped original metadata")
    def test_archived_signatures_match_the_independently_fixed_candidates(self):
        path = Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"types.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        for which,(name,parent,exact) in layout.CONFIG.items():
            old, = [c for c in data["classes"] if c["assembly"]==layout.GAME and c["metadata_token"]==which]
            self.assertEqual((old["namespace"],old["name"]),("",name))
            self.assertEqual(old["base_type"],
                             layout.PARENT_NAMES[parent] if parent else "UnityEngine.MonoBehaviour")
            members = tuple((int(f["metadata_token"],16)&0xffffff,f["name"],f["signature_hex"])
                            for f in old["field_metadata"] if not f["static"])
            self.assertEqual(members,exact)

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),"requires linked original engine and game")
    def test_linked_original_component_layouts_and_extension_ctor_edges(self):
        path = Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"])
        with path.open("rb") as f:
            digest = hashlib.file_digest(f,"sha256").hexdigest()
        md = Metadata(path)
        try:
            for which, expected in layout.SIZES.items():
                proof = layout.layout_from_metadata(md,digest,which)
                self.assertEqual(proof["object_sizes"][which],expected)
                self.assertFalse(proof["covers_runtime_instantiation"])
        finally:
            md.close()
