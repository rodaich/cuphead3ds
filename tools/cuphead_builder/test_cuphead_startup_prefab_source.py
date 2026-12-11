import copy
from types import SimpleNamespace
import unittest

from tools.cuphead_builder import cuphead_startup_prefab_source as p


def ref(field,pid,kind,external=None):
    base=dict(field=field,path_id=pid,target_type=kind,status="resolved_local")
    if external:
        base.update(status="resolved_external",target_file=external)
    return base


def graph_nodes():
    def node(kind,*refs):
        return dict(type=kind,status="decoded",references=list(refs))
    return {
        ("resources.assets",1):node("GameObject",ref("/m_Component/0/component",2,"Transform"),
            ref("/m_Component/1/component",3,"MonoBehaviour")),
        ("resources.assets",2):node("Transform",ref("/m_GameObject",1,"GameObject"),
            dict(field="/m_Father",path_id=0,status="null"),ref("/m_Children/0",5,"RectTransform","child.assets")),
        ("resources.assets",3):node("MonoBehaviour",ref("/m_GameObject",1,"GameObject"),
            ref("/m_Script",9,"MonoScript","scripts.assets")),
        ("child.assets",4):node("GameObject",ref("/m_Component/0/component",5,"RectTransform")),
        ("child.assets",5):node("RectTransform",ref("/m_GameObject",4,"GameObject"),
            ref("/m_Father",2,"Transform","resources.assets")),
    }


def resources(nodes,script=None):
    scripts={("scripts.assets",9):script or
             dict(m_AssemblyName="Assembly-CSharp.dll",m_Namespace="",m_ClassName="Cuphead")}
    return SimpleNamespace(resolver=SimpleNamespace(load_node=lambda *loc:nodes[loc]),read=lambda loc:scripts[loc])


class StartupPrefabSourceTests(unittest.TestCase):
    def test_structural_receipt_checks_scoped_root_and_order_without_running_lifecycle(self):
        rows=p.graph(resources(graph_nodes()),("resources.assets",1))
        self.assertEqual([row["scope"] for row in rows],[("resources.assets",1),("child.assets",4)])
        self.assertEqual([row["parent"] for row in rows],[None,0])
        self.assertEqual([row["kind"] for row in rows[0]["components"]],["Transform","MonoBehaviour"])

    def test_rejects_incorrect_type_same_id_wrong_parent_and_sparse_component_order(self):
        nodes=graph_nodes()
        wrong=copy.deepcopy(nodes)
        wrong["child.assets",5]["references"][1]=ref("/m_Father",2,"Transform","other.assets")
        with self.assertRaisesRegex(p.StartupPrefabError,"startup_prefab_wrong_parent_transform"):
            p.graph(resources(wrong),("resources.assets",1))
        wrong=copy.deepcopy(nodes)
        wrong["resources.assets",1]["references"][1]["field"]="/m_Component/2/component"
        with self.assertRaisesRegex(p.StartupPrefabError,"startup_prefab_object_slots_unverified"):
            p.graph(resources(wrong),("resources.assets",1))
        script=dict(m_AssemblyName="Other.dll",m_Namespace="",m_ClassName="Cuphead")
        with self.assertRaisesRegex(p.StartupPrefabError,"startup_prefab_cuphead_component_not_unique_at_root"):
            p.graph(resources(nodes,script),("resources.assets",1))
