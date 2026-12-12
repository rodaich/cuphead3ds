"""Scoped AudioManagerComponent.Awake dictionary and list continuation.

Only the exact ASCII keys and audited original Source.Init(true) branch are
currently admitted. Hash-table internals, managed enumeration of Dictionary,
AddEvents, and full Awake are explicitly not exposed by this lowering.
"""
from hashlib import sha256

from .cuphead_boot_noise_group_init import ascii_case_identity
from .cuphead_boot_prefab_awake_arm import BASE,prove_base,verify_base
from .cuphead_collision_layout import CilMethodBody,_DnfileMethodBodyReader,blob,identity,rows,table_name,type_name
from .cuphead_startup_prefab_source import need
from .cuphead_transform_list_proof import at,exact_method


BODY="e6071a379e0664036608afd2b42ab9df566548cfbe094fcd0c8ed36f148c3e4d"
EH=((35,95,95,109),(121,181,181,195),(208,247,247,261),(274,313,313,327))
LOCALS="0708128f281511825d01128f28128f281511825d01128f28128f2c1511825d01128f2c128f2c1511825d01128f2c"
CLOSED="151225020e128f28"
MONO=(
    (0xff,0xc6f,".ctor","200001","9b068c130caa88dc291a4756abe7c8c64b71e271cadb57b0fb52522455950acc"),
    (0xff,0xc8e,"set_Item","20020113001301","c2e70a6440618e8a7ed50161edd76b6e5607c962c8303a4ca3b28fcef54ca065"),
    (0xff,0xc8f,"Init","200201081512842c011300","d2c62133216eb3fb820df928dffc4a930c9c0e57926a3badcd349b1892bcebf2"),
    (0x106,0xce8,".cctor","000001","47668ed22ae0e349f1406416b7889d8e7cf22b6988e24a15cf1c8c4123a50083"),
    (0x106,0xced,"get_Default","000015128418011300","2c4e43abc96e276cfcc8769e466045b2f4bc6fdc14f7cd6814896c5a387ba138"),
    (0x108,0xcf3,"Equals","20020213001300","a4b84e35bde7650ff81476527bf9b8e654198514b28ee2554d09c77f05f4afa9"),
    (0x1c,0x1d9,"Equals","2001020e","f5e3017558ffc909dc82d42f0327e9c300002050fdc1f0e585028c666312ce38"),
    (0x1c,0x1d7,"Equals","0002020e0e","7a3a0b630e64455795175d96009f9133b213b770d4d05eeda41c59c8a79a8f92"),
)


def verify_awake_archive(game):
    a=game[0x06000c4e]
    need(a["declaring_type_token"]=="0x020003c9" and a["name"]=="Awake" and a["signature_hex"]=="200001"
         and a["local_signature_hex"]==LOCALS and len(a["instructions"])==100 and
         sha256(bytes.fromhex("".join(i["bytes"] for i in a["instructions"]))).hexdigest()==BODY,
         "boot_audio_awake_body_unverified")


def emit_base_entry(game):
    """Emit the original nonvirtual base call before any manager effects."""
    verify_base(game)
    verify_awake_archive(game)
    call=game[0x06000c4e]["instructions"][1]["operand"]
    need((call["table"],call["rid"],call["symbol"])==
         ("MethodDef",BASE&0xffffff,"AbstractMonoBehaviour::Awake"),
         "boot_audio_awake_base_call_unverified")
    return r"""
#define VERIFY_NATIVE_NOISE_AWAKE_BASE 1
static int enter_observed_manager_awake(uint32_t g)
{
    unsigned char *manager=original_group_bindings.manager,*owner=0,*transform=0;
    if (!g || g!=cup_rt_generation() || original_group_bindings.generation!=g ||
        !cup_u_read_component_gameobject(manager,&owner) ||
        !(transform=cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM)) ||
        !cup_u_scene_contains_live(g,manager,0x020003c9u,transform))
        return 0;
    return cup_u_set_monobehaviour_use_gui_layout(manager,0);
}
"""

