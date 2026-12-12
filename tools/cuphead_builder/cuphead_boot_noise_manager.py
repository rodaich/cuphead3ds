"""Authenticate the original startup audio manager's authored nested list fields."""
from .cuphead_boot_noise_structure import MANAGER_KIND, MANAGER_TAG, verify_sources
from .cuphead_collision_layout import CilMethodBody,_DnfileMethodBodyReader,blob,type_name
from .cuphead_prefab_sprite_links import follow,namespace
from .cuphead_stage_view_state import bool_word,f32_word
from .cuphead_startup_prefab_source import need
from .cuphead_transform_list_proof import at,exact_method

MANAGER_FIELDS=(
    (0x160e,"channel","06118ee0"),(0x160f,"bgmSources","0615120501128f2c"),
    (0x1610,"bgmAlternates","0615120501128f2c"),(0x1611,"sounds","0615120501128f28"),
    (0x1612,"bgmPlaylist","0615120501128f28"),(0x1613,"autoplayBGM","0602"),
    (0x1614,"autoplayBGMPlaylist","0602"),
)
GROUP_FIELDS=(
    (0x1619,"sources","0615120501128f2c"),(0x161a,"trigger","06118f20"),(0x161b,"key","060e"),
    (0x161c,"isPlaying","0602"),(0x161d,"emissionTransform","06120d"),
    (0x161e,"activatedManually","0602"),(0x161f,"isFadedOut","0602"),(0x1620,"volume","060c"),
)
SOURCE_FIELDS=(
    (0x1621,"audio","0612808d"),(0x1622,"originalVolume","060c"),(0x1623,"wasJustPlayed","0602"),
    (0x1624,"isFadedOut","0602"),(0x1625,"noLoop","0602"),
)
LISTS=("bgmSources","bgmAlternates","sounds","bgmPlaylist")


def verify_managed_schema(md,methods):
    t=md.game.net.mdtables
    for token,name,fields in ((MANAGER_TAG,MANAGER_KIND,MANAGER_FIELDS),
                              (0x020003ca,"SoundGroup",GROUP_FIELDS),(0x020003cb,"Source",SOURCE_FIELDS)):
        owner=at(t,"TypeDef",token&0xffffff)
        need(type_name(owner)==name,"boot_noise_manager_wrong_type")
        for rid,field,sig in fields:
            row=at(t,"Field",rid)
            need(any(e.row is row for e in owner.FieldList) and str(row.Name)==field and
                 not row.Flags.fdStatic and blob(row.Signature).hex()==sig,
                 "boot_noise_manager_wrong_field")
    module,typ,name=md.resolve_ref(t,at(t,"TypeRef",0x23))
    need(module is not None and name=="UnityEngine.AudioModule" and type_name(typ)=="UnityEngine.AudioSource",
         "boot_noise_manager_wrong_audio_type")
    method=exact_method(t,MANAGER_TAG&0xffffff,0xc4e,"Awake","200001")
    body=CilMethodBody(_DnfileMethodBodyReader(md.game,method))
    archive=methods[0x06000c4e]
    need(archive.get("body_status")=="decoded" and archive.get("rva")==int(method.Rva) and
         len(body.instructions)==len(archive["instructions"]) and
         all(i.offset==j.get("offset") and i.opcode.name==j.get("opcode") and i.get_bytes().hex()==j.get("bytes")
             for i,j in zip(body.instructions,archive["instructions"])) and
         len(body.exception_handlers)==len(archive["exception_handlers"])>=2,
         "boot_noise_manager_wrong_awake")


