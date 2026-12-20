"""Bind the original opening image effect to its authored camera and Shader."""
from argparse import ArgumentParser
from contextlib import contextmanager
from hashlib import sha256
import json
import math
import struct
from pathlib import Path

from .cuphead_arm11_aot import read_methods
from .cuphead_collision_layout import Metadata,blob,table_name,type_name
from .cuphead_dialoguer_resource import Resources
from .cuphead_original_boot_scene import file_sha,script_rows
from .cuphead_script_schema import ManagedScriptSchemas
from .cuphead_stage_forest_binding import exclusive_write
from .cuphead_stage_graph import generate_script_payload,script_header,stage_graph
from .cuphead_stage_index import data_directory
from .cuphead_start_fx_initialize_arm import FX
from .cuphead_start_fx_render_arm import prove as render_proof
from .cuphead_first_start_fx_arm import prove as route_proof
from .cuphead_startup_prefab_source import (
    bound_resource,graph,lookup_boot_resource,one_ref,prefab_node,resolve,resource_prefab,
)
from .cuphead_transform_list_proof import GAME,at,exact_body

SCOPE=((GAME,"",FX),("Assembly-CSharp","",FX))
RENDERER="CupheadRenderer"
RENDERER_CAMERA="CupheadRendererCamera"
FIELDS=("shader","intensity","animated","earlyLoopPoint","r","g","b")
ERRORS=(ValueError,KeyError,IndexError,AttributeError,TypeError,OSError,RuntimeError,ImportError)


class ShaderSourceError(ValueError):
    pass


@contextmanager
def phase(label):
    try:
        yield
    except ShaderSourceError:
        raise
    except ERRORS:
        raise ShaderSourceError(label) from None


def need(ok,label):
    if not ok:
        raise ShaderSourceError(label)


def camera_route(md,methods,image):
    """Verify original Awake → Setup → Instantiate of its own cameraPrefab."""
    t=md.game.net.mdtables
    for owner,rid,name,signature in (
        (0x3ed,0x170f,"renderer","0612abe4"),
        (0xaf9,0x49b9,"cameraPrefab","0612abec"),
        (0xaf9,0x49ba,"rendererCamera","0612abec"),
    ):
        cls,field=at(t,"TypeDef",owner),at(t,"Field",rid)
        need(str(field.Name)==name and blob(field.Signature).hex()==signature and
             not field.Flags.fdStatic and sum(x.row is field for x in cls.FieldList)==1,"camera_route_fields")
    owner=at(t,"TypeDef",0xaf9)
    static=at(t,"Field",0x49b8)
    need(str(static.Name)=="Instance" and blob(static.Signature).hex()=="0612abe4" and
         static.Flags.fdStatic and not static.Flags.fdInitOnly and not static.Flags.fdLiteral and
         sum(x.row is static for x in owner.FieldList)==1,"camera_route_fields")
    for rid,cls,name,sig in ((3,"UnityEngine.Object","op_Equality","000202128205128205"),
                              (0x15c,"UnityEngine.Component","get_gameObject","20001249"),
                              (0x16e,"UnityEngine.Object","Destroy","000101128205")):
        m=at(t,"MemberRef",rid)
        need(table_name(m.Class)=="TypeRef" and type_name(m.Class.row)==cls and
             str(m.Name)==name and blob(m.Signature).hex()==sig and
             md.resolve_ref(t,m.Class.row)[2]=="UnityEngine.CoreModule","camera_route_awake")
    need(type_name(owner)==RENDERER and
         type_name(at(t,"TypeDef",0xafb))==RENDERER_CAMERA,"camera_route_fields")
    for tok,name,digest,edges,branches in (
        (0x4411,"Awake","ab1a84d76556bf7f3f60998f6d2b52e6365ce491fddefc8f6c813527d0c1438d",
         {1:0x0600095f,2:0x040049b8,4:0x0a000003,7:0x040049b8,10:0x0a00015c,11:0x0a00016e,14:0x06004413},
         {5:9,8:13}),
        (0x4413,"Setup","9672b765c7241678e47009384750f05a2d9e47d5bde89b9954363bbbb7caac14",
         {2:0x040049b9,3:0x2b0002c7,4:0x040049ba,6:0x040049ba,7:0x06000956,9:0x06000956,
          10:0x0a00041e,12:0x040049ba,13:0x06000956,14:0x06000a17},{}),
    ):
        code,_=exact_body(md.game,methods,0xaf9,tok,name,"200001",edges=edges,branches=branches)
        need(sha256(b"".join(x.get_bytes() for x in code)).hexdigest()==digest,"camera_route_cil")
    spec=at(t,"MethodSpec",0x2c7)
    need(table_name(spec.Method)=="MemberRef" and blob(spec.Instantiation).hex()=="0a0112abec",
         "camera_route_instantiate")
    method=spec.Method.row
    need(str(method.Name)=="Instantiate" and blob(method.Signature).hex()=="1001011e001e00" and
         table_name(method.Class)=="TypeRef" and type_name(method.Class.row)=="UnityEngine.Object",
         "camera_route_instantiate")
    _,engine,module=md.resolve_ref(t,method.Class.row)
    need(module=="UnityEngine.CoreModule" and sum(str(x.row.Name)=="Instantiate" and
         blob(x.row.Signature).hex()=="1001011e001e00" and x.row.Flags.mdStatic for x in engine.MethodList)==1,
         "camera_route_instantiate")

    from .cuphead_playerinput_layout import playerinput_layout_from_metadata
    from .cuphead_stage_managed_storage import RawStorage
    canonical=(playerinput_layout_from_metadata(md,image),)
    raw=RawStorage(md,image)
    storage=raw.build((GAME,"",RENDERER),canonical)
    size=storage["object_sizes"]["0x02000af9"]
    offsets=[]
    for token in ("0x040049b9","0x040049ba"):
        f=storage["fields"][token]
        ref=storage["reference_slot_shapes"][token]
        need(f["owner_token"]=="0x02000af9" and f["signature_hex"]=="0612abec" and
             ref["width"]==4 and ref["raw_type_token"]=="0x02000afb" and f["offset"]%4==0 and 0<=f["offset"]<=size-4,"camera_route_layout")
        offsets.append(f["offset"])
    need(offsets[0]!=offsets[1],"camera_route_layout")
    prefix=at(t,"TypeDef",0x35c)
    need(type_name(prefix)=="AbstractMonoBehaviour" and all(
         table_name(cls.Extends)=="TypeDef" and cls.Extends.row is prefix
         for cls in (owner,at(t,"TypeDef",0xafb))),"camera_cache_inheritance")
    for rid,name,sig,body_hash,edges,branches in (
        (0x955,"get_baseTransform","2000120d","4abe7c659fec55dc7123a50f25883b98a063a815f663db732bcac43acaf636e9",
         {1:0x0a00017f},{}),
        (0x956,"get_transform","2000120d","66551117baf8f25d60bf46b7ae36a6bc64ec694f116c424b44857d4d2a151187",
         {1:0x0400142a,5:0x06000955,6:0x04001429,9:0x0400142a,11:0x04001429},{2:10}),
        (0x95f,"Awake","200001","d0d58ab1f941cccc2918f1718f5e048404ea99ec4e6c99be909cd45c662d55f9",
         {2:0x0a000429},{}),
    ):
        code,_=exact_body(md.game,methods,0x35c,rid,name,sig,edges=edges,branches=branches)
        need(sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==body_hash and
             bool(at(t,"MethodDef",rid).Flags.mdVirtual)==(rid==0x95f),"camera_cache_body")
    for rid,cls,name,sig in ((0x17f,"UnityEngine.Component","get_transform","2000120d"),
                              (0x429,"UnityEngine.MonoBehaviour","set_useGUILayout","20010102")):
        m=at(t,"MemberRef",rid)
        need(table_name(m.Class)=="TypeRef" and type_name(m.Class.row)==cls and
             str(m.Name)==name and blob(m.Signature).hex()==sig and
             md.resolve_ref(t,m.Class.row)[2]=="UnityEngine.CoreModule","camera_cache_body")
    x,y=(storage["fields"][token] for token in ("0x04001429","0x0400142a"))
    pbytes=storage["object_sizes"]["0x0200035c"]
    need(x["owner_token"]==y["owner_token"]=="0x0200035c" and
         x["signature_hex"]=="06120d" and y["signature_hex"]=="0602" and
         storage["reference_slot_shapes"]["0x04001429"]["width"]==4 and
         x["offset"]%4==0 and 0<=x["offset"]<=pbytes-4 and 0<=y["offset"]<pbytes and
         not x["offset"]<=y["offset"]<x["offset"]+4,"camera_cache_layout")
    cuphead=raw.build((GAME,"","Cuphead"),canonical)
    field=cuphead["fields"]["0x0400170f"]
    shape=cuphead["reference_slot_shapes"]["0x0400170f"]
    csize=cuphead["object_sizes"]["0x020003ed"]
    coff=field["offset"]
    need(field["owner_token"]=="0x020003ed" and field["signature_hex"]=="0612abe4" and
         field["object_size"]==csize and shape["width"]==4 and shape["raw_type_token"]=="0x02000af9" and
         4<=csize<=65532 and csize%4==0 and coff%4==0 and 0<=coff<=csize-4,"camera_cuphead_layout")
    return (size,*offsets),(pbytes,x["offset"],y["offset"]),(csize,coff)


