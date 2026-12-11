"""Lower the original SettingsData getter with explicit Unity service boundaries."""
from hashlib import sha256

from .cuphead_boot_settings_source import GAME, TYPE, need
from .cuphead_collision_layout import CilMethodBody, _DnfileMethodBodyReader, blob, identity, rows, table_name, type_name
from .cuphead_transform_list_proof import at, exact_method, same_assembly

GET=0x06000f19
DIGEST="a020e8372f47d987ef5fe6d65e28ab010d097e8e4777af1e05992c83def26457"
EH=dict(handler_type="0",try_start=66,try_end=91,handler_start=91,handler_end=112)


def verify_archive(methods):
    row=methods[GET]
    need(tuple(row.get(k) for k in ("assembly","declaring_type_token","name","signature_hex","is_static",
                                    "exception_handlers"))==
         (GAME,f"0x{TYPE:08x}","get_Data","0000129074",True,[EH]) and
         not row.get("local_signature_hex") and
         sha256(bytes.fromhex("".join(i["bytes"] for i in row["instructions"]))).hexdigest()==DIGEST,
         "boot_settings_getter_original_body_unverified")
    return row["instructions"]


def verify_raw(md,methods):
    decoded=verify_archive(methods)
    pe=md.game
    tables=pe.net.mdtables
    raw=exact_method(tables,TYPE&0xffffff,GET&0xffffff,"get_Data","0000129074")
    body=CilMethodBody(_DnfileMethodBodyReader(pe,raw))
    need(raw.Flags.mdStatic and raw.ImplFlags.miIL and raw.ImplFlags.miManaged and
         not body.local_var_sig_tok and len(body.instructions)==len(decoded) and
         all(i.offset==a["offset"] and i.opcode.name==a["opcode"] and i.get_bytes().hex()==a["bytes"]
             for i,a in zip(body.instructions,decoded)) and len(body.exception_handlers)==1,
         "boot_settings_getter_raw_body_unverified")
    handler,=body.exception_handlers
    need(handler.exception_type==0 and handler.catch_type and handler.catch_type.table==1 and
         (handler.try_start,handler.try_end,handler.handler_start,handler.handler_end)==(66,91,91,112),
         "boot_settings_getter_handler_unverified")
    ref=at(tables,"TypeRef",handler.catch_type.rid)
    return resolve_catch_type(md,ref)


def resolve_catch_type(md,ref):
    # Metadata.resolve_ref is deliberately UnityEngine-only. Authenticate the
    # catch against the game's own signed mscorlib instead of name-only lookup.
    image=md.load(md.directory/"mscorlib.dll").net.mdtables
    definition=at(image,"Assembly",1)
    name=type_name(ref)
    need(identity(definition)[-1].hex()=="b77a5c561934e089" and
         same_assembly(ref.ResolutionScope,definition,"mscorlib") and
         name in {"System.Object","System.Exception","System.ArgumentException"},
         "boot_settings_getter_catch_scope_unverified")
    matches=[0x02000000|i for i,item in enumerate(rows(image,"TypeDef"),1) if type_name(item)==name]
    need(len(matches)==1,"boot_settings_getter_catch_type_unverified")
    return matches[0]