def authored_lists(tree,bind):
    def vector(container,key,decode):
        values=container.get(key)
        need(type(values) is list and len(values)<=64,"boot_noise_manager_wrong_list")
        return [decode(v) for v in values]

    def enumeration(container,key):
        value=container.get(key)
        need(type(value) is int and -(1<<31)<=value<(1<<31),"boot_noise_manager_wrong_enum")
        return value

    def source(v):
        need(type(v) is dict and "audio" in v and "noLoop" in v and
             set(v)<={name for _,name,_ in SOURCE_FIELDS},"boot_noise_manager_wrong_source_shape")
        result={"audio_slot":bind(v["audio"],"AudioSource"),"noLoop":bool_word(v["noLoop"])}
        for name in ("wasJustPlayed","isFadedOut"):
            if name in v:
                result[name]=bool_word(v[name])
        if "originalVolume" in v:
            result["originalVolume"]=f32_word(v["originalVolume"])
        return result

    def group(v):
        need(type(v) is dict and {"sources","trigger","key"}<=set(v) and
             set(v)<={name for _,name,_ in GROUP_FIELDS},"boot_noise_manager_wrong_group_shape")
        key=v["key"]
        need(type(key) is str and len(key.encode("utf-16-le","strict"))<=4096,
             "boot_noise_manager_wrong_key")
        result={"key":key,"trigger":enumeration(v,"trigger"),"sources":vector(v,"sources",source)}
        for name in ("isPlaying","activatedManually","isFadedOut"):
            if name in v:
                result[name]=bool_word(v[name])
        if "volume" in v:
            result["volume"]=f32_word(v["volume"])
        if "emissionTransform" in v:
            result["emission_slot"]=bind(v["emissionTransform"],"Transform")
        return result

    need(type(tree) is dict,"boot_noise_manager_wrong_payload")
    result={"channel":enumeration(tree,"channel"),"autoplayBGM":bool_word(tree.get("autoplayBGM")),
            "autoplayBGMPlaylist":bool_word(tree.get("autoplayBGMPlaylist"))}
    for i,key in enumerate(LISTS):
        result[key]=vector(tree,key,source if i<2 else group)
    return result


def capture_manager(resources,data,topology,structure):
    rows,digests=topology
    slot=structure["manager"]["slot"]
    components=[c for row in rows for c in row["components"]]
    entry=[c for c in components if c["slot"]==slot and c["kind"]=="MonoBehaviour"]
    need(len(entry)==1,"boot_noise_manager_wrong_component")
    scope=entry[0]["scope"]
    r=resources.resolver
    path=namespace(r,scope[0])
    tree=resources.read(scope,generated=True)
    target_slots={(*item["scope"],item["kind"]):item["slot"] for item in components}

    def bind(value,kind):
        link=follow(path,value,kind,r)
        if link.status=="explicit_null":
            return None
        need(link.status in ("resolved_local","resolved_external") and link.target in target_slots,
             "boot_noise_manager_wrong_source_reference")
        return target_slots[link.target]

    authored=authored_lists(tree,bind)
    verify_sources(data,digests)
    return authored


def compile_group_plan(record, authored):
    """Flatten only into private numerical rows; preserve occurrence and reference order."""
    kinds=tuple(kind for owner in record["kinds"] for kind in owner)
    label="boot_noise_manager_bad_native_plan"
    need(0<len(kinds)<=48 and kinds.count(MANAGER_KIND)==1 and
         kinds.index(MANAGER_KIND)==record["manager"]["slot"],label)
    need(set(authored)==set(LISTS)|{"channel","autoplayBGM","autoplayBGMPlaylist"},label)
    sources,groups,keys=[],[],[]

    def bits(n,signed=False):
        need(type(n) is int and ((-(1<<31)<=n<(1<<31)) if signed else 0<=n<=0xffffffff),label)
        return n&0xffffffff

    def flag(n):
        need(type(n) is int and n in (0,1),label)
        return n

    def slot(n,kind):
        if n is None:
            return 0xffffffff
        need(type(n) is int and 0<=n<len(kinds) and kinds[n]==kind,label)
        return n

    def repeat(rows,output,decode):
        need(type(rows) is list and len(rows)<=64 and len(output)+len(rows)<=128,label)
        span=(len(output),len(rows))
        for row in rows:
            output.append(decode(row))
        return span

    def source(row):
        required={"audio_slot","noLoop"}
        optional=("originalVolume","wasJustPlayed","isFadedOut")
        need(type(row) is dict and required<=set(row)<=required|set(optional),label)
        return (slot(row["audio_slot"],"AudioSource"),flag(row["noLoop"]),
                sum(1<<i for i,k in enumerate(optional) if k in row),
                bits(row.get("originalVolume",0)),flag(row.get("wasJustPlayed",0)),
                flag(row.get("isFadedOut",0)))

    def group(row):
        required={"sources","key","trigger"}
        optional=("emission_slot","isPlaying","activatedManually","isFadedOut","volume")
        need(type(row) is dict and required<=set(row)<=required|set(optional) and type(row["key"]) is str,label)
        units=row["key"].encode("utf-16-le","strict")
        n=len(units)//2
        need(n<=2048 and n+len(keys)<=8192,label)
        extent=(len(keys),n)
        keys.extend(int.from_bytes(units[i:i+2],"little") for i in range(0,len(units),2))
        return (repeat(row["sources"],sources,source),extent,bits(row["trigger"],True),
                sum(1<<i for i,k in enumerate(optional) if k in row),
                slot(row.get("emission_slot"),"Transform"),flag(row.get("isPlaying",0)),
                flag(row.get("activatedManually",0)),flag(row.get("isFadedOut",0)),
                bits(row.get("volume",0)))

    spans=[repeat(authored[k],sources if i<2 else groups,source if i<2 else group)
           for i,k in enumerate(LISTS)]
    return (tuple(spans),bits(authored["channel"],True),flag(authored["autoplayBGM"]),
            flag(authored["autoplayBGMPlaylist"]),tuple(sources),tuple(groups),tuple(keys))