def mono_identity(resources,component):
    candidate=prefab_node(resources.resolver,component)
    need(candidate["type"]=="MonoBehaviour","camera_prefab_script")
    script,_=resolve(component,one_ref(candidate,"/m_Script"),{"MonoScript"})
    ident=resources.read(script)
    return tuple(ident.get(k) for k in ("m_AssemblyName","m_Namespace","m_ClassName")),script


def match_script(identity,name):
    return tuple(identity) in ((GAME,"",name),("Assembly-CSharp","",name))


def camera_prefab(resources,owners,startup):
    with phase("camera_renderer_pointer"):
        source=prefab_node(resources.resolver,startup)
        renderer,_=resolve(startup,one_ref(source,"/renderer"),{"MonoBehaviour"})
        components=[c for o in owners for c in o["components"]]
        slots=[i for i,c in enumerate(components) if c["scope"]==renderer and
               c.get("script") and match_script(c["script"],RENDERER)]
        cslots=[i for i,c in enumerate(components) if tuple(c["scope"])==startup and
                c.get("script") and match_script(c["script"],"Cuphead")]
        need(len(slots)==len(cslots)==1 and slots[0]!=cslots[0],"camera_renderer_pointer")
    with phase("camera_prefab_pointer"):
        n=prefab_node(resources.resolver,renderer)
        camera,_=resolve(renderer,one_ref(n,"/cameraPrefab"),{"MonoBehaviour"})
        signature,script=mono_identity(resources,camera)
        need(match_script(signature,RENDERER_CAMERA),"camera_prefab_script")
        c=prefab_node(resources.resolver,camera)
        root,_=resolve(camera,one_ref(c,"/m_GameObject"),{"GameObject"})
        before=source_digests(resources,(startup,renderer,camera,script,root))
    with phase("camera_prefab_hierarchy"):
        forest=graph(resources,root,root_script=RENDERER_CAMERA)
        need(sum(tuple(x["scope"])==camera for x in forest[0]["components"])==1,
             "camera_prefab_hierarchy")
        merge_sources(before,source_digests(resources,[o["scope"] for o in forest]+
                      [x["scope"] for o in forest for x in o["components"]]))
    return {"renderer":renderer,"camera_component":camera,"root":root,"owners":forest,"sources":before,
            "startup_slot":(len(owners),len(components),slots[0],cslots[0])}


def prove(md,game,image):
    route_proof(md,game)
    keys,_,_=render_proof(md,game,image)
    native_setup=camera_route(md,game,image)
    t=md.game.net.mdtables
    cls=at(t,"TypeDef",0x3e2)
    field=at(t,"Field",0x16cc)
    need(type_name(cls)==FX and str(field.Name)=="shader" and blob(field.Signature)==bytes.fromhex("0612809d")
         and field.Flags.fdPublic and not (field.Flags.fdNotSerialized or field.Flags.fdStatic
                                          or field.Flags.fdInitOnly)
         and sum(e.row is field for e in cls.FieldList)==1,"shader_field")
    ref=at(t,"TypeRef",0x27)
    core,shader,module=md.resolve_ref(t,ref)
    need(type_name(ref)=="UnityEngine.Shader" and type_name(shader)=="UnityEngine.Shader" and
         module=="UnityEngine.CoreModule","shader_field")
    exact_body(md.game,game,0x3e2,0xd56,"CheckResources","200002",
               edges={7:0x040016cc,9:0x040016cd,11:0x040016cd})
    return keys,bound_resource(md,game),native_setup


def select_group(scene,prefab,instanced_camera=()):
    found=[x for x in (*scene,*prefab,*instanced_camera) if tuple(x["script"]) in SCOPE]
    need(len(found)==1,"effect_site")
    return found[0]


