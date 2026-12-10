"""Verify Animator dependency provenance without copyrighted assets."""
import contextlib
import io
from pathlib import Path
from types import SimpleNamespace as S
import tempfile
import unittest
from unittest.mock import patch

try:
    from . import cuphead_prefab_animator_links as links
except ImportError:
    import cuphead_prefab_animator_links as links


def pointer(fid,pid):
    return dict(m_FileID=fid,m_PathID=pid)


def file(name, objects, externals=()):
    serialized=S(name=name,externals=[S(path=p,guid=b"\0"*16,type=k) for p,k in externals])
    return S(file=serialized,objects=[
        S(path_id=pid,assets_file=serialized,type=S(name=kind),parse_as_dict=lambda row=row:row)
        for pid,kind,row in objects])


def data():
    controller={"m_Controller":{"m_LayerArray":[{"data":{"m_StateMachineIndex":0}}],
                              "m_StateMachineArray":[{"data":{
                                  "m_StateConstantArray":[{"data":{"m_TransitionConstantArray":[{}],
                                                                  "m_BlendTreeConstantArray":[{}]}}],
                                  "m_AnyStateTransitionConstantArray":[{}],
                                  "m_SelectorStateConstantArray":[{"data":{"m_TransitionConstantArray":[{}]}}]}}]},
                "m_AnimationClips":[pointer(0,13),pointer(1,13),pointer(0,1)],
                "m_StateMachineBehaviours":[pointer(0,0)]}
    wrapper={"m_Controller":pointer(1,12), "m_Clips":[{"m_OriginalClip":pointer(1,13),
                                                       "m_OverrideClip":pointer(0,13)}]}
    animator={"m_GameObject":pointer(0,1),"m_Avatar":pointer(0,0),"m_Controller":pointer(0,5)}
    return controller,wrapper,animator


class AnimatorLinksTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.controller,self.wrapper,self.animator=data()
        self.plan={"status":"verified_original_player_template_structure","covers_runtime_instantiation":False,
                   "owners":[{"owner":("source.assets",1,"GameObject"),
                              "components":[{"identity":("source.assets",2,"Animator"),
                                             "metadata_status":"decoded"}]}]}
        self.names=("source.assets","clips.assets")
        for name in self.names:
            (self.root/name).touch()

    def source(self, external_type=0):
        entries={
            "source.assets":file("source.assets",[(1,"GameObject",{}),(2,"Animator",self.animator),
                                                   (5,"AnimatorOverrideController",self.wrapper),(13,"AnimationClip",{})],
                                 [("clips.assets",external_type)]),
            "clips.assets":file("clips.assets",[(1,"Avatar",{}),(12,"AnimatorController",self.controller),
                                                 (13,"AnimationClip",{})],
                                [("source.assets",0)])
        }
        return links.Source(self.root,lambda p:entries[Path(p).name])

    def test_controller_override_graph_and_exact_clip_scopes(self):
        report=links.inspect_plan(self.plan,self.source())
        self.assertEqual(report["animator_controller_local"],1)
        self.assertEqual(report["animator_avatar_null"],1)
        self.assertEqual(report["override_base_external"],1)
        self.assertEqual(report["decoded_runtime_controllers"],1)
        self.assertEqual(report["decoded_state_tables"],1)
        self.assertEqual(report["runtime_state_machines"],1)
        self.assertEqual(report["runtime_states"],1)
        self.assertEqual(report["runtime_transitions"],3)
        self.assertEqual(report["runtime_blend_tree_tables"],1)
        self.assertEqual(report["clip_reference_unverified"],1)  # Avatar is not an AnimationClip
        self.assertEqual(report["clip_reference_external"],2)
        self.assertEqual(report["clip_reference_local"],2)
        self.assertEqual(report["distinct_verified_clip_targets"],2)  # Same path ID in different files.
        self.assertFalse(report["covers_playback"])
        self.assertNotIn("assets",repr(report))

    def test_null_is_canonical_and_external_metadata_is_required(self):
        self.animator["m_Avatar"]=pointer(1,0)
        report=links.inspect_plan(self.plan,self.source(external_type=2))
        self.assertEqual(report["override_base_unverified"],1)
        self.assertEqual(report["animator_avatar_unverified"],1)
        self.assertNotIn("decoded_runtime_controllers",report)
        self.animator["m_Avatar"]=pointer(1,1)
        report=links.inspect_plan(self.plan,self.source())
        self.assertEqual(report["animator_avatar_external"],1)
        entries = [*self.root.iterdir(), self.root/"CLIPS.assets"]
        with patch.object(Path, "iterdir", return_value=iter(entries)):
            report=links.inspect_plan(self.plan,self.source())
        self.assertEqual(report["animator_avatar_unverified"],1)
        self.assertEqual(report["override_base_unverified"],1)

    def test_refuses_wrong_owner_and_detects_controller_cycles(self):
        self.wrapper["m_Controller"]=pointer(0,5)
        self.assertEqual(links.inspect_plan(self.plan,self.source())["controller_dependency_cycles"],1)
        self.animator["m_GameObject"]=pointer(1,1)
        with self.assertRaises(links.AnimatorLinksError):
            links.inspect_plan(self.plan,self.source())

    def test_refuses_bad_embedded_state_pointer_shape_without_dropping_clip_refs(self):
        self.controller["m_Controller"]["m_StateMachineArray"]=[{"private sentinel":{}}]
        result=links.inspect_plan(self.plan,self.source())
        self.assertEqual(result["state_tables_unverified"],1)
        self.assertEqual(result["distinct_verified_clip_targets"],2)
        self.assertNotIn("private sentinel",repr(result))

    def test_cli_errors_use_fixed_labels_only(self):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(links.main([str(self.root),str(self.root/"private")]),1)
        self.assertEqual(out.getvalue(),'{"status":"original_animator_dependency_inventory_unverified"}\n')