def emit_group_plan(record,authored):
    spans,channel,autoplay,playlist,sources,groups,keys=compile_group_plan(record,authored)

    def c(x):
        return "{"+",".join(map(c,x))+"}" if isinstance(x,tuple) else f"0x{x:x}u"

    # Shares the verified prefab specs in the same private generated TU.
    return f'''
#include "cuphead_boot_noise_groups.h"
static const CupBootNoiseSourceRow noise_group_sources[]={c(sources) if sources else "{{0}}"};
static const CupBootNoiseGroupRow noise_group_rows[]={c(groups or (((0,0),(0,0),0,0,0,0,0,0,0),))};
static const uint16_t noise_group_keys[]={c(keys or (0,))};
static const CupBootNoiseGroupPlan noise_group_plan={{
    {",".join(map(c,spans))},{c(channel)},{c(autoplay)},{c(playlist)},
    {len(sources)}u,{len(groups)}u,{len(keys)}u,noise_group_sources,noise_group_rows,noise_group_keys
}};

int cup_boot_noise_bind_group_plan(uint32_t generation,unsigned char *const *owners,uint32_t owner_count,
    unsigned char *const *parts,uint32_t part_count,CupBootNoiseGroupBindings *out)
{{
    if (!generation || generation!=cup_rt_generation() || !owners || !parts || !out ||
        out->generation || owner_count!=NOISE_OWNERS || part_count!=NOISE_COMPONENTS ||
        !cup_u_match_registered_forest(generation,owners,owner_count,parts,part_count))
        return 0;
    for (uint32_t i=0;i<part_count;++i) {{
        const CupPrefabComponentSpec *spec=&noise_components[i];
        unsigned char *owner=0;
        if (!cup_rt_matches_payload(parts[i],spec->exact_native_tag,spec->payload_bytes) ||
            !cup_u_read_component_gameobject(parts[i],&owner) || owner!=owners[spec->owner_index])
            return 0;
    }}
    const CupBootNoiseGroupPlan *plan=&noise_group_plan;
    for (uint32_t i=0;i<plan->source_count;++i) {{
        uint32_t slot=plan->sources[i].audio_slot;
        out->audio[i]=slot==UINT32_MAX ? 0 : parts[slot];
    }}
    for (uint32_t i=0;i<plan->group_count;++i) {{
        uint32_t slot=plan->groups[i].emission_slot;
        out->emission[i]=slot==UINT32_MAX ? 0 : parts[slot];
    }}
    out->manager=parts[{record["manager"]["slot"]}u];
    out->plan=plan;
    out->generation=generation;
    return 1;
}}
'''