def inventory(resources,data,prefab_key):
    identities={}
    scene=stage_graph(data,"0",generate_script_fields=True,private_scene_scripts=identities)
    root=data/"level0"
    resolver=resources.resolver
    need(root.is_file() and not root.is_symlink() and len(resolver.entries.get("level0",()))==1 and
         resolver._load(root) is not None,"startup_scene")
    resolver.paths_by_name[root.name]=root
    scene_scripts=script_rows(scene,identities)
    need(all(r["script"] for r in scene_scripts),"startup_scene")
    scene_rows=tuple(dict(component=(root.name,r["component_path_id"]),
                          owner=(root.name,r["owner_path_id"]),script=r["script"],site=0) for r in scene_scripts)
    with phase("startup_prefab"):
        source,pointer=lookup_boot_resource(resources.manager_trees(),prefab_key)
        _,owners,startup=resource_prefab(resources,source,pointer)
    def entries(forest,site):
        return tuple(dict(component=c["scope"],owner=o["scope"],script=c["script"],site=site)
                     for o in forest for c in o["components"] if c["kind"]=="MonoBehaviour")
    authored=camera_prefab(resources,owners,startup)
    selected=select_group(scene_rows,entries(owners,1),entries(authored["owners"],2))
    return selected,authored


def source_digests(resources,nodes):
    result={}
    for node in nodes:
        path,_=resources.reader(node)
        checksum=file_sha(path)
        need(result.setdefault(path.name,checksum)==checksum,"source_stability")
    return result


def merge_sources(known,additional):
    for name,digest in additional.items():
        need(known.setdefault(name,digest)==digest,"source_stability")


def authored_words(tree):
    def word(value):
        need(type(value) is float and math.isfinite(value),"effect_value")
        return struct.unpack("<I",struct.pack("<f",value))[0]
    animated,early=tree["animated"],tree["earlyLoopPoint"]
    need(type(animated) in (bool,int) and animated in (0,1) and type(early) is int and
         -(1<<31)<=early<(1<<31),"effect_value")
    colors=[]
    for name in ("r","g","b"):
        vec=tree[name]
        need(type(vec) is dict and set(vec)=={"x","y"},"effect_value")
        colors.append((word(vec["x"]),word(vec["y"])))
    return {"intensity":word(tree["intensity"]),"animated":int(animated),"early":early,"channels":colors}


def read_effect(resources,data,record):
    r=resources.resolver
    component,owner=(record[k] for k in ("component","owner"))
    with phase("effect_payload"):
        path,obj=resources.reader(component)
        header=script_header(obj)
        script=resources.follow(component,header["m_Script"],"MonoScript")
        identity=resources.read(script)
        need(tuple(identity.get(k) for k in ("m_AssemblyName","m_Namespace","m_ClassName")) in SCOPE and
             resources.follow(component,header["m_GameObject"],"GameObject")==owner,"effect_lineage")
        before=source_digests(resources,(component,owner,script))
        try:
            tree=obj.read_typetree(check_read=True)
            need(all(k in tree for k in FIELDS),"effect_fields")
        except ERRORS:
            tree,keys=generate_script_payload(obj,header,r.cache[path],r.external_lists[path],
                                             r.readers[path],r,ManagedScriptSchemas(data))
            need(all(k in keys for k in FIELDS),"effect_fields")
        need(isinstance(tree,dict) and all(tree.get(k)==v for k,v in header.items()),"effect_lineage")
    with phase("camera_link"):
        camera=[]
        for item in resources.read(owner)["m_Component"]:
            pointer=item["component"]
            ref=resources.resolve_pointer(owner,pointer)
            need(ref["status"] in ("resolved_local","resolved_external"),"camera_link")
            if ref.get("target_type")=="Camera":
                camera.append(resources.follow(owner,pointer,"Camera"))
        need(len(camera)==1 and resources.follow(camera[0],resources.read(camera[0])["m_GameObject"],
                                               "GameObject")==owner,"camera_link")
        merge_sources(before,source_digests(resources,camera))
    with phase("shader_pointer"):
        shader=resources.follow(component,tree["shader"],"Shader")
        merge_sources(before,source_digests(resources,(shader,)))
    with phase("effect_value"):
        return authored_words(tree),shader,camera[0],before


def shader_layout(tree,required):
    need(isinstance(tree,dict),"shader_layout")
    parsed=tree.get("m_ParsedForm")
    need(isinstance(parsed,dict),"shader_layout")
    props=parsed.get("m_PropInfo",{}).get("m_Props")
    subshaders=parsed.get("m_SubShaders")
    need(type(props) is list and len(props)<=512 and type(subshaders) is list and
         0<len(subshaders)<=64,"shader_layout")
    names=[p["m_Name"] for p in props]
    need(all(type(n) is str and 0<len(n)<=256 for n in names) and len(set(names))==len(names),"shader_properties")
    passes=[s["m_Passes"] for s in subshaders]
    need(all(type(p) is list and 0<len(p)<=64 and all(isinstance(x,dict) for x in p) for p in passes),
         "shader_passes")
    # Uniforms set by CIL but not exposed in ShaderLab's Properties block
    # need bytecode verification; don't declare them missing or synthesize them.
    matched=tuple(k for k in required if k in names)
    return {"subshaders":len(subshaders),"passes":tuple(map(len,passes)),"declared_cil_properties":len(matched),
            "properties":tuple(names),"required":tuple(required)}
def emit_setup_layout(layout,cache):
    need(type(layout) is tuple and len(layout)==3 and all(type(x) is int for x in layout),
         "camera_route_layout")
    size,source,dest=layout
    need(8<=size<=65532 and size%4==0 and 0<=source<=size-4 and 0<=dest<=size-4 and
         source!=dest and (source|dest)%4==0,"camera_route_layout")
    need(type(cache) is tuple and len(cache)==3 and all(type(v) is int and 0<=v<=65532 for v in cache),
         "camera_cache_layout")
    return ('#include "cuphead_opening_camera_instance.h"\n'
            '#include "cuphead_boot_camera_reset.h"\n'
            '#include "cuphead_object_arena.h"\n'
            '#include "cuphead_unity_objects.h"\n'
            'const CupBootRendererSetupLayout cup_original_opening_renderer_setup_layout={'+
            ",".join(f"{x}u" for x in layout)+"};\n"+
            "const CupBootRendererCacheLayout cup_original_opening_renderer_cache_layout={"+
            ",".join(f"{x}u" for x in cache)+"};\n"+r'''
typedef struct {
    CupOpeningCameraInstance *instance;
    void *context;
    int (*parent)(void *,unsigned char *,unsigned char *);
} PrivateCameraSetup;

static int clone_original_camera(void *ctx,unsigned char *asset,unsigned char **out)
{
    return cup_opening_camera_instantiate(((PrivateCameraSetup *)ctx)->instance,asset,out);
}

static int cached_original_transform(void *ctx,unsigned char *receiver,uint32_t virt,unsigned char **out)
{
    (void)ctx;
    return cup_boot_renderer_transform_cached(&cup_original_opening_renderer_cache_layout,receiver,virt,out);
}

static int parent_original_camera(void *ctx,unsigned char *child,unsigned char *parent)
{
    PrivateCameraSetup *s=ctx;
    return s->parent(s->context,child,parent);
}

int cup_original_opening_renderer_awake(CupOpeningCameraInstance *instance,
    CupBootRendererAwakeState *awake,unsigned char *receiver,void *context,
    int (*parent)(void *,unsigned char *,unsigned char *),int (*destroy)(void *,unsigned char *))
{
    const uint32_t generation=cup_rt_generation();
    if (!generation || !instance || instance->owner!=instance || instance->generation!=generation ||
        instance->busy || instance->failed || !awake || !parent || !destroy)
        return 0;
    PrivateCameraSetup c={instance,context,parent};
    const CupBootRendererSetupServices setup={&c,clone_original_camera,cached_original_transform,
        parent_original_camera,cup_boot_camera_reset_original};
    const CupBootRendererAwakeServices hooks={context,cup_boot_renderer_base_awake,destroy,&setup};
    return cup_boot_renderer_awake_original(awake,&cup_original_opening_renderer_setup_layout,&hooks,receiver);
}
''').encode("ascii")


