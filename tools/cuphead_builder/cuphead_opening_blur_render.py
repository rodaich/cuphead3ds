"""Prove the original BlurGamma.OnRenderImage lowering and emit its private binding."""
from hashlib import sha256

from .cuphead_boot_settings_source import layout, raw_layout
from .cuphead_collision_layout import blob, table_name, type_name, rows
from .cuphead_level_scene_lookup_arm import GAME_SHA
from .cuphead_transform_list_proof import at, exact_body, exact_method, same_assembly
from .cuphead_collision_layout import identity
from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
from .cuphead_playerdata_layout import prove_playerdata_layout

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
         "2f50a5c7dbb2df55b30efe67c3d2c6ae7e57f1a1fed67974e34ee48dfc4d753e",
         {0:0x040017bd,4:0x06000e87,5:0x040017ea},{1:4}),
        (0x41d,0xf27,"get_Brightness","20000c",
         "6146cb6ad7d28a2e589ae55ab5989a324ec16a4df65ed97d804eeab734fe3ead",
         {1:0x06000f2a,3:0x04001852},{}),
        (0x41d,0xf2a,"ClampBrightness","200001",
         "8a038158ea17b3cc9f329ff2eb9cf3aa7875f75f60a93f6d296266818f1eeaae",
         {1:0x04001852,6:0x04001852,8:0x04001852,13:0x04001852},{3:7,10:14}),
        (0x40b,0xe87,"get_Data","000012902c",
         "1279618f794c13f90b9b89c7d079fa4151e57d83be3caa436298567f9c697fa3",
         {0:0x06000e83,1:0x06000e88},{}),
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
    for owner,rid,name,sig,is_static in (
        (0x40b,0x17bd,"inGame","0602",True),
        (0x40b,0x17ea,"filter","06118f80",False),
        (0x41d,0x1852,"brightness","060c",False),
    ):
        field=at(tables,"Field",rid)
        need(str(field.Name)==name and blob(field.Signature).hex()==sig and
             field.Flags.fdStatic==is_static and not field.Flags.fdLiteral and
             any(f.row is field for f in at(tables,"TypeDef",owner).FieldList))
    core_pe=md.load(md.directory/"UnityEngine.CoreModule.dll")
    core=core_pe.net.mdtables
    # Engine enum values are a CLR contract, not the byte values of the
    # native sampler ABI. Never infer the RenderTexture format from RGBA rows.
    for enum,values in (
        ("UnityEngine.RenderTextureFormat",{"ARGB32":0}),
        ("UnityEngine.FilterMode",{"Point":0,"Bilinear":1,"Trilinear":2}),
        ("UnityEngine.TextureWrapMode",{"Repeat":0,"Clamp":1,"Mirror":2,"MirrorOnce":3}),
        ("UnityEngine.Rendering.TextureDimension",{"Tex2D":2}),
    ):
        owners=[t for t in rows(core,"TypeDef") if type_name(t)==enum]
        need(len(owners)==1)
        owner=owners[0]
        need(table_name(owner.Extends)=="TypeRef" and type_name(owner.Extends.row)=="System.Enum")
        fields={str(x.row.Name):x.row for x in owner.FieldList}
        need("value__" in fields and blob(fields["value__"].Signature)==b"\x06\x08")
        for key,value in values.items():
            f=fields.get(key)
            const=[c for c in rows(core,"Constant") if table_name(c.Parent)=="Field" and c.Parent.row is f]
            need(f is not None and f.Flags.fdLiteral and len(const)==1 and const[0].Type==8 and
                 blob(const[0].Value)==value.to_bytes(4,"little"))
    pow_method=exact_method(core,0x75,0x9c4,"Pow","00020c0c0c")
    code=CilMethodBody(_DnfileMethodBodyReader(core_pe,pow_method))
    need(not code.exception_handlers and sha256(b"".join(i.get_bytes() for i in code.instructions)).hexdigest()==
        "d2932b139aa1feefc342c4da5d4d1a497e048e5c17c9aa21409fbf93a7879913")
    ref=at(core,"MemberRef",0x77)
    mono=md.load(md.directory/"mscorlib.dll").net.mdtables
    clr=at(mono,"Assembly",1)
    math=[t for t in rows(mono,"TypeDef") if type_name(t)=="System.Math"]
    need(len(math)==1 and table_name(ref.Class)=="TypeRef" and type_name(ref.Class.row)=="System.Math" and
         same_assembly(ref.Class.row.ResolutionScope,clr,"mscorlib") and identity(clr)[-1].hex()=="b77a5c561934e089" and
         str(ref.Name)=="Pow" and blob(ref.Signature).hex()=="00020d0d0d" and
         sum(str(m.row.Name)=="Pow" and blob(m.row.Signature).hex()=="00020d0d0d" and m.row.Flags.mdStatic
             for m in math[0].MethodList)==1)
    name=getattr(md.game.net.user_strings.get(EDGES[53]&0xffffff),"value",None)
    need(type(name) is str and name.isascii() and name.isidentifier() and 0<len(name)<=64 and
         name==methods[0x06000d4d]["instructions"][53]["operand"]["value"])
    settings=layout(raw_layout(md,methods,digest))
    offset,width=settings["overscan"]
    brightness,bwidth=settings["brightness"]
    player=prove_playerdata_layout(md,tables,methods)["fields"]["0x040017ea"]
    need(width==bwidth==4 and player["signature_hex"]=="06118f80" and player["object_size"]==104)
    return name,offset,brightness,player["offset"]

def emit(name,offset,brightness=0,player_filter=0):
    need(type(name) is str and name.isascii() and name.isidentifier() and 0<len(name)<=64 and
         type(offset) is int and 0<=offset<=52 and offset%4==0)
    need(all(type(n) is int and 0<=n<=limit and n%4==0 for n,limit in ((brightness,52),(player_filter,100))))
    words=",".join(str(ord(c))+"u" for c in name)
    return ('#include "cuphead_opening_blur_render.h"\n'
            f'static const uint16_t key[]={{{words}}};\n'
            'const CupOpeningBlurRenderBinding cup_original_opening_blur_render_binding='
            f'{{key,{len(name)}u,{offset}u,{brightness}u,{player_filter}u}};\n').encode("ascii")