def prove_source_storage(md,game,digest):
    """Resolve the exact nested serializable Source and its no-state CLR ctor."""
    from .cuphead_collision_layout import table_name
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_stage_managed_storage import RawStorage
    from .cuphead_transform_list_proof import exact_body

    r=RawStorage(md,digest)
    t=r.tables
    source=at(t,"TypeDef",0x3cb)
    manager=at(t,"TypeDef",0x3c9)
    group=at(t,"TypeDef",0x3ca)
    nested={id(x.NestedClass.row):x.EnclosingClass.row for x in t.NestedClass.rows}
    label="boot_noise_manager_bad_source_storage"
    flags=source.Flags
    owner=nested.get(id(source))
    need(type_name(source)=="Source" and type_name(group)=="SoundGroup" and type_name(manager)==MANAGER_KIND and
         nested.get(id(group)) is manager and (owner is manager or owner is group) and
         flags.tdSerializable and flags.tdAutoLayout and
         not flags.tdInterface and not flags.tdAbstract and not flags.tdExplicitLayout and
         not flags.tdSequentialLayout and id(source) not in r.generic and id(source) not in r.explicit and
         table_name(source.Extends)=="TypeRef","boot_noise_source_decl_unverified")
    r.scoped(at(t,"TypeRef",0x23),"UnityEngine.AudioModule","UnityEngine.AudioSource")
    clr_object,tables=signed_mscorlib(md,source.Extends.row,"System.Object")
    mono=md.load(md.directory/"mscorlib.dll")
    need(mono.net.mdtables is tables and clr_object is at(tables,"TypeDef",2),label)
    exact_body(md.game,game,0x3cb,0xc85,".ctor","200001","ldarg.0 call ret",{1:0x0a00018c})
    member=at(t,"MemberRef",0x18c)
    need(str(member.Name)==".ctor" and blob(member.Signature)==b"\x20\x00\x01" and
         table_name(member.Class)=="TypeRef" and member.Class.row is source.Extends.row,
         "boot_noise_source_ctor_scope_unverified")
    # Check the linked root constructor directly. Source has no initializer
    # other than this call; absent serialized members get CLR zero, not guesses.
    ctor=exact_method(tables,2,1,".ctor","200001")
    raw=CilMethodBody(_DnfileMethodBodyReader(mono,ctor))
    need(not ctor.Flags.mdStatic and ctor.Flags.mdSpecialName and ctor.Flags.mdRTSpecialName and
         not raw.exception_handlers and raw.local_var_sig_tok is None and
         [i.opcode.name for i in raw.instructions]==["ret"],"boot_noise_source_object_ctor_unverified")
    expected=tuple((f"0x{0x04000000|rid:08x}",name,bytes.fromhex(sig)) for rid,name,sig in SOURCE_FIELDS)
    need(tuple(r.row_fields(source))==expected,label)
    offsets=[]
    end=0
    for (_,_,sig),width in zip(expected,(4,4,1,1,1)):
        need((width==1 and sig==b"\x06\x02") or
             (width==4 and sig in (b"\x06\x0c",b"\x06\x12\x80\x8d")),label)
        end=(end+width-1)&-width
        offsets.append(end)
        end+=width
    return ((end+3)&-4,*offsets)


def emit_source_storage(layout):
    need(type(layout) is tuple and len(layout)==6 and
         all(type(n) is int and 0<=n<=64 for n in layout),"boot_noise_manager_bad_source_storage")
    return """
static const CupBootNoiseSourceLayout noise_source_layout={%s};
int cup_boot_noise_restore_source_rows(const CupBootNoiseGroupBindings *bindings,
                                      CupBootNoiseSourceObjects *out)
{
    if (!bindings || bindings->plan!=&noise_group_plan) return 0;
    return cup_boot_noise_materialize_source_rows(bindings,&noise_source_layout,out);
}
""" % ",".join(f"{n}u" for n in layout)