def emit_getter(methods,catch_tag):
    verify_archive(methods)
    need(type(catch_tag) is int and 0x02000000<catch_tag<=0x02ffffff,
         "boot_settings_getter_catch_type_unverified")
    return r'''
#include "cuphead_boot_settings.h"
#include "cuphead_object_arena.h"

int cup_aot_settings_data_get(void *opaque,unsigned char **out)
{
    CupBootSettingsGetter *state=opaque;
    const uint32_t generation=cup_rt_generation();
    if (!state || !out || !generation || state->generation!=generation)
        return 0;
    if (state->data) {
        if (!cup_rt_matches_payload(state->data,CUP_BOOT_SETTINGS_TYPE,56u)) return 0;
        *out=state->data;
        return 1;
    }
    if (state->busy || !state->audio_value || !state->has_key || !state->load_json ||
        !state->save || !state->apply)
        return 0;
    state->busy=1u;
    int ok=0;
    if (!state->original_audio_initialized) {
        state->original_audio_initialized=1u;
        uint32_t *slots[]={&state->original_audio.master_bits,&state->original_audio.sfx_bits,
                           &state->original_audio.music_bits};
        for (unsigned i=0;i<3u;++i)
            if (state->audio_value(state->context,i,slots[i])!=1 || generation!=cup_rt_generation())
                goto end;
    }
    uint32_t present=0;
    if (state->has_key(state->context,&present)!=1 || present>1u || generation!=cup_rt_generation())
        goto end;
    unsigned char *value=0;
    int route=CUP_BOOT_SETTINGS_JSON_CAUGHT;
    if (present) {
        route=state->load_json(state->context,CATCH_TAG,&value);
        if (generation!=cup_rt_generation()) goto end;
    }
    if (route==CUP_BOOT_SETTINGS_JSON_CAUGHT) {
        value=cup_rt_new(CUP_BOOT_SETTINGS_TYPE,56u);
        if (!value || !cup_aot_settings_data_ctor(value,&state->display,&state->original_audio) ||
            generation!=cup_rt_generation()) goto end;
        state->data=value;
        if (state->save(state->context,value)!=1 || generation!=cup_rt_generation()) goto end;
    } else if (route==CUP_BOOT_SETTINGS_JSON_OK) {
        if (value && !cup_rt_matches_payload(value,CUP_BOOT_SETTINGS_TYPE,56u)) goto end;
        state->data=value;
    } else goto end;
    if (state->data && (state->apply(state->context,state->data)!=1 || generation!=cup_rt_generation()))
        goto end;
    *out=state->data;
    ok=1;
end:
    state->busy=0;
    return ok;
}
'''.replace("CATCH_TAG",f"0x{catch_tag:08x}u")


SAVE,APPLY,HAS_KEY=0x06000f1a,0x06000f20,0x06000f22
IO_BODIES=(
    (SAVE,"Save","000001","a504e814ffa967a6b38cf0676b0e8c0010b0e2213aca7c05dc725c3d393d7a64"),
    (APPLY,"ApplySettings","000001","57f8d5a8d65f5ceae9f1ab6a21f2a62ee0e5a4287a96356db224f5cc432a3634"),
    (HAS_KEY,"hasKey","000002","dd1dac7f1beb095ad6f0908e3bdb0623b75bb9b4806d0af79469599488bd1cfc"),
)


