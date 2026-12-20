"""Prove the original BlurGamma.OnRenderImage lowering and emit its private binding."""
from hashlib import sha256

from .cuphead_boot_settings_source import layout, raw_layout
from .cuphead_collision_layout import blob, table_name, type_name
from .cuphead_level_scene_lookup_arm import GAME_SHA
from .cuphead_transform_list_proof import at, exact_body, exact_method

CALLS={
    0x635:("Graphics","Blit","00020112813d1280c1"),
    0x636:("Texture","get_width","200008"),
    0x637:("Texture","get_height","200008"),
    0x4f0:("Mathf","Pow","00020c0c0c"),
    0x638:("Vector4",".ctor","2004010c0c0c0c"),
    0x639:("Material","SetVector","2002010e1180a1"),
    0x625:("Texture","set_filterMode","200101118211"),
    0x63a:("RenderTexture","get_format","200011815d"),
    0x63b:("RenderTexture","GetTemporary","00041280c108080811815d"),
    0x63c:("Graphics","Blit","00040112813d1280c1124d08"),
    0x63d:("RenderTexture","ReleaseTemporary","0001011280c1"),
}
EDGES={1:0x0600523c,5:0x0a000635,8:0x0a000636,11:0x0a000637,27:0x06000f19,
       28:0x0400183e,34:0x0a000637,43:0x06000f19,44:0x06000f26,52:0x040016c1,
       53:0x70019679,55:0x040016be,59:0x040016be,64:0x06000f19,65:0x06000f27,
       67:0x0a0004f0,69:0x0a000638,70:0x0a000639,73:0x0a000625,75:0x0a000636,
       77:0x0a000637,80:0x0a00063a,81:0x0a00063b,86:0x040016c1,88:0x0a00063c,
       91:0x06000f19,92:0x06000f26,114:0x040016c1,116:0x0a00063c,118:0x0a00063d}

def need(ok):
    if not ok:
        raise ValueError("opening_blur_original_render_unverified")

def prove(md,methods,digest):
    need(digest==GAME_SHA)
    tables=md.game.net.mdtables
    for owner,rid,name,sig,fp,edges,branches in (
        (0x3df,0xd4d,"OnRenderImage","2002011280c11280c1",
         "dd41cdf0ec57c2f3e22cadf0c79ceb23a68423e994a9b0ba41f0043040a28149",
         EDGES,{2:7,17:22,21:23,46:51,96:101,99:106,100:111,105:111,110:111}),
        (0x41d,0xf26,"get_filter","2000118f80",
         "2f50a5c7dbb2df55b30efe67c3d2c6ae7e57f1a1fed67974e34ee48dfc4d753e",{},{}),
        (0x41d,0xf27,"get_Brightness","20000c",
         "6146cb6ad7d28a2e589ae55ab5989a324ec16a4df65ed97d804eeab734fe3ead",
         {1:0x06000f2a,3:0x04001852},{}),
    ):
        code,_=exact_body(md.game,methods,owner,rid,name,sig,edges=edges,branches=branches)
        need(sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==fp)
    exact_method(tables,0xce1,0x523c,"CheckResources","200002")
    for r,(decl,name,sig) in CALLS.items():
        ref=at(tables,"MemberRef",r)
        decl="UnityEngine."+decl
        need(table_name(ref.Class)=="TypeRef" and type_name(ref.Class.row)==decl and
             str(ref.Name)==name and blob(ref.Signature).hex()==sig)
        _,target,module=md.resolve_ref(tables,ref.Class.row)
        need(module=="UnityEngine.CoreModule" and any(str(m.row.Name)==name for m in target.MethodList))
    name=getattr(md.game.net.user_strings.get(EDGES[53]&0xffffff),"value",None)
    need(type(name) is str and name.isascii() and name.isidentifier() and 0<len(name)<=64 and
         name==methods[0x06000d4d]["instructions"][53]["operand"]["value"])
    offset,width=layout(raw_layout(md,methods,digest))["overscan"]
    need(width==4)
    return name,offset

def emit(name,offset):
    need(type(name) is str and name.isascii() and name.isidentifier() and 0<len(name)<=64 and
         type(offset) is int and 0<=offset<=52 and offset%4==0)
    words=",".join(str(ord(c))+"u" for c in name)
    return ('#include "cuphead_opening_blur_render.h"\n'
            f'static const uint16_t key[]={{{words}}};\n'
            'const CupOpeningBlurRenderBinding cup_original_opening_blur_render_binding='
            f'{{key,{len(name)}u,{offset}u}};\n').encode("ascii")