def prove_sound_group_constructor(md,game,mono_methods,digest):
    from .cuphead_collision_layout import rows,table_name
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_playerdata_list_proof import check_member,prove_mono_storage
    from .cuphead_playerinventory_layout import verify_resize_inner
    from .cuphead_stage_managed_storage import RawStorage
    from .cuphead_transform_list_growth_probe import exact_growth_bodies
    from .cuphead_transform_list_proof import exact_body

    storage=RawStorage(md,digest)
    t=storage.tables
    group=at(t,"TypeDef",0x3ca)
    managed=at(t,"TypeDef",0x3c9)
    source=at(t,"TypeDef",0x3cb)
    label="boot_noise_sound_group_layout_unverified"
    need(type_name(group)=="SoundGroup" and group.Flags.tdSerializable and group.Flags.tdAutoLayout and
         not group.Flags.tdInterface and not group.Flags.tdAbstract and not group.Flags.tdExplicitLayout and
         not group.Flags.tdSequentialLayout and id(group) not in storage.explicit and id(group) not in storage.generic and
         [n.EnclosingClass.row for n in rows(t,"NestedClass") if n.NestedClass.row is group]==[managed] and
         table_name(group.Extends)=="TypeRef" and group.Extends.row is source.Extends.row,label)
    expected=tuple((f"0x{0x04000000|rid:08x}",name,bytes.fromhex(sig)) for rid,name,sig in GROUP_FIELDS)
    need(tuple(storage.row_fields(group))==expected,label)
    storage.scoped(at(t,"TypeRef",3),"UnityEngine.CoreModule","UnityEngine.Transform")
    enum=at(t,"TypeDef",0x3c8)
    need(type_name(enum)=="Sfx" and table_name(enum.Extends)=="TypeRef",label)
    signed_mscorlib(md,enum.Extends.row,"System.Enum")
    need([(name,sig) for _,name,sig in storage.row_fields(enum)]==[("value__",b"\x06\x08")],label)
    offset=0
    for _,_,sig in expected:
        width=1 if sig==b"\x06\x02" else 4
        offset=(offset+width-1)&-width
        offset+=width
    group_bytes=(offset+3)&-4

    exact_body(md.game,game,0x3ca,0xc72,".ctor","200001",
               "ldarg.0 newobj stloc.0 ldloc.0 newobj callvirt ldloc.0 stfld ldarg.0 call ret",
               {1:0x0a00060f,4:0x06000c85,5:0x0a000610,7:0x04001619,9:0x0a00018c})
    game_ctor=game[0x06000c72]
    need(game_ctor["local_signature_hex"]=="070115120501128f2c","boot_noise_sound_group_local_unverified")
    for rid,name,sig in ((0x60f,".ctor","200001"),(0x610,"Add","2001011300")):
        check_member(t,rid,name,sig,"15120501128f2c")
    base=at(t,"MemberRef",0x18c)
    need(table_name(base.Class)=="TypeRef" and base.Class.row is group.Extends.row,
         "boot_noise_sound_group_base_unverified")

    list_type,mt=signed_mscorlib(md,at(t,"TypeRef",1),"System.Collections.Generic.List`1")
    mono=md.load(md.directory/"mscorlib.dll")
    mono_label="boot_noise_sound_group_list_layout_unverified"
    need(mono.net.mdtables is mt and list_type is at(mt,"TypeDef",0x10e) and list_type.Flags.tdAutoLayout and
         [g.Number for g in rows(mt,"GenericParam") if g.Owner.row is list_type]==[0] and
         [str(f.row.Name) for f in list_type.FieldList if not f.row.Flags.fdStatic]==["_items","_size","_version"],mono_label)
    prove_mono_storage(mono,mono_methods)
    exact_growth_bodies(mono,mono_methods)
    verify_resize_inner(mono,mono_methods)
    return group_bytes


def emit_sound_group_constructor(group_bytes,source_layout):
    need(type(group_bytes) is int and 4<=group_bytes<=64 and group_bytes%4==0,
         "boot_noise_sound_group_layout_unverified")
    source_bytes=source_layout[0]
    # Only the verified normal constructor. Serialized list capacity/version
    # and authored key strings do not follow from this constructor.
    return f'''
#include "cuphead_progress_ref_list.h"
int cup_aot_boot_noise_sound_group_ctor(unsigned char *group)
{{
    if (!cup_rt_matches_payload(group,0x020003cau,{group_bytes}u) ||
        group[0] || group[1] || group[2] || group[3])
        return 0;
    unsigned char *sources=cup_progress_ref_list_create(CUP_BOOT_NOISE_SOURCE_LIST);
    if (!sources) return 0;
    unsigned char *source=cup_rt_new(0x020003cbu,{source_bytes}u);
    if (!source || !cup_progress_ref_list_add(CUP_BOOT_NOISE_SOURCE_LIST,sources,source))
        return 0;
    return cup_rt_store_ref(group,sources,CUP_BOOT_NOISE_SOURCE_LIST_TAG);
}}
'''


