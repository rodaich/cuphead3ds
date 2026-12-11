"""Lower the original SettingsData getter with explicit Unity service boundaries."""
from hashlib import sha256

from .cuphead_boot_settings_source import GAME, TYPE, need
from .cuphead_collision_layout import CilMethodBody, _DnfileMethodBodyReader, identity, rows, type_name
from .cuphead_transform_list_proof import at, exact_method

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
    image,match,module=md.resolve_ref(tables,ref)
    # Bind the managed TypeDef that the exception dispatcher must use. The
    # provider classifies only an actual same-runtime managed exception.
    name=type_name(match)
    need(module=="mscorlib" and identity(at(image,"Assembly",1))[-1].hex()=="b77a5c561934e089"
         and name==type_name(ref) and
         name in {"System.Exception","System.ArgumentException"},
         "boot_settings_getter_catch_scope_unverified")
    return next(0x02000000|i for i,item in enumerate(rows(image,"TypeDef"),1) if item is match)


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
