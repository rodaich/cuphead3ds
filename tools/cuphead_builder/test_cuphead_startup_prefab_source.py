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

    def test_linked_member_resolves_distinct_type_tokens_without_name_only_match(self):
        from tools.cuphead_builder.cuphead_boot_engine_member import exact_linked_member
        S=SimpleNamespace
        method=S(Name="get_gameObject",Signature=bytes.fromhex("20001280f0"),Flags=S(mdStatic=False))
        decl=S(TypeNamespace="UnityEngine",TypeName="Component",MethodList=[S(row=method)])
        call_decl=S(TypeNamespace="UnityEngine",TypeName="Component")
        game_object=S(TypeNamespace="UnityEngine",TypeName="GameObject")
        call_game_object=S(TypeNamespace="UnityEngine",TypeName="GameObject")
        decl_edge=S(table=S(name="TypeRef"),row=call_decl)
        m=S(Class=decl_edge,Name=method.Name,Signature=bytes.fromhex("20001249"))
        caller=S(MemberRef=S(rows=[None]*(0x15c-1)+[m]),TypeRef=S(rows=[None]*17+[call_game_object]))
        core=S(MethodDef=S(rows=[None]*(0x360-1)+[method]),
               TypeDef=S(rows=[None]*59+[game_object]))
        linked={id(call_decl):decl,id(call_game_object):game_object}
        md=S(resolve_ref=lambda table,ref:(core,linked[id(ref)],"UnityEngine.CoreModule"))
        def prove():
            return exact_linked_member(md,caller,0x0a00015c,"UnityEngine.Component","get_gameObject","20001249",False)
        self.assertTrue(prove())
        method.Signature=m.Signature
        self.assertFalse(prove())
        method.Signature=bytes.fromhex("20001280f0")
        linked[id(call_game_object)]=copy.copy(game_object)
        self.assertFalse(prove())

    def test_activation_references_bind_only_to_typed_prefab_slots(self):
        root=("resources.assets",1)
        src=("resources.assets",3)
        dest=("child.assets",17)
        nodes=graph_nodes()
        nodes[src]["references"].append(ref("/rewired",17,"MonoBehaviour","child.assets"))
        owners=[
            {"scope":root,"components":[{"scope":src,"script":("Assembly-CSharp.dll","","Cuphead")}]},
            {"scope":("child.assets",4),"components":[{"scope":dest,"script":("Assembly-CSharp.dll","Rewired","InputManager")}]},
        ]
        expected={"rewired":("Rewired","InputManager",0x02000c59)}
        self.assertEqual(p.activation_links(resources(nodes),owners,expected),
                         [{"field":"rewired","type_tag":0x02000c59,"owner":1,"component":0}])
        with self.assertRaisesRegex(p.StartupPrefabError,"activation_target_outside_tree"):
            p.activation_links(resources(nodes),owners[:1],expected)
        owners[1]["components"][0]["script"]=("Foreign.dll","Rewired","InputManager")
        with self.assertRaisesRegex(p.StartupPrefabError,"activation_target_wrong_script"):
            p.activation_links(resources(nodes),owners,expected)

    def test_all_activation_links_survive_a_one_shot_resolved_reference_stream(self):
        source=("resources.assets",3)
        target_file="child.assets"
        identities={"rewired":("Rewired","InputManager",0x02000c59),
                    "eventSystem":("","CupheadEventSystem",0x02000441),
                    "controlMapper":("Rewired","ControlMapper",0x02000c0d)}
        references=[ref("/m_GameObject",1,"GameObject")]
        components=[]
        for i,(field,(namespace,script,_)) in enumerate(identities.items(),17):
            references.append(ref("/"+field,i,"MonoBehaviour",target_file))
            components.append({"scope":(target_file,i),
                               "script":("Assembly-CSharp.dll",namespace,script)})
        owners=[{"components":[{"scope":source,"script":("Assembly-CSharp.dll","","Cuphead")}]},
                {"components":components}]
        def load_node(*loc):
            self.assertEqual(loc,source)
            return {"status":"script_generated","references":(r for r in references)}
        resource=SimpleNamespace(resolver=SimpleNamespace(load_node=load_node))
        self.assertEqual(p.activation_links(resource,owners,identities),
                         [{"field":field,"type_tag":tag,"owner":1,"component":i}
                          for i,(field,(_,_,tag)) in enumerate(identities.items())])
        references.append(references[1])
        with self.assertRaisesRegex(p.StartupPrefabError,"required_edge_unverified"):
            p.activation_links(resource,owners,identities)

    def test_boot_calls_bind_the_local_component_not_gameobject(self):
        concrete=SimpleNamespace(TypeNamespace="",TypeName="Cuphead",
                                 Flags=SimpleNamespace(tdInterface=False,tdAbstract=False))
        tables=SimpleNamespace(TypeDef=SimpleNamespace(rows=[None]*(0x3ed-1)+[concrete]))
        self.assertIs(p.closed_resource_type(tables,bytes.fromhex("0a01128fb4")),concrete)
        for decoy in ("0a011249","0a01128fb8","0a01128fb400"):
            with self.assertRaisesRegex(p.StartupPrefabError,"startup_prefab_wrong_generic_type"):
                p.closed_resource_type(tables,bytes.fromhex(decoy))

    def test_resource_pointer_must_identify_the_original_component_or_its_root(self):
        nodes=graph_nodes()
        ns=resources(nodes)
        root=("resources.assets",1)
        cup=("resources.assets",3)
        nodes[("resources.assets",67)]={"type":"MonoBehaviour","status":"decoded",
                                      "references":[ref("/m_GameObject",1,"GameObject")]}
        def follow(_,pointer,kind):
            if nodes[pointer]["type"]!=kind:
                raise ValueError("wrong source type")
            return pointer
        ns.follow=follow
        self.assertEqual(p.resource_prefab(ns,root,root)[2],cup)
        self.assertEqual(p.resource_prefab(ns,root,cup)[0],root)
        with self.assertRaisesRegex(p.StartupPrefabError,"startup_prefab_wrong_resource_component"):
            p.resource_prefab(ns,root,("resources.assets",67))

    def test_boot_resource_case_is_ordinal_ascii_and_duplicates_are_rejected(self):
        source=("globalgamemanagers.assets",9)
        key="GameObjects/Cuphead"
        ptr={"m_FileID":1,"m_PathID":2}
        table={"m_Container":[("gameobjects/cuphead",ptr)]}
        self.assertEqual(p.lookup_boot_resource([(source,table)],key),(source,ptr))
        same={"m_Container":[("GameObjects/Cuphead",ptr)]}
        with self.assertRaisesRegex(p.StartupPrefabError,"startup_prefab_resource_duplicate"):
            p.lookup_boot_resource([(source,table),(source,same)],key)
        with self.assertRaisesRegex(p.StartupPrefabError,"startup_prefab_resource_missing"):
            p.lookup_boot_resource([(source,table)],"Cuphead")
        with self.assertRaisesRegex(p.StartupPrefabError,"startup_prefab_resource_missing"):
            p.lookup_boot_resource([(source,table)],"GameObjects/Cuphead.prefab")
        with self.assertRaisesRegex(p.StartupPrefabError,"startup_prefab_resource_missing"):
            p.lookup_boot_resource([(source,table)],"GameObjects\\Cuphead")
        decoy={"m_Container":[("gameobjects/cuphead",ptr),("gameobjectſ/cuphead",None)]}
        self.assertEqual(p.lookup_boot_resource([(source,decoy)],key),(source,ptr))

    def test_production_resolver_edges_are_read_repeatedly_when_binding_hierarchy(self):
        from pathlib import Path
        from tools.cuphead_builder.cuphead_stage_graph import LocalExternalResolver

        file=Path("resources.assets")
        def ptr(pid):
            return {"m_FileID":0,"m_PathID":pid}
        kind={1:"GameObject",2:"Transform",3:"MonoBehaviour",4:"GameObject",5:"Transform",9:"MonoScript"}
        trees={
            1:{"m_Component":[{"component":ptr(2)},{"component":ptr(3)}]},
            2:{"m_GameObject":ptr(1),"m_Father":ptr(0),"m_Children":[ptr(5)]},
            3:{"m_GameObject":ptr(1),"m_Script":ptr(9)},
            4:{"m_Component":[{"component":ptr(5)}]},
            5:{"m_GameObject":ptr(4),"m_Father":ptr(2),"m_Children":[]},
            9:{"m_AssemblyName":"Assembly-CSharp.dll","m_Namespace":"","m_ClassName":"Cuphead"},
        }
        resolver=object.__new__(LocalExternalResolver)
        resolver.paths_by_name={file.name:file}
        resolver.readers={file:{i:SimpleNamespace(parse_as_dict=lambda i=i:trees[i]) for i in trees}}
        resolver.cache={file:kind}
        resolver.external_lists={file:[]}
        resolver.physics_only=False
        resolver.private_animators=None
        api=SimpleNamespace(resolver=resolver,read=lambda source:trees[source[1]])
        pose=p.prefab_node(resolver,(file.name,2))
        self.assertEqual(p.one_ref(pose,"/m_GameObject")["path_id"],1)
        self.assertEqual(p.one_ref(pose,"/m_Father")["status"],"null")
        self.assertEqual(p.numbered(pose,p.CHILD)[0]["path_id"],5)
        rows=p.graph(api,(file.name,1))
        self.assertEqual([row["parent"] for row in rows],[None,0])
        self.assertEqual([row["scope"] for row in rows],[(file.name,1),(file.name,4)])

    def test_authored_spatial_rows_preserve_rect_and_signed_zero(self):
        import os
        from pathlib import Path
        import shlex
        import shutil
        import subprocess
        import tempfile
        from tools.cuphead_builder.cuphead_boot_prefab_spatial import RECT_FIELDS,emit_spatial,spatial_state
        owners=[{"scope":("first",1),"parent":None,
                 "components":[{"kind":"MonoBehaviour","scope":("first",3)},
                               {"kind":"Transform","scope":("first",2)}]},
                {"scope":("second",1),"parent":0,
                 "components":[{"kind":"RectTransform","scope":("second",2)}]}]
        obj={"m_Name":"Café","m_IsActive":True,"m_Layer":7,"m_Tag":2}
        pose={"m_LocalPosition":dict(x=-0.0,y=1.0,z=2.0),
              "m_LocalRotation":dict(x=0.0,y=0.0,z=0.0,w=1.0),
              "m_LocalScale":dict(x=1.0,y=1.0,z=1.0)}
        trees={("first",1):obj,("second",1):dict(obj,m_IsActive=False),("first",2):pose,
               ("second",2):{**pose,**{key:dict(x=-0.0,y=0.5) for key in RECT_FIELDS}}}
        provider=SimpleNamespace(read=lambda node:trees[node])
        rows=spatial_state(provider,owners)
        self.assertEqual(rows[0]["transform_slot"],1)
        self.assertEqual(rows[1]["parent"],0)
        self.assertEqual(rows[0]["pose"][0][0],0x80000000)
        self.assertEqual(rows[1]["rect_words"],[[0x80000000,0x3f000000]]*5)
        self.assertEqual(rows[1]["active"],0)
        generated=emit_spatial(rows)
        self.assertIn(b"0x000000e9u",generated)
        configured=os.environ.get("ARM11_CC")
        compiler=shutil.which("cc")
        cc=shlex.split(configured) if configured else [compiler] if compiler else []
        if cc:
            with tempfile.TemporaryDirectory() as temp:
                unit=Path(temp)/"spatial.c"
                unit.write_bytes(generated)
                subprocess.run([*cc,"-std=c11","-Wall","-Wextra","-Werror","-I",
                                str(Path(__file__).with_name("native")),"-c",str(unit),"-o",
                                str(unit.with_suffix(".o"))],check=True,capture_output=True)
        del trees["second",2]["m_Pivot"]
        with self.assertRaisesRegex(ValueError,"transform_vector_shape"):
            spatial_state(provider,owners)

    def test_enabled_intake_refuses_absent_or_changed_original_header(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from unittest.mock import patch
        from tools.cuphead_builder.cuphead_boot_prefab_behaviours import source_enabled
        with TemporaryDirectory() as d:
            directory=Path(d)
            file=directory/"source.assets"
            file.write_bytes(b"original")
            reader=SimpleNamespace(type=SimpleNamespace(name="MonoBehaviour"))
            scope=(file.name,4)
            resources=SimpleNamespace(reader=lambda key:(file,reader) if key==scope else (None,None))
            owners=[{"components":[{"kind":"Transform"},{"kind":"MonoBehaviour","scope":scope}]}]
            module="tools.cuphead_builder.cuphead_boot_prefab_behaviours"
            with patch(module+".script_header",return_value={"m_Enabled":False}):
                self.assertEqual(source_enabled(owners,resources,directory),[(1,0)])
            with patch(module+".script_header",return_value={}):
                with self.assertRaisesRegex(ValueError,"boot_behaviour_enabled_unverified"):
                    source_enabled(owners,resources,directory)
            with patch(module+".script_header",return_value={"m_Enabled":1}), patch(
                    module+".file_sha",side_effect=["a","b"]):
                with self.assertRaisesRegex(ValueError,"boot_behaviour_source_changed"):
                    source_enabled(owners,resources,directory)

    def test_generated_awake_dispatch_requires_exactly_one_completed_original_call(self):
        import os
        import shutil
        import subprocess
        import tempfile
        from pathlib import Path
        from tools.cuphead_builder.cuphead_boot_prefab_abi import emit_source_clone_awake

        cc=shutil.which("cc")
        if os.name=="nt" or not cc:
            self.skipTest("requires host C compiler")
        fixture=r'''
static unsigned char actor,other,noise;
static unsigned phase,generation=1,mode,called;
static CupBootCloneInvokeCuphead saved;
static void *saved_ticket;
uint32_t cup_rt_generation(void) { return generation; }
int cup_boot_prefab_admit_source_clone(uint32_t g,uint32_t c,unsigned char *const *o,uint32_t n,
    unsigned char *const *p,uint32_t q,const uint8_t *e,uint32_t ne,unsigned char **out)
{
    if (g!=generation || c!=9 || phase || !o || n!=1 || !p || q!=1 || !e || ne!=1) return 0;
    phase=1; *out=&actor; return 1;
}
static int instantiate(void *ctx,unsigned char *asset,unsigned char **out)
{ (void)ctx;(void)asset;(void)out;return 0; }
static int settings(void *ctx,unsigned char **out)
{ (void)ctx;(void)out;return 0; }
CupBootPrefabAwake cup_aot_boot_prefab_awake(unsigned char *receiver,unsigned char *asset,
    CupBootNoiseInstantiate create,void *cx,CupBootSettingsGetData read,void *rx)
{
    if (phase!=2 || receiver!=&actor || asset!=&noise || create!=instantiate || read!=settings ||
        cx!=&phase || rx!=&phase) return CUP_PREFAB_AWAKE_FAULT;
    ++called;
    return mode==4 ? CUP_PREFAB_AWAKE_CONTINUE : CUP_PREFAB_AWAKE_COMPLETE;
}
static int schedule(void *ctx,uint32_t g,unsigned char *receiver,unsigned char *const *o,uint32_t n,
    unsigned char *const *p,uint32_t q,CupBootCloneInvokeCuphead invoke,void *ticket)
{
    if (ctx!=&mode || phase!=1 || g!=generation || receiver!=&actor || !o || n!=1 || !p || q!=1) return 0;
    phase=2;
    saved=invoke; saved_ticket=ticket;
    if (mode==1) return 1;
    if (mode==2) (void)invoke(ticket,&other);
    const int ok=invoke(ticket,receiver);
    if (mode==3) (void)invoke(ticket,receiver);
    if (mode==5) ++generation;
    return mode==4 ? 1 : ok;
}
int main(void)
{
    const CupBootCloneAwakeServices services={
        &noise,instantiate,&phase,settings,&phase,schedule,&mode};
    unsigned char *owners[]={&other},*components[]={&actor};
    const uint8_t excluded[]={0};
    for (mode=0;mode<=5;++mode) {
        phase=called=0;
        unsigned char *out=&other;
        const int ok=cup_boot_prefab_awake_source_clone(generation,9,owners,1,components,1,excluded,1,&services,&out);
        if (ok!=(mode==0) || out!=(ok ? &actor : &other) || called!=(mode!=1 && mode!=2) ||
            saved(saved_ticket,&actor)) return 1+(int)mode;
    }
    return 0;
}
'''
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/"fixture.c"
            binary=Path(tmp)/"fixture"
            source.write_text(emit_source_clone_awake()+fixture,encoding="ascii")
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                            "-I",str(native),str(source),"-o",str(binary)],check=True)
            subprocess.run([str(binary)],check=True)

    def test_clone_fixups_bind_all_three_verified_clr_reference_slots(self):
        import os
        from tools.cuphead_builder.cuphead_boot_prefab_fixups import bind_activation_fixups,emit_fixups
        from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
        def sig(tag):
            coded=(tag&0xffffff)<<2
            return "0612"+bytes((0x80|(coded>>8),coded&255)).hex()
        image="d"*64
        slots=[{"scope":("test.assets",i),"kind":"MonoBehaviour"} for i in (2,4,5,6)]
        layout={"assembly_sha256":image,"object_sizes":{"0x020003ed":16},"fields":{}}
        prefab={"original_assembly_sha256":image,"resource_component":slots[0]["scope"],
                "owners":[{"components":[{"scope":("test.assets",1),"kind":"Transform"},slots[0]]},
                          {"components":[{"scope":("test.assets",3),"kind":"Transform"},*slots[1:],
                                         {"scope":("test.assets",7),"kind":"Canvas"},
                                         {"scope":("test.assets",8),"kind":"CanvasGroup"},
                                         {"scope":("test.assets",9),"kind":"CanvasRenderer"}]}],
                "activation_links":[]}
        for i,(rid,name,tag,_) in enumerate(p.ACTIVATION_FIELDS,1):
            layout["fields"][f"0x{0x04000000|rid:08x}"]=dict(owner_token="0x020003ed",
                symbol="Cuphead::"+name,object_size=16,offset=i*4,signature_hex=sig(tag))
            prefab["activation_links"].append(dict(field=name,owner=1,component=i,type_tag=tag))
        bound=bind_activation_fixups(prefab,layout)
        self.assertEqual(bound[:3],(2,9,1))
        self.assertEqual(bound[4],[(3,0,5),(3,1,6),(3,2,7)])
        wrong=copy.deepcopy(layout)
        wrong["fields"]["0x0400170e"]["offset"]=4
        with self.assertRaisesRegex(ValueError,"invalid_field_slot"):
            bind_activation_fixups(prefab,wrong)
        if not os.getenv("ARM11_CC"):
            return
        from tools.cuphead_builder.cuphead_boot_prefab_spatial import emit_spatial,emit_canvas_view,emit_canvas
        from tools.cuphead_builder.cuphead_boot_prefab_abi import emit,emit_source_structure,execute_source_structure_arm11
        pose=[[0,0,0],[0,0,0,0x3f800000],[0x3f800000]*3]
        spatial=[dict(parent=None,transform_slot=0,active=1,layer=1,tag=0,name="Cup",
                      rect=False,pose=pose,rect_words=[]),
                 dict(parent=0,transform_slot=0,active=0,layer=2,tag=0,name="UI",
                      rect=True,pose=pose,rect_words=[[0x80000000,0],[0x3f800000,0x3f800000],
                            [0xbf800000,0x40000000],[0x3f000000,0x40400000],[0x3f000000,0x3f000000]])]
        canvas_views=[[6,0xffffffff,1,0,1,0,1,2,0,0,0xffff8000,0,0x80000000,0]]
        canvas_catalog={"groups":[[7,[1,0x80000000,1,0,1]]],"renderers":[8]}
        prefab.update(spatial={"rows":spatial},canvas=canvas_catalog,canvas_view=canvas_views)
        report={"owner_count":2,"owner_size":4,"components":[(0,0x02fffffe,4),(0,0x020003ed,16),
                 (1,0x02fffffe,4),(1,0x02000c59,4),(1,0x02000441,4),(1,0x02000c0d,4),
                 (1,0x02ffffe9,56),(1,0x02ffffeb,8),(1,0x02ffffea,4)]}
        with self.assertRaisesRegex(ValueError,"boot_prefab_source_abi_incomplete"):
            emit_source_structure(prefab,{**report,"components":report["components"][:-1]+[None]},
                                  scalar_rows=0,reference_rows=0)
        canvas=emit_canvas_view(canvas_views)+emit_canvas(canvas_catalog)
        source=emit_source_structure(prefab,report,scalar_rows=0,reference_rows=0)
        generated=(emit_spatial(spatial)+canvas).decode("ascii")+emit_fixups(bound)+emit(report)+source
        from tools.cuphead_builder.cuphead_boot_prefab_ui_state import emit as emit_ui,emit_links
        from tools.cuphead_builder.cuphead_prefab_scalar_source import VerifiedScalarRows
        scalar=emit_ui(VerifiedScalarRows(((0x020003ed,16,0,3),),((3,0,0x80000000),),1,0))
        refs=emit_links((((0x02000c59,4,0,0x02fffff9),),((5,0,1),),0))
        authored=emit_source_structure(prefab,report,scalar_rows=1,reference_rows=1)
        execute_source_structure_arm11(generated[:-len(source)]+scalar+refs+authored,
                                       os.environ["ARM11_CC"],owners=2,components=9,
                                       scalar_rows=1,reference_rows=1)
        # Reproduce the original scene's aggregate fresh batch size without
        # reusing its proprietary graph or splitting the transaction.
        large_rows=spatial.copy()
        large_abi=report["components"].copy()
        large_owners=prefab["owners"].copy()
        for i in range(2,61):
            count=3 if i<40 else 4
            large_rows.append({**spatial[0],"parent":0,"name":f"Fixture {i}"})
            large_owners.append({"components":[{"kind":"Transform"}]+[{"kind":"MonoBehaviour"}]*(count-1)})
            large_abi += [(i,0x02fffffe,4)]+[(i,0x02000030,24)]*(count-1)
        self.assertEqual((len(large_owners),len(large_abi)),(61,207))
        large_prefab={**prefab,"owners":large_owners,"spatial":{"rows":large_rows}}
        large_report={**report,"owner_count":61,"components":large_abi}
        large_bound=(61,207,*bound[2:4],[(src+59,slot,dst+59) for src,slot,dst in bound[4]])
        large_scalar=emit_ui(VerifiedScalarRows(((0x020003ed,16,0,3),),((62,0,0x80000000),),1,0))
        large_refs=emit_links((((0x02000c59,4,0,0x02fffff9),),((64,0,1),),0))
        large_source=(emit_spatial(large_rows)+canvas).decode("ascii")+emit_fixups(large_bound)+emit(large_report)
        large_source+=large_scalar+large_refs+emit_source_structure(large_prefab,large_report,
                                                                     scalar_rows=1,reference_rows=1)
        execute_source_structure_arm11(large_source,os.environ["ARM11_CC"],owners=61,components=207,
                                       scalar_rows=1,reference_rows=1)
        from tools.cuphead_builder.cuphead_boot_prefab_abi import (emit_source_clone_admission,emit_source_clone_awake,emit_source_resource_provider)
        from tools.cuphead_builder.cuphead_boot_prefab_behaviours import bind as bind_behaviours,emit as emit_behaviours
        states=[(1,1),(3,0),(4,1),(5,0)]
        with self.assertRaisesRegex(ValueError,"boot_behaviour_incomplete"):
            bind_behaviours({**prefab,"authored_behaviour_enabled":states[:-1]},report)
        with self.assertRaisesRegex(ValueError,"boot_behaviour_enabled_slot"):
            bind_behaviours({**prefab,"authored_behaviour_enabled":[(1,2),*states[1:]]},report)
        behaviours=emit_behaviours(bind_behaviours({**prefab,"authored_behaviour_enabled":states},report))
        execute_source_structure_arm11(generated[:-len(source)]+scalar+refs+authored+behaviours,
            os.environ["ARM11_CC"],owners=2,components=9,scalar_rows=1,reference_rows=1,behaviour_rows=4)
        run_private_arm11(generated+behaviours+emit_source_clone_admission()+emit_source_clone_awake()+emit_source_resource_provider("Fixture/Verified")+r'''
#include "cuphead_boot_prefab_admission.h"
#include "cuphead_boot_prefab_resource_provider.h"
#include "cuphead_boot_resource.h"
#include "cuphead_boot_statics.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
static _Alignas(8) unsigned char arena[2048];
static uint8_t exclusion[9]; /* Controlled fixture input, not original flags. */

/* Deliberate test double for this boundary, NOT original Awake. */
static CupBootPrefabAwake status;
static unsigned calls;
static unsigned char *expected_actor,*expected_transform,*expected_noise,*resource_key;
static unsigned restore_mode,restore_calls;
static uint32_t instantiate_checkpoint;
static int restore(void *context,uint32_t gen,uint32_t checkpoint,unsigned char *prototype,unsigned char *const *owners,
    uint32_t owner_count,unsigned char *const *components,uint32_t count,uint8_t *exclude)
{
    ++restore_calls;
    unsigned char *source_owner=0,*out=0,*source_transform=0;
    if (context!=&restore_mode || gen!=cup_rt_generation() || checkpoint!=instantiate_checkpoint ||
        !cup_rt_payload_allocated_after(components[1],0x020003ed,gen,checkpoint) ||
        cup_rt_payload_allocated_after(prototype,0x020003ed,gen,checkpoint) || !prototype ||
        owner_count!=2 || count!=9 || !owners[0] || prototype==components[1] ||
        !cup_u_read_component_gameobject(prototype,&source_owner) ||
        !(source_transform=cup_u_get_transform(source_owner,CUP_NATIVE_TRANSFORM)) ||
        cup_u_scene_contains_live(gen,prototype,0x020003ed,source_transform) ||
        cup_u_scene_contains_live(gen,components[1],0x020003ed,components[0]) ||
        cup_u_boot_resource_load(resource_key,&out) || cup_u_boot_resource_instantiate(prototype,&out))
        return 0;
    uint32_t active=2u;
    if (!cup_u_read_authored_behaviour_enabled(components[3],&active) || active!=0u ||
        !cup_u_read_authored_behaviour_enabled(components[1],&active) || active!=1u ||
        !cup_u_set_monobehaviour_use_gui_layout(components[1],0))
        return 0;
    expected_actor=components[1];
    expected_transform=components[0];
    for (uint32_t i=0;i<count-(restore_mode==1u);++i) exclude[i]=(uint8_t)(i&1u);
    return 1;
}
static int noise_test(void *context,unsigned char *asset,unsigned char **out)
{ (void)context; (void)asset; (void)out; return 0; }
static int settings_test(void *context,unsigned char **out)
{ (void)context; (void)out; return 0; }
CupBootPrefabAwake cup_aot_boot_prefab_awake(unsigned char *actor,unsigned char *noise,
    CupBootNoiseInstantiate instantiate,void *noise_context,CupBootSettingsGetData get,void *settings_context)
{
    ++calls;
    if (actor!=expected_actor || noise!=expected_noise || instantiate!=noise_test ||
        get!=settings_test || noise_context!=&calls || settings_context!=&status ||
        !cup_u_scene_contains_live(cup_rt_generation(),actor,0x020003ed,expected_transform))
        return CUP_PREFAB_AWAKE_FAULT;
    if (restore_mode && status==CUP_PREFAB_AWAKE_COMPLETE) {
        unsigned char *owner=0;
        if (!cup_u_read_component_gameobject(actor,&owner) || !cup_u_boot_store_current(actor) ||
            !cup_u_scene_membership_mark_persistent(cup_rt_generation(),owner))
            return CUP_PREFAB_AWAKE_FAULT;
    }
    return status;
}

static int dispatch_lifecycle(void *ctx,uint32_t gen,unsigned char *receiver,
    unsigned char *const *owners,uint32_t owner_count,unsigned char *const *components,uint32_t count,
    CupBootCloneInvokeCuphead invoke,void *ticket)
{
    return ctx==&status && gen==cup_rt_generation() && owner_count==2 && count==9 && owners[0] &&
        receiver==components[1] && invoke(ticket,receiver);
}

int main(void)
{
    static unsigned char *owners[2],*components[9];
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t gen=cup_rt_generation(), before=cup_rt_allocation_checkpoint();
    if (!cup_u_scene_membership_open(gen,0,0) || !cup_u_scene_membership_set_complete(gen,1) ||
        !cup_boot_prefab_materialize_source_structure(gen,owners,2,components,9)) return 2;
    unsigned char *value=components[3];
    const uint32_t after=cup_rt_allocation_checkpoint();
    if (cup_boot_prefab_admit_source_clone(gen,after,owners,2,components,9,exclusion,9,&value) ||
        cup_boot_prefab_admit_source_clone(gen,before,owners,2,components,9,0,9,&value) ||
        cup_boot_prefab_admit_source_clone(gen,before,owners,2,components,9,exclusion,8,&value) ||
        cup_boot_prefab_admit_source_clone(gen+1,before,owners,2,components,9,exclusion,9,&value) ||
        value!=components[3]) return 3;
    exclusion[8]=2;
    if (cup_boot_prefab_admit_source_clone(gen,before,owners,2,components,9,exclusion,9,&value) ||
        value!=components[3] || cup_u_scene_contains_live(gen,components[1],0x020003ed,components[0]))
        return 4;
    exclusion[8]=1;
    unsigned char *const saved=components[5];
    components[5]=components[4];
    if (cup_boot_prefab_admit_source_clone(gen,before,owners,2,components,9,exclusion,9,&value) ||
        value!=components[3] || cup_u_scene_contains_live(gen,components[1],0x020003ed,components[0]))
        return 5;
    components[5]=saved;
    if (!cup_boot_prefab_admit_source_clone(gen,before,owners,2,components,9,exclusion,9,&value) ||
        value!=components[1] || !cup_u_scene_contains_live(gen,value,0x020003ed,components[0]) ||
        !cup_u_scene_contains_live(gen,components[8],CUP_NATIVE_CANVAS_RENDERER,components[2]) ||
        cup_u_scene_membership_is_persistent(gen,owners[0]))
        return 6; /* Admission alone must not pretend to run original Awake. */
    value=0;
    if (cup_boot_prefab_admit_source_clone(gen,before,owners,2,components,9,exclusion,9,&value) || value)
        return 7;
    for (unsigned i=0;i<=CUP_PREFAB_AWAKE_COMPLETE;++i) {
        if (!cup_rt_bind_arena(arena,sizeof arena)) return 8;
        const uint32_t g=cup_rt_generation(), checkpoint=cup_rt_allocation_checkpoint();
        if (!cup_u_scene_membership_open(g,0,0) || !cup_u_scene_membership_set_complete(g,1) ||
            !cup_boot_prefab_materialize_source_structure(g,owners,2,components,9))
            return 9;
        status=(CupBootPrefabAwake)i;
        expected_actor=components[1];
        expected_noise=expected_transform=components[0];
        const CupBootCloneAwakeServices services={
            components[0],noise_test,&calls,settings_test,&status,dispatch_lifecycle,&status};
        value=components[2];
        if (cup_boot_prefab_awake_source_clone(g,checkpoint,owners,2,components,9,exclusion,9,0,&value) ||
            calls!=i || value!=components[2]) return 10;
        const int ok=cup_boot_prefab_awake_source_clone(g,checkpoint,owners,2,components,9,exclusion,9,&services,&value);
        if (calls!=i+1u || ok!=(i==CUP_PREFAB_AWAKE_COMPLETE) ||
            value!=(ok ? components[1] : components[2])) return 11;
    }
    static const uint16_t exact_key[]={'F','i','x','t','u','r','e','/','V','e','r','i','f','i','e','d'};
    for (restore_mode=1;restore_mode<=3;++restore_mode) {
        if (!cup_rt_bind_arena(arena,sizeof arena)) return 12;
        const uint32_t g=cup_rt_generation();
        if (!cup_u_scene_membership_open(g,0,0) || !cup_u_scene_membership_set_complete(g,1)) return 13;
        expected_noise=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
        const CupBootPrefabResourceServices provider={
            restore,&restore_mode,{expected_noise,noise_test,&calls,settings_test,&status,dispatch_lifecycle,&status}};
        resource_key=cup_rt_intern_string(exact_key,16);
        const unsigned before_calls=calls;
        if (!expected_noise || !resource_key ||
            cup_boot_prefab_bind_source_resource(g,0) ||
            !cup_boot_prefab_bind_source_resource(g,&provider) ||
            cup_boot_prefab_bind_source_resource(g,&provider)) return 14;
        unsigned char *asset=0,*result=expected_noise;
        status=restore_mode==2 ? CUP_PREFAB_AWAKE_CONTINUE : CUP_PREFAB_AWAKE_COMPLETE;
        if (cup_u_boot_resource_load(cup_rt_intern_string(exact_key,15),&asset) ||
            !cup_u_boot_resource_load(resource_key,&asset) || !asset) return 15;
        instantiate_checkpoint=cup_rt_allocation_checkpoint();
        if (cup_u_boot_resource_instantiate(asset,&result)!=(restore_mode==3) ||
            restore_calls!=restore_mode || calls-before_calls!=(restore_mode!=1) ||
            (restore_mode==3 ? result!=expected_actor || result==asset : result!=expected_noise))
            return 15;
        if (restore_mode!=3 && cup_u_boot_resource_load(resource_key,&asset))
            return 16; /* An incomplete provider poisons the original resource operation. */
    }
    return 0;
}
''',os.environ["ARM11_CC"],extra_sources=("cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c",
                    "cuphead_boot_prefab_structure.c","cuphead_boot_prefab_admission.c",
                    "cuphead_managed_string.c","cuphead_unity_scene_view_state.c",
                    "cuphead_scene_membership.c","cuphead_boot_resource.c","cuphead_boot_statics.c",
                    "cuphead_boot_prefab_resource_provider.c"))
        run_private_arm11(generated+r'''
#include "cuphead_boot_prefab_structure.h"
#include "cuphead_managed_string.h"
#include "cuphead_unity_create.h"
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[768];
static CupBootPrefabSpatial invalid_spatial[2];
static uint32_t word(const unsigned char *p) {
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
int main(void)
{
    static CupPrefabComponentSpec components[]={{0,CUP_NATIVE_TRANSFORM,4},{0,0x020003ed,16},
        {1,CUP_NATIVE_TRANSFORM,4},{1,0x02000c59,4},{1,0x02000441,4},{1,0x02000c0d,4},
        {1,CUP_NATIVE_CANVAS,CUP_CANVAS_PAYLOAD_BYTES},
        {1,CUP_NATIVE_CANVAS_GROUP,CUP_CANVAS_GROUP_PAYLOAD_BYTES},
        {1,CUP_NATIVE_CANVAS_RENDERER,CUP_CANVAS_RENDERER_PAYLOAD_BYTES}};
    static unsigned char *out_owners[2],*out[9];
    const CupBootPrefabActivation *a=&cup_boot_prefab_activation;
    if (!cup_rt_bind_arena(arena,sizeof arena) || a->owner_count!=2 || a->component_count!=9 ||
        a->receiver_component_index!=1 || a->activation_count!=3) return 1;
    /* Keep omitted optional fields zero without a freestanding libc call. */
    static CupBootPrefabStructurePlan p={
        .spatial=cup_boot_prefab_spatial,.name_units=cup_boot_prefab_names,
        .owner_payload_bytes=4,.activation=&cup_boot_prefab_activation,
        .components=components,.component_count=9,.canvas=cup_boot_prefab_canvas_views
    };
    p.spatial_count=cup_boot_prefab_spatial_count;
    p.name_count=cup_boot_prefab_name_count;
    if (cup_u_boot_prefab_materialize_structure(cup_rt_generation(),&p,out_owners,out) || out[6] || out_owners[0]) return 6;
    p.canvas_count=cup_boot_prefab_canvas_view_count;
    const CupBootCanvasCatalog valid_catalog={cup_boot_prefab_canvas_groups,1,cup_boot_prefab_canvas_renderer_slots,1};
    p.ui_catalog=&valid_catalog;
    components[4].exact_native_tag=0x020003ee;
    if (cup_u_boot_prefab_materialize_structure(cup_rt_generation(),&p,out_owners,out) || out[1] || out_owners[0]) return 2;
    components[4].exact_native_tag=0x02000441;
    for (unsigned i=0;i<sizeof invalid_spatial;++i)
        ((volatile unsigned char *)invalid_spatial)[i]=((const unsigned char *)cup_boot_prefab_spatial)[i];
    invalid_spatial[1].rect[4][1]=0x7f800000u;
    p.spatial=invalid_spatial;
    if (cup_u_boot_prefab_materialize_structure(cup_rt_generation(),&p,out_owners,out) || out[6] || out_owners[0])
        return 8;
    p.spatial=cup_boot_prefab_spatial;
    static const CupBootCanvasGroupRow bad_group={7,{1,0x7f800000u,1,0,1}};
    CupBootCanvasCatalog bad_catalog={&bad_group,1,cup_boot_prefab_canvas_renderer_slots,1};
    p.ui_catalog=&bad_catalog;
    if (cup_u_boot_prefab_materialize_structure(cup_rt_generation(),&p,out_owners,out) || out[6] || out_owners[0])
        return 11;
    if (cup_boot_prefab_materialize_source_structure(cup_rt_generation(),out_owners,1,out,9) ||
        !cup_boot_prefab_materialize_source_structure(cup_rt_generation(),out_owners,2,out,9)) return 3;
    CupCanvasGroupAuthored group;
    unsigned char *renderer_owner=0;
    if (!cup_u_read_canvas_group(out[7],&group) || group.alpha!=0x80000000u ||
        group.enabled!=1 || group.interactable!=1 || group.blocks_raycasts!=0 || group.ignore_parent_groups!=1 ||
        !cup_u_read_component_gameobject(out[8],&renderer_owner) || renderer_owner!=out_owners[1])
        return 12;
    CupRectAuthoredWords rect;
    if (cup_u_read_authored_rect(out[0],&rect) || !cup_u_read_authored_rect(out[2],&rect) ||
        rect[0][0]!=0x80000000u || rect[2][0]!=0xbf800000u ||
        rect[3][1]!=0x40400000u || rect[4][1]!=0x3f000000u) return 9;
    for (unsigned i=0;i<3;++i)
        if (word(out[1]+4u*(i+1u))!=(uint32_t)(uintptr_t)out[i+3]) return 4;
    const unsigned char *name=0;
    uint32_t length=0;
    if (!cup_u_read_named_gameobject(out_owners[1],&name) ||
        !cup_rt_string_length(name,&length) || length!=2) return 5;
    uint32_t words[CUP_CANVAS_WORD_COUNT];
    const unsigned char *camera=out[6];
    unsigned char *canvas_owner=0;
    if (!cup_u_read_canvas(out[6],&words,&camera) || camera ||
        !cup_u_read_component_gameobject(out[6],&canvas_owner) || canvas_owner!=out_owners[1] ||
        words[0]!=1u || words[5]!=2u || words[8]!=0xffff8000u || words[10]!=0x80000000u)
        return 7;
    if (!cup_u_finalize_destroy(out_owners[1]) || cup_u_read_authored_rect(out[2],&rect)) return 10;
    return 0;
}
''',os.environ["ARM11_CC"],extra_sources=("cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c",
                                        "cuphead_boot_prefab_structure.c","cuphead_managed_string.c",
                                        "cuphead_unity_scene_view_state.c"))

    def test_component_abi_never_emits_a_partial_or_cross_image_plan(self):
        from tools.cuphead_builder.cuphead_boot_prefab_abi import collect,emit
        from tools.cuphead_builder.cuphead_stage_managed_storage import StageStorageError
        digest="b"*64
        script={"kind":"MonoBehaviour","script":("Assembly-CSharp","A","Root")}
        replica={"kind":"MonoBehaviour","script":("Assembly-CSharp.dll","A","Root")}
        inputs={"original_assembly_sha256":digest,"owners":[{"components":[{"kind":"Transform"},script]},
            {"components":[{"kind":"RectTransform"},replica,{"kind":"Canvas"},
                           {"kind":"MonoBehaviour","script":("Other.dll","A","Root")}]}]}
        proof={"abi":"cuphead-arm32-source-component-v1","assembly":"Assembly-CSharp.dll","assembly_sha256":digest,
            "inherits_verified_engine_monobehaviour":True,"namespace":"A","class":"Root",
            "typedef_token":0x02000063,"instance_payload_bytes":24}
        called=[]
        def resolve(key):
            called.append(key)
            return proof
        sizes={"GameObject":4,"Transform":4,"RectTransform":4}
        result=collect(inputs,digest,sizes,resolve)
        self.assertEqual(called,[("Assembly-CSharp.dll","A","Root")])
        self.assertEqual(result["counts"],dict(engine=2,managed=2,engine_unmapped=1,foreign_script=1))
        self.assertEqual(result["components"][3],(1,0x02000063,24))
        self.assertEqual(result["components"][-2:],[None,None])
        with self.assertRaisesRegex(ValueError,"component_plan_incomplete"):
            emit(result)
        inputs["owners"][1]["components"]=inputs["owners"][1]["components"][:2]
        result=collect(inputs,digest,sizes,resolve)
        self.assertIn("cup_boot_prefab_component_abi_count=4u",emit(result))
        bad={**proof,"assembly_sha256":"a"*64}
        with self.assertRaisesRegex(ValueError,"script_identity_mismatch"):
            collect(inputs,digest,sizes,lambda _:bad)
        def unproven(_):
            error=StageStorageError("unsupported_field_signature")
            error.private.update(base_module="Rewired_Core",type_name="Private.Fixture")
            raise error
        result=collect(inputs,digest,sizes,unproven)
        self.assertEqual(result["counts"]["managed_unverified"],2)
        self.assertEqual(result["managed_families"],{"rewired":2,"other_type":2})
        self.assertEqual(result["private_managed_refusals"][0]["type_name"],"Private.Fixture")
        def opaque(_):
            exc=StageStorageError("opaque_value_storage")
            exc.private.update(opaque_origin="linked",opaque_module="Private.Assembly",
                               scope_expected="UnityEngine.Events.UnityEvent`1",scope_actual="Private.Type",
                               scope_proof="prove_ui_nested_event_reference")
            raise exc
        result=collect(inputs,digest,sizes,opaque)
        self.assertEqual(result["managed_families"],{"opaque_linked":2,"opaque_module_other":2,
                         "expected_unity_event1":2,"actual_other":2,"proof_ui_event":2})
        self.assertNotIn("Private",repr(result["managed_families"]))
        self.assertEqual(result["private_managed_refusals"][0]["scope_actual"],"Private.Type")


    def test_original_canvas_renderer_has_no_newer_flag_and_canvas_group_preserves_alpha(self):
        from tools.cuphead_builder.cuphead_boot_prefab_spatial import canvas_authored,emit_canvas
        a,b=("source",1),("source",2)
        owners=[{"components":[{"kind":"CanvasRenderer","scope":a},{"kind":"CanvasGroup","scope":b}]}]
        data={a:{"m_GameObject":{}},b:{"m_GameObject":{},"m_Enabled":1,"m_Alpha":-0.0,
            "m_Interactable":True,"m_BlocksRaycasts":False,"m_IgnoreParentGroups":True}}
        get=SimpleNamespace(read=lambda node:data[node])
        actual=canvas_authored(get,owners)
        self.assertEqual(actual,{"renderers":[0],"groups":[[1,[1,0x80000000,1,0,1]]]})
        self.assertIn(b"0x80000000u",emit_canvas(actual))
        data[a]["m_CullTransparentMesh"]=False
        with self.assertRaisesRegex(ValueError,"wrong_renderer_schema"):
            canvas_authored(get,owners)
        del data[a]["m_CullTransparentMesh"]
        data[b]["m_Alpha"]=float("inf")
        with self.assertRaisesRegex(ValueError,"bad_group_alpha"):
            canvas_authored(get,owners)

    def test_canvas_view_preserves_exact_scoped_camera_and_signed_fields(self):
        from tools.cuphead_builder.cuphead_boot_prefab_spatial import (
            CANVAS_FLAGS,canvas_view_authored,emit_canvas_view,
        )
        scene=("scene",1)
        tree={"m_GameObject":{},"m_Camera":{"m_FileID":1,"m_PathID":7},
              "m_RenderMode":1,"m_AdditionalShaderChannelsFlag":-1,"m_SortingLayerID":-2,
              "m_SortingOrder":-32768,"m_TargetDisplay":-128,"m_PlaneDistance":-0.0,
              "m_SortingBucketNormalizedSize":0.5,**dict.fromkeys(CANVAS_FLAGS,False)}
        tree["m_Enabled"]=1
        owners=[{"components":[{"kind":"Camera","scope":("scene",7)},
                               {"kind":"Canvas","scope":scene},
                               {"kind":"Camera","scope":("shared",7)}]}]
        def follow(source,pointer,kind):
            self.assertEqual((source,pointer,kind),(scene,{"m_FileID":1,"m_PathID":7},"Camera"))
            return ("shared",7)
        get=SimpleNamespace(read=lambda _:tree,follow=follow)
        rows=canvas_view_authored(get,owners)
        self.assertEqual(rows,[[1,2,1,0,0,0,0,1,0xffffffff,0xfffffffe,0xffff8000,
                                0xffffff80,0x80000000,0x3f000000]])
        self.assertIn(b"0x80000000u",emit_canvas_view(rows))
        with self.assertRaisesRegex(ValueError,"camera_not_in_clone"):
            canvas_view_authored(get,[{"components":owners[0]["components"][:2]}])
        tree["m_Camera"]={"m_FileID":0,"m_PathID":0}
        self.assertEqual(canvas_view_authored(get,owners)[0][1],0xffffffff)
        tree["m_Camera"]["m_FileID"]=1
        with self.assertRaisesRegex(ValueError,"camera_null_scope"):
            canvas_view_authored(get,owners)
        tree["m_Camera"]["m_FileID"]=0
        tree["m_SortingOrder"]=32768
        with self.assertRaisesRegex(ValueError,"signed_width"):
            canvas_view_authored(get,owners)
        tree["m_SortingOrder"]=0
        tree["m_PlaneDistance"]=float("nan")
        with self.assertRaisesRegex(ValueError,"canvas_float"):
            canvas_view_authored(get,owners)