def prove(md,game):
    from .cuphead_playerdata_list_proof import check_member
    verify_awake_archive(game)
    t=md.game.net.mdtables
    label="boot_audio_awake_prefix_metadata_unverified"
    awake=exact_method(t,0x3c9,0xc4e,"Awake","200001")
    body=CilMethodBody(_DnfileMethodBodyReader(md.game,awake))
    need(awake.Flags.mdVirtual and not awake.Flags.mdStatic and
         int(awake.Rva)==game[0x06000c4e]["rva"] and body.local_var_sig_tok is not None and
         blob(at(t,"StandAloneSig",body.local_var_sig_tok.rid).Signature).hex()==LOCALS and
         sha256(b"".join(i.get_bytes() for i in body.instructions)).hexdigest()==BODY and
         all(e.is_finally() for e in body.exception_handlers) and
         tuple((e.try_start,e.try_end,e.handler_start,e.handler_end) for e in body.exception_handlers)==EH,label)
    prove_base(md,game,0x3c9)
    need(body.instructions[1].operand.value==BASE,label)
    manager=at(t,"TypeDef",0x3c9)
    field=at(t,"Field",0x1616)
    need(any(x.row is field for x in manager.FieldList) and str(field.Name)=="dict" and
         not field.Flags.fdStatic and blob(field.Signature).hex()=="06"+CLOSED,label)
    check_member(t,0x5e3,".ctor","200001",CLOSED)
    check_member(t,0x5e6,"set_Item","20020113001301",CLOSED)
    list_group=at(t,"TypeDef",0x3ca)
    need(type_name(list_group)=="SoundGroup",label)
    ref=at(t,"TypeRef",9)
    scope=ref.ResolutionScope
    need(type_name(ref)=="System.Collections.Generic.Dictionary`2" and table_name(scope)=="AssemblyRef",label)
    original=identity(scope.row)
    path=md.directory/"mscorlib.dll"
    need(original[0]=="mscorlib" and original[-1]==bytes.fromhex("b77a5c561934e089") and
         path.is_file() and not path.is_symlink(),label)
    mono=md.load(path)
    mt=mono.net.mdtables
    need(identity(at(mt,"Assembly",1))==original and type_name(at(mt,"TypeDef",0xff))==type_name(ref),label)
    for owner,rid,name,sig,digest in MONO:
        method=exact_method(mt,owner,rid,name,sig)
        il=CilMethodBody(_DnfileMethodBodyReader(mono,method))
        need(not il.exception_handlers and sha256(b"".join(i.get_bytes() for i in il.instructions)).hexdigest()==digest,
             label)
    # String implements the exact closed interface the signed comparer tests.
    equatable=at(mt,"TypeDef",14)
    string=at(mt,"TypeDef",0x1c)
    need(type_name(equatable)=="System.IEquatable`1" and type_name(string)=="System.String" and
         any(i.Class.row is string and table_name(i.Interface)=="TypeSpec" and
             blob(i.Interface.row.Signature).hex()=="151238010e" for i in rows(mt,"InterfaceImpl")),label)


def dictionary_offset(md,digest):
    from .cuphead_playerinput_layout import playerinput_layout_from_metadata
    from .cuphead_stage_managed_storage import RawStorage
    record=RawStorage(md,digest).build(("Assembly-CSharp.dll","","AudioManagerComponent"),
                                      (playerinput_layout_from_metadata(md,digest),))
    data=record["fields"]["0x04001616"]
    size=record["authoritative_component"]["instance_payload_bytes"]
    offset=data["offset"]
    need(data["symbol"]=="AudioManagerComponent::dict" and data["owner_token"]=="0x020003c9" and
         data["signature_hex"]=="06"+CLOSED and data["object_size"]==size and
         type(offset) is int and 0<=offset<=size-4 and offset%4==0,"boot_audio_dict_layout_unverified")
    return offset


