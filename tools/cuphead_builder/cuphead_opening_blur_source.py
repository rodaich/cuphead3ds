"""Private projection of the original opening camera's authored BlurGamma."""
from hashlib import sha256

from .cuphead_stage_graph import script_header, generate_script_payload
from .cuphead_stage_view_state import f32_word
from .cuphead_start_fx_shader_source import source_digests, merge_sources, file_sha
from .cuphead_dialoguer_resource import ManagedScriptSchemas


def source(resources, data, forest, *, with_shader=False):
    rows = [(c["scope"], o["scope"]) for o in forest["owners"] for c in o["components"]
            if c.get("script") in (("Assembly-CSharp.dll","","BlurGamma"),("Assembly-CSharp","","BlurGamma"))]
    if len(rows)!=1:
        raise ValueError("opening_blur_source_scope")
    comp, owner = rows[0]
    path, obj = resources.reader(comp)
    header = script_header(obj)
    script = resources.follow(comp,header["m_Script"],"MonoScript")
    before=source_digests(resources,(comp,owner,script))
    if resources.follow(comp,header["m_GameObject"],"GameObject")!=owner:
        raise ValueError("opening_blur_source_owner")
    required={"blurSize","blurIterations","blurShader"}
    try:
        tree=obj.read_typetree(check_read=True)
        if not required<=tree.keys():
            raise ValueError("opening_blur_source_stripped")
    except (ValueError,KeyError,TypeError):
        r=resources.resolver
        tree, keys=generate_script_payload(obj,header,r.cache[path],r.external_lists[path],
                                           r.readers[path],r,ManagedScriptSchemas(data))
        if not required<=set(keys):
            raise ValueError("opening_blur_source_fields")
    if any(tree.get(k)!=v for k,v in header.items()):
        raise ValueError("opening_blur_source_header")
    iterations=tree["blurIterations"]
    if type(iterations) is not int or not -(1<<31)<=iterations<(1<<31):
        raise ValueError("opening_blur_source_iterations")
    shader=resources.follow(comp,tree["blurShader"],"Shader")
    merge_sources(before,source_digests(resources,(shader,)))
    _, shader_reader=resources.reader(shader)
    if type(shader_reader.byte_size) is not int or not 0<shader_reader.byte_size<=32*1024*1024:
        raise ValueError("opening_blur_shader_extent")
    raw=shader_reader.get_raw_data()
    shader_tree=resources.read(shader) if with_shader else None
    if type(raw) is not bytes or len(raw)!=shader_reader.byte_size or any(file_sha(data/name)!=digest for name,digest in before.items()):
        raise ValueError("opening_blur_source_unstable")
    binding=f32_word(tree["blurSize"]),iterations & 0xffffffff,sha256(raw).digest()
    return (binding,shader_tree) if with_shader else binding


def emit(record):
    size,count,key=record
    if (any(type(x) is not int or not 0<=x<=0xffffffff for x in (size,count))
        or type(key) is not bytes or len(key)!=32 or not any(key)):
        raise ValueError("opening_blur_source_record")
    words=",".join(str(v) for v in key)
    return (f'#include "cuphead_opening_blur_source.h"\n'
            f'const CupOpeningBlurSource cup_original_opening_blur_source='
            f'{{{size}u,{count}u,{{{words}}}}};\n').encode("ascii")