def verify_sound_group_constructor(constructor,group_bytes,source_bytes,compiler):
    from .cuphead_player_template_native import run_private_arm11
    run_private_arm11(f"""
#include "cuphead_object_arena.h"
enum {{ GROUP_BYTES={group_bytes}, SOURCE_BYTES={source_bytes} }};
"""+constructor+r"""
static _Alignas(8) unsigned char arena[8192];
static uint32_t read_word(const unsigned char *p)
{
    return p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *one=cup_rt_new(0x020003cau,GROUP_BYTES),*two=cup_rt_new(0x020003cau,GROUP_BYTES);
    unsigned char *bad=cup_rt_new(0x020003cbu,SOURCE_BYTES);
    uint32_t watermark=cup_rt_allocation_checkpoint();
    if (!one || !two || !bad || cup_aot_boot_noise_sound_group_ctor(bad) ||
        watermark!=cup_rt_allocation_checkpoint() || !cup_aot_boot_noise_sound_group_ctor(one) ||
        !cup_aot_boot_noise_sound_group_ctor(two) || cup_aot_boot_noise_sound_group_ctor(one)) return 2;
    unsigned char *a=(unsigned char *)(uintptr_t)read_word(one),*b=(unsigned char *)(uintptr_t)read_word(two);
    CupProgressRefListState ls,rs;
    unsigned char *x=0,*y=0;
    if (a==b || !cup_progress_ref_list_state(CUP_BOOT_NOISE_SOURCE_LIST,a,&ls) ||
        !cup_progress_ref_list_state(CUP_BOOT_NOISE_SOURCE_LIST,b,&rs) ||
        ls.items==rs.items || ls.size!=1u || rs.size!=1u || ls.version!=1u || rs.version!=1u ||
        ls.capacity!=4u || rs.capacity!=4u ||
        !cup_progress_ref_list_get(CUP_BOOT_NOISE_SOURCE_LIST,a,0u,&x) ||
        !cup_progress_ref_list_get(CUP_BOOT_NOISE_SOURCE_LIST,b,0u,&y) || x==y ||
        !cup_rt_matches_payload(x,0x020003cbu,SOURCE_BYTES) ||
        !cup_rt_matches_payload(y,0x020003cbu,SOURCE_BYTES)) return 3;
    for (uint32_t i=0;i<SOURCE_BYTES;++i) if (x[i] || y[i]) return 4;
    for (uint32_t i=4;i<GROUP_BYTES;++i) if (one[i] || two[i]) return 5;
    watermark=cup_rt_allocation_checkpoint();
    if (cup_progress_ref_list_add(CUP_BOOT_NOISE_SOURCE_LIST,a,one) ||
        watermark!=cup_rt_allocation_checkpoint()) return 6;
    return 0;
}
""",compiler,extra_sources=("cuphead_progress_ref_list.c",))


def prove_manager_constructor(md,game,digest):
    """Verify managed field initializer order and the entire no-state base chain."""
    from .cuphead_collision_layout import original_instruction,table_name
    from .cuphead_playerdata_list_proof import check_member
    from .cuphead_playerinput_layout import playerinput_layout_from_metadata
    from .cuphead_stage_managed_storage import RawStorage
    from .cuphead_transform_list_proof import exact_body

    storage=RawStorage(md,digest)
    t=storage.tables
    layout=storage.build(("Assembly-CSharp.dll","",MANAGER_KIND),(playerinput_layout_from_metadata(md,digest),))
    abi=layout["authoritative_component"]
    label="boot_noise_manager_ctor_layout_unverified"
    need(abi["typedef_token"]==MANAGER_TAG and abi["inherits_verified_engine_monobehaviour"],label)
    manager=at(t,"TypeDef",0x3c9)
    base=at(t,"TypeDef",0x35c)
    need(table_name(manager.Extends)=="TypeDef" and manager.Extends.row is base and
         type_name(base)=="AbstractMonoBehaviour","boot_noise_manager_ctor_base_unverified")
    exact_body(md.game,game,0x3c9,0xc4d,".ctor","200001",
               "ldarg.0 newobj stfld ldarg.0 newobj stfld ldarg.0 ldc.i4.1 stfld ldarg.0 ldc.i4.1 stfld ldarg.0 call ret",
               {1:0x0a000611,2:0x04001611,4:0x0a000611,5:0x04001612,
                8:0x04001613,11:0x04001614,13:0x06000954})
    check_member(t,0x611,".ctor","200001","15120501128f28")
    code,_=exact_body(md.game,game,0x35c,0x954,".ctor","200001","ldarg.0 call ret",{1:0x0a00042d})
    base_ref=at(t,"MemberRef",0x42d)
    need(table_name(base.Extends)=="TypeRef" and table_name(base_ref.Class)=="TypeRef" and
         base_ref.Class.row is base.Extends.row,"boot_noise_manager_ctor_base_unverified")
    native={}
    md.link_engine_base_chain(code[1].operand,t,native,{},{},"0x0200035c",
                              [original_instruction(md.game,i) for i in code])
    need(len(native)==5,"boot_noise_manager_ctor_base_unverified")
    offsets=[]
    for rid,field,sig in MANAGER_FIELDS[3:]:
        info=layout["fields"][f"0x{0x04000000|rid:08x}"]
        need(info["owner_token"]=="0x020003c9" and info["symbol"]==MANAGER_KIND+"::"+field and
             info["signature_hex"]==sig and info["object_size"]==abi["instance_payload_bytes"],label)
        offsets.append(info["offset"])
    return (abi["instance_payload_bytes"],*offsets)