def verify_io(md,methods):
    from .cuphead_transform_list_proof import exact_body
    pe=md.game
    t=pe.net.mdtables
    bodies={}
    for token,name,sig,digest in IO_BODIES:
        code,decoded=exact_body(pe,methods,TYPE&0xffffff,token&0xffffff,name,sig)
        raw=at(t,"MethodDef",token&0xffffff)
        need(raw.Flags.mdStatic and raw.ImplFlags.miManaged and raw.ImplFlags.miIL and
             sha256(b"".join(bytes(i.get_bytes()) for i in code)).hexdigest()==digest,
             "boot_settings_io_original_body_unverified")
        bodies[token]=code
    for rid,owner,method,sig,module in (
        (1294,"UnityEngine.JsonUtility","ToJson","00010e1c","UnityEngine.JSONSerializeModule"),
        (1698,"UnityEngine.PlayerPrefs","SetString","0002010e0e","UnityEngine.CoreModule"),
        (1699,"UnityEngine.PlayerPrefs","Save","000001","UnityEngine.CoreModule"),
        (1702,"UnityEngine.PlayerPrefs","HasKey","0001020e","UnityEngine.CoreModule"),
        (964,"System.Action","Invoke","200001","System.Core"),
    ):
        ref=at(t,"MemberRef",rid)
        need(table_name(ref.Class)=="TypeRef" and type_name(ref.Class.row)==owner and
             str(ref.Name)==method and blob(ref.Signature).hex()==sig,
             "boot_settings_io_wrong_member")
        if module=="System.Core":
            asm=md.load(md.directory/"System.Core.dll").net.mdtables
            definition=at(asm,"Assembly",1)
            targets=[r for r in rows(asm,"TypeDef") if type_name(r)==owner]
            need(len(targets)==1 and same_assembly(ref.Class.row.ResolutionScope,definition,module) and
                 identity(definition)[-1].hex()=="b77a5c561934e089",
                 "boot_settings_io_wrong_action_scope")
            linked=targets[0]
        else:
            _,linked,actual=md.resolve_ref(t,ref.Class.row)
            need(actual==module and type_name(linked)==owner,"boot_settings_io_wrong_unity_scope")
        need(sum(str(m.row.Name)==method and blob(m.row.Signature).hex()==sig and
                 bool(m.row.Flags.mdStatic)==(module!="System.Core") for m in linked.MethodList)==1,
             "boot_settings_io_wrong_linked_member")
    key_tokens={next(i.operand.value for i in bodies[token] if i.opcode.name=="ldstr")
                for token in (SAVE,HAS_KEY)}
    key_tokens|={int.from_bytes(bytes.fromhex(i["bytes"])[1:],"little")
                 for i in verify_archive(methods) if i["opcode"]=="ldstr"}
    need(len(key_tokens)==1,"boot_settings_io_different_key")
    key_token,=key_tokens
    need(key_token>>24==0x70,"boot_settings_io_invalid_key_token")
    key=pe.net.user_strings.get(key_token&0xffffff)
    text=getattr(key,"value",None)
    need(type(text) is str and 0<len(text)<=128,"boot_settings_io_invalid_key")
    return text


def emit_io(key):
    units=key.encode("utf-16-le","strict")
    literal=",".join(str(int.from_bytes(units[i:i+2],"little")) for i in range(0,len(units),2))
    return r'''
#include "cuphead_boot_settings.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"

unsigned char *cup_aot_settings_pref_key(void)
{
    const uint16_t units[]={PREF_KEY_UNITS};
    return cup_rt_intern_string(units,sizeof units/sizeof *units);
}

int cup_aot_settings_pref_has_key(CupBootSettingsIo *io,uint32_t *present)
{
    if (!io || !io->has_key || !present) return 0;
    const uint32_t generation=cup_rt_generation();
    unsigned char *key=cup_aot_settings_pref_key();
    uint32_t value=0;
    if (!key || io->has_key(io->context,key,&value)!=1 || value>1u || generation!=cup_rt_generation())
        return 0;
    *present=value;
    return 1;
}

int cup_aot_settings_pref_save(CupBootSettingsIo *io,unsigned char *data)
{
    if (!io || !io->to_json || !io->set_string || !io->flush ||
        !cup_rt_matches_payload(data,CUP_BOOT_SETTINGS_TYPE,56u)) return 0;
    const uint32_t generation=cup_rt_generation();
    unsigned char *value=0;
    uint32_t length=0;
    if (io->to_json(io->context,data,&value)!=1 || generation!=cup_rt_generation() ||
        !cup_rt_string_length(value,&length))
        return 0;
    unsigned char *key=cup_aot_settings_pref_key();
    return key && io->set_string(io->context,key,value)==1 && generation==cup_rt_generation() &&
        io->flush(io->context)==1 && generation==cup_rt_generation();
}

int cup_aot_settings_pref_apply(CupBootSettingsIo *io,const CupBootSettingsGetter *state)
{
    const uint32_t generation=cup_rt_generation();
    if (!io || !state || state->generation!=generation || !io->fetch_action) return 0;
    unsigned char *action=0;
    if (io->fetch_action(io->context,&action)!=1 || generation!=cup_rt_generation()) return 0;
    if (action && (!io->invoke_action || io->invoke_action(io->context,action)!=1 ||
                   generation!=cup_rt_generation()))
        return 0;
    /* Save reads the static again after the original event, not before it. */
    return cup_aot_settings_pref_save(io,state->data);
}
'''.replace("PREF_KEY_UNITS",literal)