def expected_entries(manager):
    """Insertion order, first key object, last group value."""
    ordered=[row["key"] for name in ("sounds","bgmPlaylist") for row in manager[name]]
    need(len(ordered)<=128 and all(ascii_case_identity(k) for k in ordered),"boot_audio_dict_keys_unverified")
    slots={}
    for i,key in enumerate(ordered):
        first,_=slots.get(key,(i,i))
        slots[key]=(first,i)
    return tuple(slots.values())


def connect_group_hooks(group_source,prefix):
    marker="#define VERIFY_NATIVE_NOISE_GROUP_INIT 1"
    need(group_source.count(marker)==1,"boot_audio_group_hooks_unverified")
    return group_source.replace(marker,marker+r"""
#define VERIFY_NATIVE_NOISE_AWAKE_PREFIX 1
static int audio_dict_begin(uint32_t g);
static int audio_dict_add_group(uint32_t g,unsigned char *group);
""",1)+prefix


def emit(manager,field_offset):
    entries=expected_entries(manager)
    need(type(field_offset) is int and 28<=field_offset<256 and field_offset%4==0,
         "boot_audio_dict_offset_unverified")
    return r"""
enum { AUDIO_DICT_TAG=0x02b00022u, AUDIO_DICT_CAPACITY=128u, AUDIO_DICT_FIELD=@OFFSET@ };
enum { AUDIO_DICT_BYTES=8u+8u*AUDIO_DICT_CAPACITY };
typedef struct { uint32_t first,last; } NoiseDictExpected;
static const NoiseDictExpected expected_noise_dictionary[]={@EXPECTED@{0,0}};
static unsigned char *audio_dict_original_keys[128],*audio_dict_original_groups[128];
static unsigned char *audio_dict;
static uint32_t audio_dict_occurrences;

static unsigned char *audio_dict_ref(uint32_t word) { return (unsigned char *)(uintptr_t)word; }

static int audio_dict_begin(uint32_t g)
{
    unsigned char *manager=original_group_bindings.manager;
    if (g!=cup_rt_generation() || original_group_bindings.generation!=g ||
        AUDIO_DICT_FIELD+4u>noise_manager_fields[0] ||
        !cup_rt_matches_payload(manager,0x020003c9u,noise_manager_fields[0]) ||
        original_word(manager+AUDIO_DICT_FIELD)) return 0;
    audio_dict=cup_rt_new(AUDIO_DICT_TAG,AUDIO_DICT_BYTES);
    audio_dict_occurrences=0;
    if (!audio_dict) return 0;
    store_noise_word(audio_dict,g);
    return cup_rt_store_ref(manager+AUDIO_DICT_FIELD,audio_dict,AUDIO_DICT_TAG);
}

static int audio_dict_equal(const unsigned char *a,const unsigned char *b,uint32_t *equal)
{
    uint32_t an=0,bn=0;
    if (!cup_rt_string_length(a,&an) || !cup_rt_string_length(b,&bn)) return 0;
    *equal=an==bn;
    if (a==b || !*equal) return 1;
    for (uint32_t i=0;i<an;++i) {
        uint16_t x=0,y=0;
        if (!cup_rt_string_char_at(a,i,&x) || !cup_rt_string_char_at(b,i,&y)) return 0;
        if (x!=y) { *equal=0; break; }
    }
    return 1;
}

static int audio_dict_find(uint32_t g,const unsigned char *key,uint32_t *index)
{
    if (g!=cup_rt_generation() || !cup_rt_matches_payload(audio_dict,AUDIO_DICT_TAG,AUDIO_DICT_BYTES) ||
        original_word(audio_dict)!=g || !scoped_key_identity(key)) return 0;
    const uint32_t count=original_word(audio_dict+4);
    if (count>AUDIO_DICT_CAPACITY) return 0;
    for (uint32_t i=0;i<count;++i) {
        uint32_t equal=0;
        if (!audio_dict_equal(key,audio_dict_ref(original_word(audio_dict+8u+8u*i)),&equal)) return 0;
        if (equal) { *index=i; return 1; }
    }
    *index=count;
    return 1;
}

static int audio_dict_add_group(uint32_t g,unsigned char *group)
{
    if (audio_dict_occurrences>=128u || !cup_rt_matches_payload(group,0x020003cau,noise_group_fields[0]))
        return 0;
    unsigned char *key=audio_dict_ref(original_word(group+noise_group_fields[3]));
    uint32_t index=0;
    if (!audio_dict_find(g,key,&index) || index>=AUDIO_DICT_CAPACITY) return 0;
    unsigned char *entry=audio_dict+8u+8u*index;
    const uint32_t count=original_word(audio_dict+4);
    if (index==count && !cup_rt_store_ref(entry,key,CUP_MANAGED_STRING_TAG)) return 0;
    if (!cup_rt_store_ref(entry+4,group,0x020003cau)) return 0;
    if (index==count) store_noise_word(audio_dict+4,count+1);
    audio_dict_original_keys[audio_dict_occurrences]=key;
    audio_dict_original_groups[audio_dict_occurrences++]=group;
    return 1;
}

static int verify_noise_dictionary(uint32_t g)
{
    if (g!=cup_rt_generation() || !cup_rt_matches_payload(audio_dict,AUDIO_DICT_TAG,AUDIO_DICT_BYTES) ||
        audio_dict!=audio_dict_ref(original_word(original_group_bindings.manager+AUDIO_DICT_FIELD)) ||
        audio_dict_occurrences!=@OCCURRENCES@ || original_word(audio_dict+4)!=@COUNT@) return 0;
    for (uint32_t i=0;i!=@COUNT@;++i) {
        const NoiseDictExpected expected=expected_noise_dictionary[i];
        unsigned char *entry=audio_dict+8u+8u*i;
        if (audio_dict_ref(original_word(entry))!=audio_dict_original_keys[expected.first] ||
            audio_dict_ref(original_word(entry+4))!=audio_dict_original_groups[expected.last]) return 0;
        uint32_t got=0;
        if (!audio_dict_find(g,audio_dict_original_keys[expected.last],&got) || got!=i) return 0;
    }
    return 1;
}

static int finish_observed_awake_lists(uint32_t g,unsigned char **parts)
{
    const uint32_t *m=noise_manager_fields;
    if (!verify_noise_dictionary(g)) return 0;
    for (uint32_t i=2u;i<=3u;++i) {
        unsigned char *list=audio_dict_ref(original_word(original_group_bindings.manager+m[i]));
        CupProgressRefListState state;
        if (!cup_progress_ref_list_state(CUP_BOOT_NOISE_SOURCE_LIST,list,&state)) return 0;
        NoiseGroupEnumerator e={(uint32_t)(uintptr_t)list,0,state.version,0};
        uint32_t has=0;
        int ok=0;
        while (group_init_next(g,&e,&has)) {
            if (!has) { ok=1; break; }
            unsigned char *row=audio_dict_ref(e.current);
            if (!cup_rt_matches_payload(row,0x020003cbu,noise_source_layout.bytes)) break;
            unsigned char *audio=audio_dict_ref(original_word(row+noise_source_layout.audio));
            uint32_t clip=2;
            if (!observed_clip(parts,g,audio,&clip) ||
                !cup_aot_boot_source_init_nondeferred(g,row,0,observed_clip,parts)) break;
        }
        /* Original protected foreach clears the captured list in finally. */
        e.list=0;
        if (!ok) return 0;
    }
    return 1;
}
""".replace("@OFFSET@",str(field_offset)+"u").replace(
        "@EXPECTED@","".join(f"{{{first}u,{last}u}}," for first,last in entries)).replace(
        "@OCCURRENCES@",str(len(manager["sounds"])+len(manager["bgmPlaylist"]))+"u").replace(
        "@COUNT@",str(len(entries))+"u")
