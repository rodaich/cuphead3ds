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