def emit_manager_constructor(shape):
    need(type(shape) is tuple and len(shape)==5 and all(type(v) is int for v in shape),
         "boot_noise_manager_ctor_layout_unverified")
    total,sounds,playlist,auto,auto_playlist=shape
    need(0<=sounds and sounds+4<=playlist and playlist+4<=auto<auto_playlist<total<=65536 and
         total%4==sounds%4==playlist%4==0,"boot_noise_manager_ctor_layout_unverified")
    return f'''
#include "cuphead_progress_ref_list.h"
int cup_aot_boot_noise_manager_ctor(unsigned char *manager)
{{
    if (!cup_rt_matches_payload(manager,0x020003c9u,{total}u)) return 0;
    for (uint32_t i=0;i<4;++i)
        if (manager[{sounds}u+i] || manager[{playlist}u+i]) return 0;
    if (manager[{auto}u] || manager[{auto_playlist}u]) return 0;
    unsigned char *sounds=cup_progress_ref_list_create(CUP_BOOT_NOISE_SOUND_GROUP_LIST);
    if (!sounds || !cup_rt_store_ref(manager+{sounds}u,sounds,CUP_BOOT_NOISE_SOUND_GROUP_LIST_TAG))
        return 0;
    unsigned char *playlist=cup_progress_ref_list_create(CUP_BOOT_NOISE_SOUND_GROUP_LIST);
    if (!playlist || !cup_rt_store_ref(manager+{playlist}u,playlist,CUP_BOOT_NOISE_SOUND_GROUP_LIST_TAG))
        return 0;
    manager[{auto}u]=1u;
    manager[{auto_playlist}u]=1u;
    return 1;
}}
'''


def verify_manager_constructor(constructor,shape,compiler):
    from .cuphead_player_template_native import run_private_arm11
    names=("MANAGER_BYTES","SOUNDS","PLAYLIST","AUTO","AUTO_PLAYLIST")
    definition=",".join(f"{name}={v}" for name,v in zip(names,shape))
    run_private_arm11(f"""
#include "cuphead_object_arena.h"
enum {{ {definition} }};
"""+constructor+r"""
static _Alignas(8) unsigned char arena[4096];
static unsigned char *list_ref(const unsigned char *p)
{
    return (unsigned char *)(uintptr_t)(p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24);
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *receiver=cup_rt_new(0x020003c9u,MANAGER_BYTES);
    unsigned char *bad=cup_rt_new(0x020003cau,MANAGER_BYTES);
    uint32_t checkpoint=cup_rt_allocation_checkpoint();
    if (!receiver || !bad || cup_aot_boot_noise_manager_ctor(bad) ||
        checkpoint!=cup_rt_allocation_checkpoint() ||
        !cup_aot_boot_noise_manager_ctor(receiver) || cup_aot_boot_noise_manager_ctor(receiver)) return 2;
    unsigned char *sounds=list_ref(receiver+SOUNDS),*playlist=list_ref(receiver+PLAYLIST);
    CupProgressRefListState a,b;
    if (!sounds || !playlist || sounds==playlist ||
        !cup_progress_ref_list_state(CUP_BOOT_NOISE_SOUND_GROUP_LIST,sounds,&a) ||
        !cup_progress_ref_list_state(CUP_BOOT_NOISE_SOUND_GROUP_LIST,playlist,&b) ||
        a.items!=b.items || a.size || a.version || a.capacity || b.size || b.version || b.capacity ||
        receiver[AUTO]!=1u || receiver[AUTO_PLAYLIST]!=1u) return 3;
    for (unsigned i=0;i<MANAGER_BYTES;++i)
        if ((i<SOUNDS || i>=SOUNDS+4u) && (i<PLAYLIST || i>=PLAYLIST+4u) &&
            i!=AUTO && i!=AUTO_PLAYLIST && receiver[i]) return 4;
    return 0;
}
""",compiler,extra_sources=("cuphead_progress_ref_list.c",))