def emit_camera_asset_slot(startup_slot,camera_component,cuphead_layout):
    """Keep the exact scoped prefab PPtr in the private generated unit."""
    import re
    owners,count,slot,cslot=startup_slot
    csize,coff=cuphead_layout
    name,path=camera_component
    need(all(type(x) is int for x in (owners,count,slot,cslot,csize,coff)) and
         0<owners<=count<=512 and 0<=slot<count and 0<=cslot<count and slot!=cslot,
         "camera_asset_slot")
    need(4<=csize<=65532 and csize%4==0 and 0<=coff<=csize-4 and coff%4==0,"camera_cuphead_layout")
    need(type(name) is str and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]{0,127}",name) and
         type(path) is int and -(1<<63)<=path<(1<<63) and path!=0,"camera_asset_pointer")
    return f'''static uint32_t camera_reference(const unsigned char *p)
{{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}}

int cup_original_opening_bind_camera_asset(uint32_t generation,unsigned char *const *owners,
    uint32_t owner_count,unsigned char *const *components,uint32_t component_count,
    CupOpeningCameraAssetResolve resolve,void *context,unsigned char **out)
{{
    const uint64_t path=UINT64_C(0x{path & ((1<<64)-1):016x});
    if (!resolve || !out || owner_count!={owners}u || component_count!={count}u ||
        !cup_u_match_registered_forest(generation,owners,owner_count,components,component_count))
        return 0;
    unsigned char *renderer=components[{slot}u],*cuphead=components[{cslot}u],*asset=0;
    const CupBootRendererSetupLayout *layout=&cup_original_opening_renderer_setup_layout;
    if (!cup_rt_matches_payload(renderer,CUP_BOOT_RENDERER,layout->renderer_bytes) ||
        !cup_rt_matches_payload(cuphead,0x020003edu,{csize}u) ||
        resolve(context,"{name}",(uint32_t)path,(uint32_t)(path>>32),&asset)!=1 ||
        !cup_u_match_registered_forest(generation,owners,owner_count,components,component_count) ||
        components[{slot}u]!=renderer || components[{cslot}u]!=cuphead ||
        !cup_rt_matches_payload(renderer,CUP_BOOT_RENDERER,layout->renderer_bytes) ||
        !cup_rt_matches_payload(cuphead,0x020003edu,{csize}u) ||
        cup_rt_typeof(asset)!=CUP_BOOT_RENDERER_CAMERA ||
        cup_u_is_known_component(asset,CUP_BOOT_RENDERER_CAMERA))
        return 0;
    unsigned char *field=renderer+layout->camera_prefab_offset;
    unsigned char *owner_field=cuphead+{coff}u;
    const uint32_t prior=camera_reference(field),owner_prior=camera_reference(owner_field);
    if ((prior && prior!=(uint32_t)(uintptr_t)asset) ||
        (owner_prior && owner_prior!=(uint32_t)(uintptr_t)renderer) ||
        !cup_rt_store_ref(field,asset,CUP_BOOT_RENDERER_CAMERA))
        return 0;
    if (!cup_rt_store_ref(owner_field,renderer,CUP_BOOT_RENDERER)) {{
        if (!prior) (void)cup_rt_store_ref(field,0,CUP_BOOT_RENDERER_CAMERA);
        return 0;
    }}
    *out=asset;
    return 1;
}}
'''.encode("ascii")


def verify_native_camera_setup(layout,cache,cc):
    from .cuphead_player_template_native import run_private_arm11
    need(type(layout) is tuple and len(layout)==3 and
         all(type(x) is int and 0<=x<=65532 for x in layout),"camera_setup_arm11")
    fixture=Path(__file__).with_name("native")/"cuphead_boot_renderer_setup_test.c"
    raw=fixture.read_text(encoding="ascii")
    template="{24u,4u,12u}"
    need(raw.count(template)==1,"camera_setup_arm11")
    program=raw.replace(template,"{"+",".join(f"{x}u" for x in layout)+"}")
    cache_fixture="cache={8u,0u,4u}"
    need(raw.count(cache_fixture)==1,"camera_cache_layout")
    program=program.replace(cache_fixture,"cache={"+",".join(f"{x}u" for x in cache)+"}")
    run_private_arm11(program,cc,extra_sources=("cuphead_boot_renderer_setup.c",))


