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
from .cuphead_startup_prefab_source import bound_resource,lookup_boot_resource,resource_prefab
from .cuphead_transform_list_proof import GAME,at,exact_body

SCOPE=((GAME,"",FX),("Assembly-CSharp","",FX))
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


def prove(md,game,image):
    route_proof(md,game)
    keys,_,_=render_proof(md,game,image)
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
    return keys,bound_resource(md,game)


def select_group(scene,prefab):
    found=[x for x in (*scene,*prefab) if tuple(x["script"]) in SCOPE]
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
    source,pointer=lookup_boot_resource(resources.manager_trees(),prefab_key)
    _,owners,_=resource_prefab(resources,source,pointer)
    prefab_rows=tuple(dict(component=c["scope"],owner=o["scope"],script=c["script"],site=1)
                      for o in owners for c in o["components"] if c["kind"]=="MonoBehaviour")
    return select_group(scene_rows,prefab_rows)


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


def main(argv=None):
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("installation",type=Path)
    parser.add_argument("methods",type=Path)
    parser.add_argument("--private-receipt",type=Path,required=True)
    args=parser.parse_args(argv)
    try:
        with phase("managed_route"):
            import UnityPy
            data=data_directory(args.installation)
            asm=data/"Managed"/GAME
            need(asm.is_file() and not asm.is_symlink(),"managed_route")
            image=file_sha(asm)
            metadata=Metadata(asm)
            try:
                required,prefab=prove(metadata,read_methods(args.methods,GAME),image)
            finally:
                metadata.close()
        with phase("effect_site"):
            resources=Resources(data,UnityPy.load)
            roots={p.name:file_sha(p) for p in (*resources.manager_paths,data/"level0")}
            row=inventory(resources,data,prefab)
        payload,shader,camera,sources=read_effect(resources,data,row)
        with phase("shader_layout"):
            shape=shader_layout(resources.read(shader),required)
            _,reader=resources.reader(shader)
            need(type(reader.byte_size) is int and 0<reader.byte_size<=32*1024*1024,"shader_extent")
            raw=reader.get_raw_data()
            need(type(raw) is bytes and len(raw)==reader.byte_size,"shader_extent")
        with phase("source_stability"):
            merge_sources(sources,roots)
            need(image==file_sha(asm) and all(file_sha(data/name)==digest for name,digest in sources.items()),
                 "source_stability")
        with phase("private_receipt"):
            receipt=dict(schema="cuphead-original-opening-shader-v1",image=image,site=row["site"],
                         component=row["component"],camera=camera,shader=shader,sha256=sha256(raw).hexdigest(),
                         sources=sources,shape=shape,authored=payload)
            exclusive_write(args.private_receipt,json.dumps(receipt,allow_nan=False).encode("utf-8")+b"\n")
    except ShaderSourceError as error:
        print(f"Original opening FX shader: phase={error}; gpu_draw=false")
        return 1
    print(f"Original opening FX shader: subshaders={shape['subshaders']} passes={sum(shape['passes'])} "
          f"declared_properties={shape['declared_cil_properties']}; gpu_draw=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
