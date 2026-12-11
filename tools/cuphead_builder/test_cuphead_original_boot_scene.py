from types import SimpleNamespace as Row
import unittest

from tools.cuphead_builder import cuphead_original_boot_scene as boot


def edge(field,pid,kind,status="resolved_local",**extra):
    return dict(field=field,path_id=pid,status=status,target_type=kind,**extra)


def fake_scene():
    return {"scene":{"build_index":0,"serialized_level":"level0"},"serialized_file":"level0",
            "graph_issues":[],"objects":[
        dict(type="GameObject",path_id=4,fields={"m_IsActive":False},
             references=[edge("/m_Component/1/component",10,"MonoBehaviour")]),
        dict(type="MonoBehaviour",path_id=10,fields={"m_Enabled":0},status="script_header",
             references=[edge("/m_GameObject",4,"GameObject"),
                         edge("/m_Script",99,"MonoScript","resolved_external",target_file="sharedassets0.assets")])]}


def table(name,entries):
    return Row(name=name,rows=entries)


def index(name,record):
    return Row(table=table(name,[]),row=record)


def method(name,signature=b"\x20\x00\x01",static=False):
    return Row(Name=name,Signature=signature,Flags=Row(mdStatic=static,mdAbstract=False),
               ImplFlags=Row(miManaged=True,miIL=True),Rva=1)


class OriginalBootSceneTests(unittest.TestCase):
    def test_boot_uses_exact_scene_and_bidirectional_component_slot(self):
        graph=fake_scene()
        script=("Assembly-CSharp","Example","Bootstrap")
        sources={("sharedassets0.assets",99):script,("level0",99):("Other","Wrong","Wrong")}
        (item,)=boot.script_rows(graph,sources)
        self.assertEqual(item["script"],script)
        self.assertEqual(item["enabled"],0)
        self.assertIs(item["owner_active"],False)
        graph["scene"]["build_index"]=12
        with self.assertRaisesRegex(boot.BootSceneError,"boot_scene_wrong_player_build_index"):
            boot.script_rows(graph,sources)
        graph["scene"]["build_index"]=0
        graph["objects"][0]["references"].clear()
        with self.assertRaisesRegex(boot.BootSceneError,"boot_scene_unbound_script_slot"):
            boot.script_rows(graph,sources)

    def test_missing_script_scope_stays_unbound_rather_than_using_local_id(self):
        graph=fake_scene()
        script_edge=graph["objects"][1]["references"][1]
        script_edge.pop("target_type")
        script_edge["status"]="unresolved_external"
        (item,)=boot.script_rows(graph,{("level0",99):("Assembly-CSharp","Example","Bootstrap")})
        self.assertIsNone(item["script"])

    def test_lifecycle_candidates_pin_raw_methods_without_faking_dispatch(self):
        base_awake=method("Awake")
        derived_awake=method("Awake")
        coroutine=method("Start",b"\x20\x00\x12\x05")
        base=Row(TypeNamespace="Example",TypeName="Base",MethodList=[Row(row=base_awake)],Extends=None)
        derived=Row(TypeNamespace="Example",TypeName="Bootstrap",MethodList=[Row(row=derived_awake),Row(row=coroutine)],
                    Extends=index("TypeDef",base))
        types=Row(TypeDef=table("TypeDef",[base,derived]),MethodDef=table("MethodDef",[base_awake,derived_awake,coroutine]))
        resolve=boot.type_methods(types)
        status,items=resolve(("Assembly-CSharp","Example","Bootstrap"))
        self.assertEqual(status,"game_type_found")
        self.assertEqual([x["method"] for x in items],[0x06000002,0x06000003,0x06000001])
        self.assertEqual([x["plain_instance_void"] for x in items],[True,False,True])
        self.assertEqual(resolve(("Other.dll","Example","Bootstrap")),("external_assembly",[]))

    def test_runtime_init_candidate_requires_exact_unity_scope_and_static_void(self):
        hook=method("Initialize",b"\x00\x00\x01",True)
        ref=Row(TypeNamespace="UnityEngine",TypeName="RuntimeInitializeOnLoadMethodAttribute")
        ctor=Row(Class=index("TypeRef",ref),Name=".ctor",Signature=b"\x20\x00\x01")
        attr=Row(Parent=index("MethodDef",hook),Type=index("MemberRef",ctor),Value=b"\x01\x00\x00\x00")
        types=Row(MethodDef=table("MethodDef",[hook]),CustomAttribute=table("CustomAttribute",[attr]))
        resolver=lambda *_:(None,None,"UnityEngine.CoreModule")
        self.assertEqual(boot.managed_startup_hooks(types,resolver)[0]["method"],0x06000001)
        with self.assertRaisesRegex(boot.BootSceneError,"boot_scene_runtime_init_wrong_scope"):
            boot.managed_startup_hooks(types,lambda *_:(None,None,"Other.Module"))
        hook.Flags.mdStatic=False
        with self.assertRaisesRegex(boot.BootSceneError,"boot_scene_runtime_init_wrong_method"):
            boot.managed_startup_hooks(types,resolver)