def prove_manager_snapshot_layout(md,game,digest):
    """Exact CLR slots for the authored manager and its inline SoundGroups."""
    from .cuphead_collision_layout import rows,table_name
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_playerinput_layout import playerinput_layout_from_metadata
    from .cuphead_stage_managed_storage import RawStorage
    verify_managed_schema(md,game)
    raw=RawStorage(md,digest)
    t=raw.tables
    group,source,manager=(at(t,"TypeDef",i) for i in (0x3ca,0x3cb,0x3c9))
    label="boot_noise_snapshot_type_unverified"
    need(group.Flags.tdSerializable and group.Flags.tdAutoLayout and
         not (group.Flags.tdInterface or group.Flags.tdAbstract or group.Flags.tdExplicitLayout or
              group.Flags.tdSequentialLayout) and id(group) not in raw.generic and id(group) not in raw.explicit and
         [x.EnclosingClass.row for x in rows(t,"NestedClass") if x.NestedClass.row is group]==[manager] and
         table_name(group.Extends)=="TypeRef" and group.Extends.row is source.Extends.row,label)
    system_object,scope=signed_mscorlib(md,group.Extends.row,"System.Object")
    need(system_object is at(scope,"TypeDef",2),"boot_noise_snapshot_object_unverified")
    raw.scoped(at(t,"TypeRef",3),"UnityEngine.CoreModule","UnityEngine.Transform")
    group_fields=tuple((f"0x{0x04000000|rid:08x}",name,bytes.fromhex(sig)) for rid,name,sig in GROUP_FIELDS)
    need(tuple(raw.row_fields(group))==group_fields,"boot_noise_snapshot_fields_unverified")
    group_offsets=[]
    end=0
    for (_,_,sig),width in zip(group_fields,(4,4,4,1,4,1,1,4)):
        need((sig==b"\x06\x02")==(width==1),label)
        end=(end+width-1)&-width
        group_offsets.append(end)
        end+=width
    layout=raw.build(("Assembly-CSharp.dll","",MANAGER_KIND),(playerinput_layout_from_metadata(md,digest),))
    info=layout["authoritative_component"]
    total=info["instance_payload_bytes"]
    need(info["typedef_token"]==MANAGER_TAG and info["inherits_verified_engine_monobehaviour"],
         "boot_noise_snapshot_manager_unverified")
    manager_offsets=[]
    for (rid,name,sig),width in zip(MANAGER_FIELDS,(4,4,4,4,4,1,1)):
        field=layout["fields"][f"0x{0x04000000|rid:08x}"]
        off=field["offset"]
        need(field["owner_token"]=="0x020003c9" and field["symbol"]==MANAGER_KIND+"::"+name and
             field["signature_hex"]==sig and field["object_size"]==total and
             type(off) is int and 0<=off<=total-width and off%width==0,"boot_noise_snapshot_offsets_unverified")
        manager_offsets.append(off)
    return ((total,*manager_offsets),((end+3)&-4,*group_offsets))


def emit_manager_snapshot_layout(layout):
    manager,group=layout
    need(len(manager)==8 and len(group)==9 and
         all(type(n) is int and 0<=n<=65536 for n in manager+group),"boot_noise_snapshot_layout_unverified")
    for spec,widths in ((manager,(4,4,4,4,4,1,1)),(group,(4,4,4,1,4,1,1,4))):
        end=0
        for off,w in zip(spec[1:],widths):
            need(end<=off<=spec[0]-w and off%w==0,"boot_noise_snapshot_layout_unverified")
            end=off+w
    return """\nstatic const uint32_t noise_manager_fields[]={%s};
static const uint32_t noise_group_fields[]={%s};\n""" % tuple(
        ",".join(f"{v}u" for v in spec) for spec in (manager,group))
