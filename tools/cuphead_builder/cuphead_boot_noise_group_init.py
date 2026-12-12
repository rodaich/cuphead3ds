"""Bind the original SoundGroup.Init over scoped unchanged ASCII keys."""
from hashlib import sha256

from .cuphead_collision_layout import CilMethodBody,_DnfileMethodBodyReader,blob,rows,table_name,type_name
from .cuphead_startup_prefab_source import need
from .cuphead_transform_list_proof import GAME,at,exact_body,exact_method

GROUP_INIT=0x06000c73
CASE=0x06000a10
GROUP_HASH="ecce542cbeb8e01d0bb2b2a1fc0cb378e598f5a66c58f6a310fca123df064fbb"
CASE_HASH="83e59f22edc608d2e4ae63867c013a5975a047f9d4fb6e07181869513889955f"
EH=((101,138,138,152),)


def ascii_case_identity(text):
    return type(text) is str and all(ord(c)<128 and not "A"<=c<="Z" for c in text)


def verify_bodies(game):
    for tok,cls,owner,name,sig,digest in (
        (GROUP_INIT,"SoundGroup","0x020003ca","Init","20010102",GROUP_HASH),
        (CASE,"StringExtensions","0x0200036f","ToLowerIfNecessary","00010e0e",CASE_HASH),
    ):
        row=game[tok]
        need(tuple(row.get(n) for n in ("assembly","type","declaring_type_token","name","signature_hex",
                                       "body_status","is_virtual","is_static"))==
             (GAME,cls,owner,name,sig,"decoded",False,tok==CASE) and
             sha256(bytes.fromhex("".join(i["bytes"] for i in row["instructions"]))).hexdigest()==digest,
             "boot_audio_group_init_body_unverified")
    handlers=game[GROUP_INIT]["exception_handlers"]
    need(len(handlers)==1 and str(handlers[0]["handler_type"])=="2" and
         tuple(handlers[0][k] for k in ("try_start","try_end","handler_start","handler_end"))==EH[0] and
         not game[CASE]["exception_handlers"],"boot_audio_group_init_eh_unverified")


def prove(md,game):
    from .cuphead_playerdata_list_proof import check_member
    verify_bodies(game)
    t=md.game.net.mdtables
    group=exact_method(t,0x3ca,0xc73,"Init","20010102")
    orig=CilMethodBody(_DnfileMethodBodyReader(md.game,group))
    archive=game[GROUP_INIT]
    label="boot_audio_group_init_metadata_unverified"
    need(int(group.Rva)==archive["rva"] and len(orig.exception_handlers)==1 and
         orig.local_var_sig_tok is not None and
         blob(at(t,"StandAloneSig",orig.local_var_sig_tok.rid).Signature).hex()=="070308128f2c1511825d01128f2c" and
         sha256(b"".join(i.get_bytes() for i in orig.instructions)).hexdigest()==GROUP_HASH,label)
    handler=orig.exception_handlers[0]
    need(handler.is_finally() and (handler.try_start,handler.try_end,handler.handler_start,handler.handler_end)==EH[0],label)
    lower,_=exact_body(md.game,game,0x36f,0xa10,"ToLowerIfNecessary","00010e0e")
    need(sha256(b"".join(i.get_bytes() for i in lower)).hexdigest()==CASE_HASH,label)
    for rid,name,sig,closed in (
        (0x5f0,"get_Count","200008","15120501128f2c"),
        (0x5f1,"get_Item","2001130008","15120501128f2c"),
        (0x602,"RemoveAt","20010108","15120501128f2c"),
        (0x5e8,"GetEnumerator","20001511825d011300","15120501128f2c"),
        (0x5e9,"get_Current","20001300","1511825d01128f2c"),
        (0x5ea,"MoveNext","200002","1511825d01128f2c"),
    ):
        check_member(t,rid,name,sig,closed)

    from .cuphead_pause_enumerator_proof import (METHODS,ENUM,LIST,LIST_SPEC,ENUM_SPEC,closed_members,
                                                  verify_mono_byte_shape)
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_levels_values_proof import signed_member
    core_list,scope=signed_mscorlib(md,at(t,"TypeRef",1),"System.Collections.Generic.List`1")
    mono=md.load(md.directory/"mscorlib.dll")
    enum=at(scope,"TypeDef",ENUM)
    need(mono.net.mdtables is scope and core_list is at(scope,"TypeDef",LIST) and
         type_name(enum)=="Enumerator" and enum.Flags.tdSequentialLayout and not enum.Flags.tdExplicitLayout and
         any(n.NestedClass.row is enum and n.EnclosingClass.row is core_list for n in rows(scope,"NestedClass")) and
         not any(n.Parent.row is enum for n in rows(scope,"ClassLayout")) and
         len(enum.FieldList)==4,label)
    for field,(rid,name,sig) in zip(enum.FieldList,((0x383,"l","06"+LIST_SPEC),(0x384,"next","0608"),
                                                   (0x385,"ver","0608"),(0x386,"current","061300"))):
        need(field.row is at(scope,"Field",rid) and str(field.row.Name)==name and
             blob(field.row.Signature).hex()==sig and not field.row.Flags.fdStatic,label)
    for owner,rid,name,sig,_ in METHODS:
        method=exact_method(scope,owner,rid,name,sig)
        body=CilMethodBody(_DnfileMethodBodyReader(mono,method))
        need(not body.exception_handlers,label)
        verify_mono_byte_shape(body.instructions,rid)
    enum_ref=at(t,"TypeRef",0x97)
    need(str(enum_ref.TypeName)=="Enumerator" and table_name(enum_ref.ResolutionScope)=="TypeRef" and
         enum_ref.ResolutionScope.row is at(t,"TypeRef",1) and
         blob(at(t,"TypeSpec",459).Signature).hex()=="1511825d01128f2c",label)
    dispose=exact_method(scope,ENUM,0xd61,"Dispose","200001")
    need(dispose.Flags.mdVirtual and dispose.Flags.mdFinal and dispose.Flags.mdPublic,label)
    signed_member(t,at(scope,"Assembly",1),0x16b,"System.IDisposable","Dispose","200001")
    closed_members(scope,((0x11c,ENUM_SPEC,".ctor","200101"+LIST_SPEC),))


