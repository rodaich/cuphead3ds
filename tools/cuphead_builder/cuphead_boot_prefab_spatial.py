"""Extract private authored GameObject/Transform state for the startup clone."""
from pathlib import Path

from .cuphead_original_boot_scene import file_sha
from .cuphead_player_template import bit,pose
from .cuphead_stage_world_plan import bits

RECT_FIELDS=("m_AnchorMin","m_AnchorMax","m_AnchoredPosition","m_SizeDelta","m_Pivot")


def need(ok,label):
    if not ok:
        raise ValueError(label)


def spatial_state(resources,owners):
    rows=[]
    for index,owner in enumerate(owners):
        components=owner["components"]
        transforms=[(i,c) for i,c in enumerate(components) if c["kind"] in ("Transform","RectTransform")]
        need(len(transforms)==1,"boot_prefab_spatial_bad_transform")
        slot,transform=transforms[0]
        game=resources.read(tuple(owner["scope"]))
        xyz=resources.read(tuple(transform["scope"]))
        name,layer,tag=(game.get(k) for k in ("m_Name","m_Layer","m_Tag"))
        need(type(name) is str and len(name.encode("utf-16-le","strict"))<=4096 and
             type(layer) is int and 0<=layer<=31 and type(tag) is int and 0<=tag<=65535,
             "boot_prefab_spatial_bad_gameobject")
        parent=owner["parent"]
        need((index==0 and parent is None) or (type(parent) is int and 0<=parent<index),
             "boot_prefab_spatial_bad_parent")
        rect=transform["kind"]=="RectTransform"
        local=pose(xyz)
        rows.append(dict(parent=parent,transform_slot=slot,active=bit(game.get("m_IsActive")),
                         layer=layer,tag=tag,name=name,rect=rect,
                         pose=[list(local[f]) for f in ("m_LocalPosition","m_LocalRotation","m_LocalScale")],
                         rect_words=[list(bits(xyz,field,"xy")) for field in RECT_FIELDS] if rect else []))
    need(bool(rows),"boot_prefab_spatial_empty")
    return rows


def bind_spatial(resources,data,owners):
    names={o["scope"][0] for o in owners}
    names.update(c["scope"][0] for o in owners for c in o["components"])
    need(all(Path(name).name==name and (data/name).is_file() and not (data/name).is_symlink() for name in names),
         "boot_prefab_spatial_bad_source")
    sources={name:file_sha(data/name) for name in sorted(names)}
    result=spatial_state(resources,owners)
    need(all(digest==file_sha(data/name) for name,digest in sources.items()),"boot_prefab_spatial_source_changed")
    return {"rows":result,"sources":sources}


def emit_spatial(rows):
    def word(v):
        if isinstance(v,(list,tuple)):
            return "{"+",".join(word(x) for x in v)+"}"
        need(type(v) is int and 0<=v<=0xffffffff,"boot_prefab_spatial_invalid_word")
        return f"0x{v:08x}u"
    need(1<=len(rows)<=1024,"boot_prefab_spatial_size")
    spans,names=[],[]
    for r in rows:
        raw=r["name"].encode("utf-16-le","strict")
        units=tuple(int.from_bytes(raw[i:i+2],"little") for i in range(0,len(raw),2))
        spans.append((len(names),len(units)))
        names.extend(units)
    lines=['#include "cuphead_boot_prefab_spatial.h"',
           'const uint16_t cup_boot_prefab_names[]='+word(names or [0])+';',
           'const CupBootPrefabSpatial cup_boot_prefab_spatial[]={']
    for i,(r,span) in enumerate(zip(rows,spans)):
        parent=0xffffffff if r["parent"] is None else r["parent"]
        need((i==0 and parent==0xffffffff or type(parent) is int and 0<=parent<i)
             and len(r["pose"])==3 and tuple(map(len,r["pose"]))==(3,4,3)
             and type(r["rect"]) is bool and
             (tuple(map(len,r["rect_words"]))==(2,)*5 if r["rect"] else r["rect_words"]==[]),
             "boot_prefab_spatial_row_shape")
        head=(parent,r["transform_slot"],r["active"],r["layer"],r["tag"],*span,int(r["rect"]))
        values=(*head,r["pose"],r["rect_words"] or ((0,0),)*5)
        lines.append(word(values)+",")
    lines+=["};",f"const uint32_t cup_boot_prefab_spatial_count={len(rows)}u;",
            f"const uint32_t cup_boot_prefab_name_count={len(names)}u;",""]
    return "\n".join(lines).encode("ascii")


