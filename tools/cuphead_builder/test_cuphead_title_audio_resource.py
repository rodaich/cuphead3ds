"""Non-generic original Resources.Load identity and component lineage."""
import os
from pathlib import Path
from types import SimpleNamespace
import unittest

from tools.cuphead_builder import cuphead_title_audio_resource as m


def edge(name,kind,pid,*,source=None):
    return {"field":name,"status":"resolved_external" if source else "resolved_local",
            "target_type":kind,"path_id":pid,"target_file":source}


class Assets:
    def __init__(self,kind="MonoBehaviour",script="StartScreenAudio",namespace=""):
        self.kind=kind
        self.script=script
        self.namespace=namespace
        self.calls=[]
        self.resolver=SimpleNamespace(load_node=self.load)

    def follow(self,source,ptr,kind):
        self.calls.append(kind)
        if kind!=self.kind:
            raise ValueError("unverified target")
        return ("resources.assets",5)

    def load(self,source,pid):
        assert (source,pid)==("resources.assets",5)
        return {"type":"MonoBehaviour","references":iter([
            edge("/m_GameObject","GameObject",7),
            edge("/m_Script","MonoScript",11,source="globalgamemanagers.assets")])}

    def read(self,scope):
        assert scope==("globalgamemanagers.assets",11)
        return {"m_AssemblyName":"Assembly-CSharp","m_Namespace":self.namespace,"m_ClassName":self.script}


class TitleAudioSourceTests(unittest.TestCase):
    def test_resolves_exact_component_and_scoped_script(self):
        r=Assets()
        self.assertEqual(m.resolve_component(r,("globalgamemanagers",1),{}),
                         (("resources.assets",5),("resources.assets",7),("globalgamemanagers.assets",11)))
        self.assertEqual(r.calls,["MonoBehaviour"])

    def test_does_not_convert_gameobject_or_accept_similarly_named_script(self):
        for r,reason in [(Assets("GameObject"),"resource_not_component"),
                         (Assets(script="AudioNoiseHandler"),"component_script"),
                         (Assets(namespace="Decoy"),"component_script")]:
            with self.assertRaisesRegex(m.TitleAudioSourceError,reason):
                m.resolve_component(r,("globalgamemanagers",1),{})
            self.assertEqual(r.calls,["MonoBehaviour"])

    def test_original_start_cil_archive(self):
        if not (root:=os.getenv("CUPHEAD_PRIVATE_AUDIT")):
            self.skipTest("requires original audit")
        folder=Path(root)
        source=next(p for p in (folder/"CUPHEAD-MANAGED-METHODS.jsonl",folder/"methods.jsonl") if p.is_file())
        game=m.read_methods(source,m.GAME)
        row=game[m.START]
        key,name=m.verify_start_archive(row)
        self.assertTrue(key and name)
        with self.assertRaisesRegex(m.TitleAudioSourceError,"original_start_body"):
            m.verify_start_archive(dict(row,local_signature_hex="0700"))