def emit():
    return r"""
#define VERIFY_NATIVE_NOISE_GROUP_INIT 1
typedef struct { uint32_t list,next,version,current; } NoiseGroupEnumerator;
_Static_assert(sizeof(NoiseGroupEnumerator)==16,"Mono closed Enumerator");
static unsigned char *group_init_ref(uint32_t bits) { return (unsigned char *)(uintptr_t)bits; }
static int scoped_key_identity(const unsigned char *key)
{
    uint32_t size=0;
    if (!cup_rt_string_length(key,&size)) return 0;
    for (uint32_t i=0;i<size;++i) {
        uint16_t unit=0;
        if (!cup_rt_string_char_at(key,i,&unit) || unit>127u || (unit>=65u && unit<=90u)) return 0;
    }
    return 1;
}

static int group_init_next(uint32_t g,NoiseGroupEnumerator *e,uint32_t *has)
{
    const enum CupProgressRefKind kind=CUP_BOOT_NOISE_SOURCE_LIST;
    CupProgressRefListState state;
    if (g!=cup_rt_generation() || !e->list ||
        !cup_progress_ref_list_state(kind,group_init_ref(e->list),&state) || state.version!=e->version)
        return 0;
    if ((e->next&0x80000000u) || e->next>=state.size) {
        e->next=UINT32_MAX; *has=0; return 1;
    }
    unsigned char *row=0;
    if (!cup_progress_ref_list_get(kind,group_init_ref(e->list),e->next,&row)) return 0;
    ++e->next;
    e->current=(uint32_t)(uintptr_t)row;
    *has=1;
    return 1;
}

/* In the checked ASCII identity and witnessed true/no-deferred slice,
 * fold no text and preserve the original key. Disallowed dependencies
 * refuse instead of pretending the managed continuation completed. */
static int cup_aot_noise_group_init_scoped(uint32_t g,unsigned char *group,unsigned char **parts)
{
    const enum CupProgressRefKind kind=CUP_BOOT_NOISE_SOURCE_LIST;
    const uint32_t *f=noise_group_fields;
    if (g!=cup_rt_generation() || !cup_rt_matches_payload(group,0x020003cau,f[0])) return 0;
    unsigned char *key=group_init_ref(original_word(group+f[3]));
    unsigned char *list=group_init_ref(original_word(group+f[1]));
    if (!scoped_key_identity(key) || !cup_rt_store_ref(group+f[3],key,CUP_MANAGED_STRING_TAG)) return 0;
    CupProgressRefListState state;
    uint32_t index=0;
    while (1) {
        if (!cup_progress_ref_list_state(kind,list,&state)) return 0;
        if (index>=state.size) break;
        unsigned char *row=0;
        if (!cup_progress_ref_list_get(kind,list,index,&row) ||
            !cup_rt_matches_payload(row,0x020003cbu,noise_source_layout.bytes)) return 0;
        unsigned char *audio=group_init_ref(original_word(row+noise_source_layout.audio));
        if (audio && !cup_u_is_known_component(audio,CUP_NATIVE_AUDIO_SOURCE)) return 0;
        if (cup_u_equal(audio,0)) {
            if (!cup_boot_noise_source_remove_at(list,index)) return 0;
        } else ++index;
    }
    NoiseGroupEnumerator e={(uint32_t)(uintptr_t)list,0,state.version,0};
    uint32_t has=0;
    int ok=0;
    while (group_init_next(g,&e,&has)) {
        if (!has) { ok=1; break; }
        unsigned char *row=group_init_ref(e.current);
        unsigned char *audio=group_init_ref(original_word(row+noise_source_layout.audio));
        uint32_t clip=2;
        if (!observed_clip(parts,g,audio,&clip) ||
            !cup_aot_boot_source_init_nondeferred(g,row,0,observed_clip,parts)) break;
    }
    /* The linked Mono Dispose clears the list field and retains current. */
    e.list=0;
    return ok;
}

static int verify_observed_group_init(uint32_t g,unsigned char **parts)
{
    const uint32_t *m=noise_manager_fields,*f=noise_group_fields;
    const enum CupProgressRefKind groups=CUP_BOOT_NOISE_SOUND_GROUP_LIST, sources=CUP_BOOT_NOISE_SOURCE_LIST;
    const unsigned char *manager=original_group_bindings.manager;
#ifdef VERIFY_NATIVE_NOISE_AWAKE_PREFIX
    if (!audio_dict_begin(g)) return 0;
#endif
    unsigned checked=0;
    for (uint32_t i=4u;i<=5u;++i) {
        unsigned char *list=group_init_ref(original_word(manager+m[i]));
        CupProgressRefListState top;
        if (!cup_progress_ref_list_state(groups,list,&top)) return 0;
        for (uint32_t j=0;j<top.size;++j) {
            unsigned char *group=0;
            if (!cup_progress_ref_list_get(groups,list,j,&group) || !group) return 0;
            const uint32_t key=original_word(group+f[3]);
            unsigned char *rows=group_init_ref(original_word(group+f[1]));
            CupProgressRefListState before,after;
            if (!cup_progress_ref_list_state(sources,rows,&before) || before.size>64u) return 0;
            uint32_t removed=0, live=0, slots[64];
            for (uint32_t k=0;k<before.size;++k) {
                unsigned char *row=0;
                if (!cup_progress_ref_list_get(sources,rows,k,&row) || !row) return 0;
                unsigned char *audio=group_init_ref(original_word(row+noise_source_layout.audio));
                if (!audio) ++removed;
                else slots[live++]=(uint32_t)(uintptr_t)row;
            }
            if (!cup_aot_noise_group_init_scoped(g,group,parts) ||
                key!=original_word(group+f[3]) || !cup_progress_ref_list_state(sources,rows,&after) ||
                after.size!=live || after.version!=before.version+removed ||
                after.items!=before.items || after.capacity!=before.capacity) return 0;
            for (uint32_t k=0;k<after.size;++k) {
                unsigned char *row=0;
                if (!cup_progress_ref_list_get(sources,rows,k,&row) ||
                    (uint32_t)(uintptr_t)row!=slots[k]) return 0;
            }
#ifdef VERIFY_NATIVE_NOISE_AWAKE_PREFIX
            if (!audio_dict_add_group(g,group)) return 0;
#endif
            ++checked;
        }
    }
    return checked!=0;
}
"""
