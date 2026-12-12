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