def main(argv=None):
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("installation",type=Path)
    parser.add_argument("methods",type=Path)
    parser.add_argument("--private-receipt",type=Path,required=True)
    parser.add_argument("--arm11-cc")
    parser.add_argument("--private-setup-source",type=Path)
    parser.add_argument("--private-camera-forest-source",type=Path)
    parser.add_argument("--private-camera-clone-source",type=Path)
    parser.add_argument("--private-grain-source",type=Path)
    parser.add_argument("--private-blur-source",type=Path)
    parser.add_argument("--private-blur-render-binding",type=Path)
    parser.add_argument("--private-blur-dxbc-index",type=Path)
    parser.add_argument("--private-blur-vertex-source",type=Path)
    parser.add_argument("--private-blur-fragment-source",type=Path)
    parser.add_argument("--private-blur-shader-identity-source",type=Path)
    parser.add_argument("--private-blur-draw-bindings",type=Path)
    parser.add_argument("--private-shader-identity-source",type=Path)
    parser.add_argument("--private-dxbc-index",type=Path)
    parser.add_argument("--picasso")
    parser.add_argument("--private-pica-source",type=Path)
    parser.add_argument("--private-fragment-source",type=Path)
    parser.add_argument("--private-cpu-vertex-source",type=Path)
    args=parser.parse_args(argv)
    blur_outputs=(args.private_blur_dxbc_index,args.private_blur_vertex_source,args.private_blur_fragment_source)
    if args.private_blur_render_binding and not args.private_blur_source:
        parser.error("--private-blur-render-binding requires --private-blur-source")
    if any(blur_outputs) and not (all(blur_outputs) and args.private_blur_source):
        parser.error("BlurGamma kernel export requires all three private outputs and the authored BlurGamma source")
    if args.private_blur_draw_bindings and not (all(blur_outputs) and args.private_blur_render_binding):
        parser.error("BlurGamma draw bindings require kernels and the original managed render binding")
    if args.private_blur_shader_identity_source and not (all(blur_outputs) and args.private_camera_clone_source
                                                          and args.private_grain_source):
        parser.error("BlurGamma shader identity requires the kernels, authored grain and camera clone")
    if args.private_camera_clone_source and not args.private_camera_forest_source:
        parser.error("--private-camera-clone-source requires --private-camera-forest-source")
    if args.private_shader_identity_source and not (args.private_grain_source and args.private_dxbc_index
                                                      and args.private_fragment_source and args.private_cpu_vertex_source):
        parser.error("--private-shader-identity-source requires the same grain and CPU pass exports")
    if args.private_cpu_vertex_source and not args.private_dxbc_index:
        parser.error("--private-cpu-vertex-source requires --private-dxbc-index")
    if args.private_fragment_source and not args.private_dxbc_index:
        parser.error("--private-fragment-source requires --private-dxbc-index")
    if args.private_pica_source and not (args.picasso and args.private_dxbc_index):
        parser.error("--private-pica-source requires --picasso and --private-dxbc-index")
    try:
        with phase("managed_route"):
            import UnityPy
            data=data_directory(args.installation)
            asm=data/"Managed"/GAME
            need(asm.is_file() and not asm.is_symlink(),"managed_route")
            image=file_sha(asm)
            metadata=Metadata(asm)
            try:
                original_methods=read_methods(args.methods,GAME)
                required,prefab,(setup,cache,cuphead_layout)=prove(metadata,original_methods,image)
                if args.private_camera_clone_source and args.private_grain_source:
                    from .cuphead_opening_camera_lifecycle import prove as prove_lifecycle
                    prove_lifecycle(metadata,original_methods,image)
                if args.private_blur_source:
                    from .cuphead_start_fx_resources_arm import prove as prove_blur_layout
                    prove_blur_layout(metadata,original_methods,image)
                    if args.private_blur_render_binding:
                        from . import cuphead_opening_blur_render as blur_render
                        blur_state=blur_render.prove(metadata,original_methods,image)
                        blur_key=blur_state[0]
                        blur_binding=blur_render.emit(*blur_state)
            finally:
                metadata.close()
        if args.arm11_cc:
            with phase("camera_setup_arm11"):
                verify_native_camera_setup(setup,cache,args.arm11_cc)
            print("Original opening renderer setup: arm11=true services=fixture gpu_draw=false")
        with phase("effect_site"):
            resources=Resources(data,UnityPy.load)
            roots={p.name:file_sha(p) for p in (*resources.manager_paths,data/"level0")}
            row,camera_source=inventory(resources,data,prefab)
        payload,shader,camera,sources=read_effect(resources,data,row)
        camera_forest=None
        if args.private_camera_forest_source:
            from .cuphead_opening_camera_forest import emit,plan
            with phase("camera_forest_affinity"):
                camera_forest=plan(camera_source["owners"],camera_source["camera_component"],
                                   row,camera,resources.read(camera))
        with phase("shader_layout"):
            shader_tree=resources.read(shader)
            shape=shader_layout(shader_tree,required)
            _,reader=resources.reader(shader)
            need(type(reader.byte_size) is int and 0<reader.byte_size<=32*1024*1024,"shader_extent")
            raw=reader.get_raw_data()
            need(type(raw) is bytes and len(raw)==reader.byte_size,"shader_extent")
        with phase("source_stability"):
            merge_sources(sources,roots)
            merge_sources(sources,camera_source["sources"])
            need(image==file_sha(asm) and all(file_sha(data/name)==digest for name,digest in sources.items()),
                 "source_stability")
        with phase("private_receipt"):
            receipt=dict(schema="cuphead-original-opening-shader-v1",image=image,site=row["site"],
                         component=row["component"],camera=camera,shader=shader,sha256=sha256(raw).hexdigest(),
                         sources=sources,shape=shape,authored=payload,
                         renderer=camera_source["renderer"],camera_prefab=camera_source["camera_component"],
                         camera_prefab_root=camera_source["root"],camera_prefab_owners=len(camera_source["owners"]),
                         setup_layout=setup,cache_layout=cache,cuphead_renderer_layout=cuphead_layout)
            exclusive_write(args.private_receipt,json.dumps(receipt,allow_nan=False).encode("utf-8")+b"\n")
            if args.private_blur_source:
                from .cuphead_opening_blur_source import source as blur_source, emit as emit_blur
                with phase("blur_source"):
                    if all(blur_outputs):
                        from UnityPy.helpers.CompressionHelper import decompress_lz4
                        from .cuphead_opening_blur_kernels import lower as lower_blur, emit as emit_blur_kernels
                        from .cuphead_opening_native_execution import verify_blur
                        record,blur_tree=blur_source(resources,data,camera_source,with_shader=True)
                        passes_blur,routes_blur,vs_blur,ps_blur,stages_blur,links_blur=lower_blur(blur_tree,decompress_lz4)
                        native_v,native_p=emit_blur_kernels(vs_blur,ps_blur,stages_blur,links_blur)
                        if args.arm11_cc:
                            verify_blur(vs_blur,ps_blur,stages_blur,links_blur,args.arm11_cc)
                        bound=dict(schema="cuphead-opening-blur-dxbc-v1",shader=record[2].hex(),
                                   passes=passes_blur,routes=routes_blur,links=links_blur)
                        exclusive_write(args.private_blur_dxbc_index,json.dumps(bound,allow_nan=False).encode("ascii")+b"\n")
                        exclusive_write(args.private_blur_vertex_source,native_v)
                        exclusive_write(args.private_blur_fragment_source,native_p)
                        if args.private_blur_shader_identity_source:
                            from .cuphead_opening_fx_shader_identity import emit as emit_blur_identity
                            exclusive_write(args.private_blur_shader_identity_source,
                                            emit_blur_identity(record[2].hex(),passes_blur,blur=True))
                        if args.private_blur_draw_bindings:
                            from . import cuphead_opening_blur_draw_bindings as blur_draw
                            draw=blur_draw.build(blur_tree,passes_blur,vs_blur,ps_blur,links_blur,blur_key)
                            exclusive_write(args.private_blur_draw_bindings,blur_draw.emit(draw))
                            print("Original opening BlurGamma draw bindings: passes=4 taps=7 each rendering=false")
                        print("Original opening BlurGamma programs: passes=4 taps=7 per_pass=true rendering=false")
                    else:
                        record=blur_source(resources,data,camera_source)
                    exclusive_write(args.private_blur_source,emit_blur(record))
                    if args.private_blur_render_binding:
                        exclusive_write(args.private_blur_render_binding,blur_binding)
                print("Original opening BlurGamma source: fields=true shader_key=true rendering=false")
            if args.private_grain_source:
                from .cuphead_opening_grain_source import emit as emit_grain,layout as grain_layout
                from .cuphead_playerinput_layout import playerinput_layout_from_metadata
                from .cuphead_stage_managed_storage import RawStorage
                with phase("grain_source_layout"):
                    linked=Metadata(asm)
                    try:
                        canonical=(playerinput_layout_from_metadata(linked,image),)
                        fields=RawStorage(linked,image).build((GAME,"",FX),canonical)
                        private=emit_grain(grain_layout(fields),payload,sha256(raw).digest())
                        need(image==file_sha(asm),"grain_assembly_stability")
                    finally:
                        linked.close()
                    exclusive_write(args.private_grain_source,private)
                print("Original opening grain source: fields=8 shader_key=true awake=false rendering=false")
            if camera_forest is not None:
                exclusive_write(args.private_camera_forest_source,emit(camera_forest))
                print(f"Original opening camera prefab: ancestors={len(camera_forest[1])} typed_state=true rendering=false")
                print("Original opening camera render source: clear=true viewport=true target=true live=false")
                if args.private_camera_clone_source:
                    from .cuphead_opening_camera_forest import clone_plan,emit_clone
                    from .cuphead_playerinput_layout import playerinput_layout_from_metadata
                    from .cuphead_stage_managed_storage import RawStorage
                    with phase("camera_clone_abi"):
                        linked=Metadata(asm)
                        try:
                            raw_storage=RawStorage(linked,image)
                            canonical=(playerinput_layout_from_metadata(linked,image),)
                            def managed(namespace,name):
                                abi=raw_storage.build((GAME,namespace,name),canonical)["authoritative_component"]
                                need(abi["assembly_sha256"]==image and abi["inherits_verified_engine_monobehaviour"],
                                     "camera_clone_abi")
                                return abi["typedef_token"],abi["instance_payload_bytes"]
                            clone=clone_plan(resources,camera_source["owners"],managed)
                            need(image==file_sha(asm) and
                                 all(file_sha(data/name)==digest for name,digest in sources.items()),
                                 "camera_clone_source_stability")
                        finally:
                            linked.close()
                        exclusive_write(args.private_camera_clone_source,emit_clone(camera_forest,clone,bind_grain=bool(args.private_grain_source),
                                       bind_blur=bool(args.private_blur_shader_identity_source)))
                    print(f"Original opening camera clone: owners={len(clone[0])} components={len(clone[2])} awake=false")
            if args.private_setup_source:
                exclusive_write(args.private_setup_source,emit_setup_layout(setup,cache)+
                                emit_camera_asset_slot(camera_source["startup_slot"],camera_source["camera_component"],cuphead_layout))
    except ShaderSourceError as error:
        print(f"Original opening FX shader: phase={error}; gpu_draw=false")
        return 1
    print(f"Original opening FX shader: subshaders={shape['subshaders']} passes={sum(shape['passes'])} "
          f"declared_properties={shape['declared_cil_properties']}; gpu_draw=false")
    if args.private_dxbc_index:
        from UnityPy.helpers.CompressionHelper import decompress_lz4
        from .cuphead_opening_dxbc import variant_map
        try:
            passes=variant_map(shader_tree,decompress_lz4)
            from .cuphead_opening_shader_bindings import bind
            try:
                bindings=bind(shader_tree,passes,required)
            except (ValueError,KeyError,TypeError,IndexError) as error:
                code=str(error)
                suffixes=("names","scope","row","duplicate","type","properties","passes","variant")
                safe=code if code in {"opening_shader_binding_"+x for x in suffixes} else "opening_shader_binding_shape"
                print(f"Original opening shader binding: phase={safe}; gpu_draw=false")
                bindings=None
            else:
                print(f"Original opening shader binding: properties={len(required)-len(bindings['unresolved'])}/"
                      f"{len(required)}; gpu_draw=false")
            from .cuphead_opening_shader_registers import opening_registers
            try:
                registers=opening_registers(passes)
            except ValueError as error:
                safe=str(error)
                if safe not in {"opening_register_"+suffix for suffix in
                    ("extent","operand","slot","model","declaration","duplicate","undeclared")}:
                    safe="opening_register_shape"
                print(f"Original opening shader registers: phase={safe}; gpu_draw=false")
                registers=None
            else:
                stages=[row for shader_pass in registers for variants in shader_pass.values() for row in variants]
                print(f"Original opening shader registers: stages={len(stages)} "
                      f"sample_sites={sum(len(row['samples']) for row in stages)}; gpu_draw=false")
            texture_routes=None
            if registers is not None:
                from .cuphead_opening_texture_routes import opening_texture_routes
                try:
                    texture_routes=opening_texture_routes(shader_tree,passes,registers)
                except (ValueError,KeyError,TypeError,IndexError):
                    print("Original opening texture routes: phase=opening_texture_route_shape; gpu_draw=false")
                else:
                    sites=[site for shader_pass in texture_routes for stages in shader_pass.values()
                           for row in stages for site in row["sites"]]
                    resolved=sum(site["route"] is not None for site in sites)
                    reasons=sorted({site["unresolved"] for site in sites if site["unresolved"]})
                    print(f"Original opening texture routes: samples={resolved}/{len(sites)} "
                          f"unresolved={','.join(reasons) or 'none'}; gpu_draw=false")
            from .cuphead_opening_vertex_ir import lower_vertex,reference_fixture,unknown_opcodes
            vertex_plans=[]
            pending_opcodes=set()
            for shader_pass in passes:
                plans=[]
                for variant in shader_pass["progVertex"]:
                    pending_opcodes.update(unknown_opcodes(variant))
                    try:
                        plan=lower_vertex(variant)
                        reference_fixture(plan)
                    except ValueError as error:
                        refusal=str(error)
                        allow=("model","mask","source_selection","source_index","buffer","source_register",
                               "modifier","budget","instruction","declaration","global_flags","return",
                               "opcode","controls","destination","output","float_domain","node")
                        if refusal not in {"opening_vertex_"+suffix for suffix in allow}:
                            refusal="opening_vertex_operand"
                        plans.append(dict(entry=variant["entry_index"],phase=refusal,plan=None))
                    else:
                        plans.append(dict(entry=variant["entry_index"],phase=None,plan=plan))
                vertex_plans.append(plans)
            tested=[row for stage in vertex_plans for row in stage]
            phases=sorted({row["phase"] for row in tested if row["phase"] is not None})
            print(f"Original opening vertex reference: passed={sum(row['plan'] is not None for row in tested)}/"
                  f"{len(tested)} phases={','.join(phases) or 'none'} inputs=fixture gpu_draw=false")
            print("Original opening unsupported vertex opcode IDs: "+
                  (",".join(map(str,sorted(pending_opcodes)[:32])) or "none"))
            from .cuphead_opening_pixel_ir import lower_pixel,pixel_fixture,unknown_pixel_opcodes
            pixel_plans=[]
            pixel_unknown=set()
            for n,shader_pass in enumerate(passes):
                plans=[]
                for k,program in enumerate(shader_pass["progFragment"]):
                    pixel_unknown.update(unknown_pixel_opcodes(program))
                    try:
                        plan=lower_pixel(program,None if texture_routes is None else
                                         texture_routes[n]["progFragment"][k])
                        pixel_fixture(plan)
                    except (ValueError,KeyError,TypeError,IndexError) as error:
                        refusal=str(error)
                        safe={"opening_vertex_"+s for s in ("opcode","sample_route","sample_type",
                              "declaration","instruction","controls","model","float_domain","source_register",
                              "destination","output","global_flags","source_selection","source_index")}
                        safe.add("opening_pixel_identity")
                        plans.append(dict(phase=refusal if refusal in safe else "opening_pixel_shape",plan=None))
                    else:
                        plans.append(dict(phase=None,plan=plan,shader_sha256=program["shader_sha256"]))
                pixel_plans.append(plans)
            pixels=[row for stage in pixel_plans for row in stage]
            pixel_phases=sorted({row["phase"] for row in pixels if row["phase"] is not None})
            print(f"Original opening pixel reference: passed={sum(row['plan'] is not None for row in pixels)}/"
                  f"{len(pixels)} phases={','.join(pixel_phases) or 'none'} inputs=fixture gpu_draw=false")
            print("Original opening unsupported pixel opcode IDs: "+(",".join(map(str,sorted(pixel_unknown))) or "none"))
            fragment_buffer_routes=None
            if args.private_fragment_source:
                from .cuphead_opening_fragment_c import emit_fragment_pack
                try:
                    native_fragment=emit_fragment_pack([row["plan"] for row in pixels],
                        shader_digests=[row.get("shader_sha256") for row in pixels])
                except ValueError:
                    print("Original opening native fragment: generated=false gpu_draw=false")
                else:
                    from .cuphead_opening_sample_routes import emit_sample_routes
                    try:
                        sample_source,sample_count=emit_sample_routes([row["plan"] for row in pixels],required)
                    except ValueError:
                        sample_source=b""
                        print("Original opening active sample routes: phase=unresolved gpu_draw=false")
                    else:
                        print(f"Original opening active sample routes: sites={sample_count} gpu_draw=false")
                    from .cuphead_opening_fragment_constants import fragment_routes,emit_routes
                    try:
                        fragment_buffer_routes=fragment_routes(shader_tree,passes,registers,pixel_plans,required)
                        constant_source=emit_routes(fragment_buffer_routes)
                    except (ValueError,KeyError,TypeError,IndexError):
                        constant_source=b""
                        print("Original opening fragment constant routes: phase=unresolved gpu_draw=false")
                    else:
                        total=sum(len(stage) for stage in fragment_buffer_routes)
                        owned=sum(row["material_key"] is not None for stage in fragment_buffer_routes for row in stage)
                        print(f"Original opening fragment constant routes: passes=3 words={total} "
                              f"material={owned} external={total-owned} gpu_draw=false")
                    exclusive_write(args.private_fragment_source,native_fragment+sample_source+constant_source)
                    print("Original opening native fragment: generated=true gpu_draw=false")
            from .cuphead_opening_shader_io import opening_links
            try:
                io_links=opening_links(passes)
            except ValueError as error:
                refusal=str(error)
                if refusal not in {"opening_shader_io_"+s for s in ("format","link","system","variant")}:
                    refusal="opening_shader_io_shape"
                print(f"Original opening shader I/O: phase={refusal}; gpu_draw=false")
                io_links=None
            else:
                print(f"Original opening shader I/O: passes={len(io_links)} "
                      f"links={sum(len(row['links']) for row in io_links)}; gpu_draw=false")
            if args.private_cpu_vertex_source:
                from .cuphead_opening_vertex_cpu import emit_cpu_vertices
                try:
                    cpu_vertices=emit_cpu_vertices(
                        [rows[0]["plan"] for rows in vertex_plans],
                        [rows[0]["plan"] for rows in pixel_plans],
                        [stage["progVertex"][0] for stage in passes],io_links or [],
                        bind_identity=bool(args.private_shader_identity_source))
                except (ValueError,KeyError,TypeError,IndexError) as error:
                    safe={"opening_vertex_cpu_"+why for why in
                          ("prerequisite","position","varying","interpolation","identity")}
                    reason=str(error) if str(error) in safe else "opening_vertex_cpu_shape"
                    print(f"Original opening CPU vertices: phase={reason} gpu_draw=false")
                else:
                    exclusive_write(args.private_cpu_vertex_source,cpu_vertices)
                    if args.private_shader_identity_source:
                        from .cuphead_opening_fx_shader_identity import emit as emit_identity
                        need(args.private_fragment_source.is_file(),"opening_shader_identity_fragment")
                        exclusive_write(args.private_shader_identity_source,emit_identity(receipt["sha256"],passes))
                    print("Original opening CPU vertices: generated=true gpu_draw=false")
                    if args.arm11_cc:
                        from .cuphead_opening_native_execution import verify
                        try:
                            verify([rows[0]["plan"] for rows in vertex_plans],
                                   [rows[0]["plan"] for rows in pixel_plans],
                                   [stage["progVertex"][0] for stage in passes],io_links,args.arm11_cc)
                        except (ValueError,RuntimeError,ImportError) as error:
                            sentinel=getattr(error,"fixture_exit",None)
                            safe=str(error) if str(error) in {
                                "private_player_arm11_compile_unavailable","private_player_arm11_compile_failed",
                                "private_player_arm11_invalid_elf","private_player_arm11_execution_failed",
                                "opening_vertex_float_domain"} else "opening_execution_unverified"
                            category=("vertex" if sentinel in (10,11,12) else
                                      "fragment" if sentinel in (20,21,22) else "boundary")
                            print(f"Original opening native shader execution: phase={safe} stage={category} gpu_draw=false")
                        else:
                            print("Original opening native shader execution: passes=3 arm11=true inputs=fixture gpu_draw=false")
            from .cuphead_opening_rdef import bind_vertex_buffers
            from .cuphead_opening_unity_constants import bind_unity_vertex_buffers
            authored_passes=shader_tree["m_ParsedForm"]["m_SubShaders"][0]["m_Passes"]
            vertex_buffer_routes=[]
            for n,shader_pass in enumerate(passes):
                stage=[]
                for k,shader in enumerate(shader_pass["progVertex"]):
                    plan=vertex_plans[n][k]["plan"]
                    refusal=shader["reflection_phase"]
                    routes=None
                    provenance=None
                    scales=None
                    if registers is not None and plan is not None:
                        try:
                            if refusal is None:
                                routes=bind_vertex_buffers(shader,registers[n]["progVertex"][k],plan)
                                provenance="rdef"
                            elif refusal=="opening_rdef_missing":
                                resolved=bind_unity_vertex_buffers(authored_passes[n],shader,
                                                                   registers[n]["progVertex"][k],plan)
                                routes=resolved["routes"]
                                scales=resolved["index_scales"]
                                provenance="unity_2017"
                                refusal=None
                        except (ValueError,KeyError,TypeError,IndexError) as error:
                            code=str(error)
                            safe_phases={"opening_unity_constant_"+suffix for suffix in
                                         ("identity","bindings","buffers","shape","names","no_layout","ambiguous")}
                            safe_phases.update({"opening_rdef_"+suffix for suffix in
                                                ("missing","buffer_read","padding_read")})
                            refusal=code if code in safe_phases else "opening_constant_metadata"
                    stage.append(dict(entry=shader["entry_index"],phase=refusal,routes=routes,
                                      provenance=provenance,index_scales=scales))
                vertex_buffer_routes.append(stage)
            buf_rows=[row for stage in vertex_buffer_routes for row in stage]
            refused=sorted({row["phase"] for row in buf_rows if row["phase"] is not None})
            print(f"Original opening constant routes: stages={sum(row['routes'] is not None for row in buf_rows)}/"
                  f"{len(buf_rows)} unity={sum(row['provenance']=='unity_2017' for row in buf_rows)} phases={','.join(refused) or 'none'} gpu_draw=false")
            pica_vertices=None
            if args.picasso:
                from .cuphead_opening_pica_vertex import assemble,emit_vertex_with_lanes,emit_private_pack
                from .cuphead_opening_uniform_source import emit_material_source,emit_uniform_source
                pica_vertices=[]
                private_programs=[]
                named_passes=[]
                for n,shader_pass in enumerate(passes):
                    vertex=vertex_plans[n]
                    if io_links is None or len(vertex)!=1 or vertex[0]["plan"] is None:
                        pica_vertices.append(dict(phase="opening_pica_prerequisites"))
                        continue
                    try:
                        asm,uniforms,live=emit_vertex_with_lanes(vertex[0]["plan"],shader_pass["progVertex"][0],io_links[n])
                        binary=assemble(asm,args.picasso)
                    except ValueError as error:
                        refusal=str(error)
                        allowed=("signature","position","varying","graph","uniforms","predicate","inputs",
                                 "register_pressure","operation","budget","assembler","binary","float_domain")
                        if refusal not in {"opening_pica_"+suffix for suffix in allowed}:
                            refusal="opening_pica_shape"
                        pica_vertices.append(dict(phase=refusal))
                    else:
                        private_programs.append((binary,uniforms))
                        named_passes.append((uniforms,live,vertex_buffer_routes[n][0]["routes"]))
                        pica_vertices.append(dict(phase=None,sha256=sha256(binary).hexdigest(),
                                                  bytes=len(binary),uniforms=uniforms))
                pica_phases=sorted({row["phase"] for row in pica_vertices if row["phase"] is not None})
                print(f"Original opening PICA vertex binaries: assembled={sum(row['phase'] is None for row in pica_vertices)}/"
                      f"{len(pica_vertices)} phases={','.join(pica_phases) or 'none'} gpu_draw=false")
                if len(named_passes)==3 and io_links is not None and all(
                        len(rows)==1 and rows[0]["plan"] is not None for rows in pixel_plans):
                    from .cuphead_opening_vertex_cpu import vertex_roots
                    from .cuphead_opening_fragment_c import live_indices
                    try:
                        cpu_word_count=0
                        for i,(_uniforms,named_live,routes) in enumerate(named_passes):
                            vs=vertex_plans[i][0]["plan"]
                            roots=vertex_roots(vs,pixel_plans[i][0]["plan"],passes[i]["progVertex"][0],io_links[i])
                            cpu_live=live_indices(vs,roots)
                            words={tuple(op[1:]) for n,op in enumerate(vs["nodes"])
                                   if n in cpu_live and op[0]=="constant"}
                            named={(row["buffer_slot"],row["vector"],row["lane"]) for row in (routes or [])}
                            if not words <= named_live & named:
                                raise ValueError("opening_cpu_vertex_named_word")
                            cpu_word_count+=len(words)
                    except (KeyError,IndexError,TypeError,ValueError):
                        print("Original opening CPU vertex constant coverage: phase=unresolved gpu_draw=false")
                    else:
                        print(f"Original opening CPU vertex constant coverage: passes=3 words={cpu_word_count} gpu_draw=false")
                if args.private_pica_source and len(private_programs)==3:
                    try:
                        named=emit_uniform_source(named_passes)+emit_material_source(required,bindings)
                    except ValueError:
                        print("Original opening named routes: generated=false gpu_draw=false")
                    else:
                        exclusive_write(args.private_pica_source,emit_private_pack(private_programs)+named)
                        print("Original opening named routes: generated=true gpu_draw=false")
                        print("Original opening PICA vertex pack: generated=true gpu_draw=false")
            exclusive_write(args.private_dxbc_index,json.dumps(
                dict(schema="cuphead-opening-dxbc-v3",shader=receipt["sha256"],passes=passes,bindings=bindings,registers=registers,texture_routes=texture_routes,vertex_plans=vertex_plans,pixel_plans=pixel_plans,io_links=io_links,pica_vertices=pica_vertices,vertex_buffer_routes=vertex_buffer_routes,
                     fragment_buffer_routes=fragment_buffer_routes),
                allow_nan=False).encode("utf-8")+b"\n")
        except ValueError as error:
            code=str(error)
            safe=code if code in {"opening_dxbc_"+suffix for suffix in
                ("platform","storage","passes","variant","subprogram_header","subprogram_version",
                 "subprogram_type","subprogram_code","channels","parameter_span","keywords",
                 "header","chunk","shader","instruction_extent","instruction_length",
                 "instruction_extension","instruction_budget","dynamic_linkage")} else "opening_dxbc_shape"
            print(f"Original opening shader bytecode: phase={safe}; gpu_draw=false")
        except (KeyError,IndexError,TypeError,OSError,RuntimeError,struct.error):
            print("Original opening shader bytecode: phase=opening_dxbc_shape; gpu_draw=false")
        else:
            streams=sum(len(stage) for shader_pass in passes for stage in shader_pass.values())
            print(f"Original opening shader bytecode: passes={len(passes)} streams={streams} "
                  "d3d11=true instruction_framing=true gpu_draw=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