def canvas_authored(resources,owners):
    """Unity 2017 stock CanvasRenderer owns only a PPtr, unlike newer trees."""
    from struct import pack,unpack
    renderers=[]
    groups=[]
    index=0
    for owner in owners:
        for comp in owner["components"]:
            if comp["kind"] in ("CanvasRenderer","CanvasGroup"):
                tree=resources.read(tuple(comp["scope"]))
                if comp["kind"]=="CanvasRenderer":
                    need(set(tree)=={"m_GameObject"},"boot_prefab_ui_wrong_renderer_schema")
                    renderers.append(index)
                else:
                    flags=("m_Enabled","m_Interactable","m_BlocksRaycasts","m_IgnoreParentGroups")
                    need(set(tree)=={"m_GameObject","m_Alpha",*flags} and
                         type(tree.get("m_Alpha")) is float,"boot_prefab_ui_wrong_group_schema")
                    alpha=tree["m_Alpha"]
                    raw=pack("<f",alpha)
                    need(unpack("<f",raw)[0]==alpha and abs(alpha)!=float("inf"),
                         "boot_prefab_ui_bad_group_alpha")
                    enabled,interactable,blocks,ignore=(bit(tree[name]) for name in flags)
                    groups.append([index,[enabled,unpack("<I",raw)[0],interactable,blocks,ignore]])
            index+=1
    return {"renderers":renderers,"groups":groups}


# Widths from the stock 2017.4.9f1 Canvas type tree. These are
# serialized values, not a PICA200 projection or a layout solution.
CANVAS_SIGNED=(("m_RenderMode",32),("m_AdditionalShaderChannelsFlag",32),
               ("m_SortingLayerID",32),("m_SortingOrder",16),("m_TargetDisplay",8))
CANVAS_FLAGS=("m_Enabled","m_PixelPerfect","m_ReceivesEvents","m_OverrideSorting",
              "m_OverridePixelPerfect")
CANVAS_FLOATS=("m_PlaneDistance","m_SortingBucketNormalizedSize")


def canvas_view_authored(resources,owners):
    from struct import pack,unpack
    components=[c for owner in owners for c in owner["components"]]
    cameras={tuple(c["scope"]):i for i,c in enumerate(components) if c["kind"]=="Camera"}
    need(len(cameras)==sum(c["kind"]=="Camera" for c in components),
         "boot_prefab_canvas_duplicate_camera")
    result=[]
    for i,c in enumerate(components):
        if c["kind"]!="Canvas":
            continue
        scope=tuple(c["scope"])
        tree=resources.read(scope)
        need(set(tree)=={"m_GameObject","m_Camera",*CANVAS_FLAGS,*CANVAS_FLOATS,
                         *(key for key,_ in CANVAS_SIGNED)},"boot_prefab_canvas_schema")
        pointer=tree["m_Camera"]
        need(isinstance(pointer,dict) and set(pointer)=={"m_FileID","m_PathID"} and
             all(type(n) is int for n in pointer.values()),"boot_prefab_canvas_camera_shape")
        if pointer["m_PathID"]==0:
            need(pointer["m_FileID"]==0,"boot_prefab_canvas_camera_null_scope")
            camera=0xffffffff
        else:
            target=resources.follow(scope,pointer,"Camera")
            need(target in cameras,"boot_prefab_canvas_camera_not_in_clone")
            camera=cameras[target]
        flags=tuple(bit(tree[name]) for name in CANVAS_FLAGS)
        signed=[]
        for name,width in CANVAS_SIGNED:
            value=tree[name]
            need(type(value) is int and -(1<<(width-1))<=value<(1<<(width-1)),
                 "boot_prefab_canvas_signed_width")
            signed.append(value&0xffffffff)
        floats=[]
        for name in CANVAS_FLOATS:
            value=tree[name]
            need(type(value) is float and abs(value)<float("inf"),"boot_prefab_canvas_float")
            raw=pack("<f",value)
            need(unpack("<f",raw)[0]==value,"boot_prefab_canvas_float_width")
            floats.append(unpack("<I",raw)[0])
        result.append([i,camera,*flags,*signed,*floats])
    return result


def emit_canvas_view(rows):
    need(all(len(row)==14 and all(type(v) is int and 0<=v<=0xffffffff for v in row)
             for row in rows),"boot_prefab_canvas_row_shape")
    body=",\n".join("{"+",".join(f"0x{x:08x}u" for x in row)+"}" for row in rows) or "{0}"
    return (("#include \"cuphead_boot_prefab_canvas.h\"\n"
             "const CupBootCanvasViewRow cup_boot_prefab_canvas_views[]={\n"+body+"\n};\n")
            +f"const uint32_t cup_boot_prefab_canvas_view_count={len(rows)}u;\n").encode("ascii")


def emit_canvas(authored):
    group=authored["groups"]
    rows=",\n".join("{"+str(index)+"u,{"+",".join(f"0x{x:08x}u" for x in state)+"}}"
                    for index,state in group) if group else "{0,{0,0,0,0,0}}"
    renderers=",".join(f"{i}u" for i in authored["renderers"]) or "0u"
    return f'''
#include "cuphead_boot_prefab_canvas.h"
const CupBootCanvasGroupRow cup_boot_prefab_canvas_groups[]={{
{rows}
}};
const uint32_t cup_boot_prefab_canvas_group_count={len(group)}u;
const uint32_t cup_boot_prefab_canvas_renderer_slots[]={{{renderers}}};
const uint32_t cup_boot_prefab_canvas_renderer_count={len(authored["renderers"])}u;
'''.encode("ascii")
