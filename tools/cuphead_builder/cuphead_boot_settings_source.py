"""Authenticate SettingsData construction and the original Cuphead.Awake tail."""
from hashlib import sha256

from .cuphead_collision_layout import blob,identity,rows,table_name,type_name
from .cuphead_persistent_awake_proof import OWNER_AWAKE,verify_caller
from .cuphead_stage_managed_storage import RawStorage
from .cuphead_transform_list_proof import GAME,at,exact_body,same_assembly

TYPE=0x0200041d
CTOR,DEFAULTS,SHOW=0x06000f18,0x06000f29,0x06000a55
FIELD_DIGEST="44fe63dcd06f870e7f10fba2ff2dd28fbb403338974ca1bad4719bf90a587c94"
BODIES={
    CTOR:(0x41d,".ctor","200001","b4a7e4f90c0ee9f6547fd4fb86ed21435571e60060ab05a26ca0e25fd46b9aa3"),
    DEFAULTS:(0x41d,"SetCameraEffectDefaults","200001","5242388360a1fb22d27195c4663738bd1e7f11eac0b9b687e2125e7a26e0f8b3"),
    SHOW:(0x379,"get_ShowAchievements","000002","84a0936ff1fba6d2811d094757231685673447aed2170738872305076026a316"),
}


def need(ok,label):
    if not ok:
        raise ValueError(label)


def layout(fields):
    fields=tuple(fields)
    need(len(fields)==18 and sha256("\n".join(f"{tok} {name} {sig.hex()}" for tok,name,sig in fields)
                                   .encode("ascii")).hexdigest()==FIELD_DIGEST,
         "boot_settings_original_field_inventory_unverified")
    result,offset={},0
    for tok,name,sig in fields:
        width=1 if sig==b"\x06\x02" else 4
        need(sig in (b"\x06\x02",b"\x06\x08",b"\x06\x0c"),"boot_settings_unknown_storage")
        offset=(offset+width-1)&-width
        result[name]=(offset,width)
        offset+=width
    need(offset==56 and result["hasBootedUpGame"]==(0,1),"boot_settings_wrong_native_layout")
    return result


def verify_archive(methods):
    for token,(owner,name,sig,digest) in BODIES.items():
        row=methods[token]
        need(tuple(row.get(k) for k in ("assembly","declaring_type_token","name","signature_hex",
                                        "is_static","exception_handlers"))==
             (GAME,f"0x{0x02000000|owner:08x}",name,sig,token==SHOW,[]) and
             sha256(bytes.fromhex("".join(i["bytes"] for i in row["instructions"]))).hexdigest()==digest,
             "boot_settings_original_body_unverified")
    verify_caller(OWNER_AWAKE,methods[OWNER_AWAKE])
    by_offset={i["offset"]:i for i in methods[OWNER_AWAKE]["instructions"]}
    need(tuple(by_offset[k]["operand"].get("rid") for k in (0x8c9cc,0x8c9d1,0x8c9d7))==
         (0x0f19,0x183d,0x0a55) and
         by_offset[0x8c9dc]["operand"]==0x8ca08 and by_offset[0x8ca08]["opcode"]=="ret",
         "boot_settings_incorrect_original_tail")


def raw_layout(md,methods,digest):
    verify_archive(methods)
    t=md.game.net.mdtables
    result=at(t,"TypeDef",TYPE&0xffffff)
    base=result.Extends
    mono=md.load(md.directory/"mscorlib.dll").net.mdtables
    asm=at(mono,"Assembly",1)
    need(type_name(result)=="SettingsData" and result.Flags.tdAutoLayout and not result.Flags.tdAbstract and
         table_name(base)=="TypeRef" and type_name(base.row)=="System.Object" and
         same_assembly(base.row.ResolutionScope,asm,"mscorlib") and identity(asm)[-1].hex()=="b77a5c561934e089" and
         sum(type_name(row)=="System.Object" and not row.FieldList for row in rows(mono,"TypeDef"))==1,
         "boot_settings_invalid_object_base")
    storage=RawStorage(md,digest)
    need(id(result) not in storage.explicit and id(result) not in storage.generic,"boot_settings_invalid_object_layout")
    for token,(owner,name,sig,_) in BODIES.items():
        exact_body(md.game,methods,owner,token&0xffffff,name,sig)
    exact_body(md.game,methods,0x3ed,OWNER_AWAKE&0xffffff,"Awake","200001")
    getter=at(t,"MethodDef",0xf19)
    need(str(getter.Name)=="get_Data" and getter.Flags.mdStatic and blob(getter.Signature).hex()=="0000129074"
         and any(e.row is getter for e in result.MethodList),"boot_settings_wrong_get_data_type")
    ctor_ref=at(t,"MemberRef",0x18c)
    need(str(ctor_ref.Name)==".ctor" and blob(ctor_ref.Signature).hex()=="200001" and
         table_name(ctor_ref.Class)=="TypeRef" and type_name(ctor_ref.Class.row)=="System.Object" and
         same_assembly(ctor_ref.Class.row.ResolutionScope,asm,"mscorlib"),"boot_settings_wrong_object_constructor")
    resolution_ref=at(t,"TypeRef",0x36)
    res_core,resolution,res_module=md.resolve_ref(t,resolution_ref)
    need(res_module=="UnityEngine.CoreModule" and type_name(resolution)=="UnityEngine.Resolution" and
         resolution is at(res_core,"TypeDef",0x130),"boot_settings_wrong_resolution_scope")
    for rid,declaring,key,signature,core_rid,core_sig,instance in (
        (0x6a7,"UnityEngine.Screen","get_currentResolution","00001180d9",0x749,"00001184c0",False),
        (0x6a8,"UnityEngine.Resolution","get_width","200008",0x13a7,"200008",True),
        (0x6a9,"UnityEngine.Resolution","get_height","200008",0x13a9,"200008",True),
        (0x65b,"UnityEngine.Screen","get_fullScreen","000002",0x74d,"000002",False),
        (0x6aa,"UnityEngine.QualitySettings","get_vSyncCount","000008",0x56c,"000008",False),
    ):
        ref=at(t,"MemberRef",rid)
        need(table_name(ref.Class)=="TypeRef" and type_name(ref.Class.row)==declaring and
             str(ref.Name)==key and blob(ref.Signature).hex()==signature,"boot_settings_display_member_unverified")
        core,owner,module=md.resolve_ref(t,ref.Class.row)
        target=at(core,"MethodDef",core_rid)
        need(module=="UnityEngine.CoreModule" and type_name(owner)==declaring and
             any(m.row is target for m in owner.MethodList) and str(target.Name)==key and
             blob(target.Signature).hex()==core_sig and target.Flags.mdStatic!=instance,
             "boot_settings_display_binding_unverified")
    fields=tuple(storage.row_fields(result))
    layout(fields)
    return fields


def emit_native(methods,fields):
    verify_archive(methods)
    o=layout(fields)
    def offset(name):
        return o[name][0]
    return f'''
/* PRIVATE: generated for the exact original SettingsData constructor and Awake tail. */
#include "cuphead_boot_settings.h"
#include "cuphead_object_arena.h"
#include "cuphead_boot_statics.h"
#include "cuphead_unity_objects.h"

static void word(unsigned char *p,uint32_t value)
{{
    for (unsigned j=0;j<4;++j) p[j]=(unsigned char)(value>>(8u*j));
}}

int cup_aot_settings_data_ctor(unsigned char *object,const CupBootSettingsDisplay *display,
                               const CupBootSettingsAudio *audio)
{{
    if (!display || !display->resolution || !display->fullscreen || !display->vsync || !audio ||
        !cup_rt_matches_payload(object,CUP_BOOT_SETTINGS_TYPE,56u)) return 0;
    uint32_t width,height,value;
    const uint32_t generation=cup_rt_generation();
    object[{offset("canVibrate")}]=1u;
    word(object+{offset("language")},UINT32_MAX);
    word(object+{offset("overscan")},0u);
    word(object+{offset("chromaticAberration")},0x3f800000u);
    if (display->resolution(display->context,&width,&height)!=1 || generation!=cup_rt_generation()) return 0;
    word(object+{offset("screenWidth")},width);
    if (display->resolution(display->context,&width,&height)!=1 || generation!=cup_rt_generation()) return 0;
    word(object+{offset("screenHeight")},height);
    if (display->fullscreen(display->context,&value)!=1 || generation!=cup_rt_generation() || value>1u) return 0;
    object[{offset("fullScreen")}]=(unsigned char)value;
    if (display->vsync(display->context,&value)!=1 || generation!=cup_rt_generation()) return 0;
    word(object+{offset("vSyncCount")},value);
    word(object+{offset("masterVolume")},audio->master_bits);
    word(object+{offset("sFXVolume")},audio->sfx_bits);
    word(object+{offset("musicVolume")},audio->music_bits);
    object[{offset("hasBootedUpGame")}]=0u;
    object[{offset("chromaticAberrationEffect")}]=1u;
    object[{offset("noiseEffect")}]=1u;
    object[{offset("subtleBlurEffect")}]=1u;
    word(object+{offset("brightness")},0u);
    return 1;
}}

int cup_aot_boot_settings_resume(unsigned char *cuphead,CupBootSettingsGetData get_data,void *context)
{{
    const uint32_t generation=cup_rt_generation();
    unsigned char *current=0,*settings=0,*owner=0;
    if (!get_data || !cup_u_boot_read_current(&current) || cuphead!=current ||
        !cup_u_read_component_gameobject(cuphead,&owner) ||
        get_data(context,&settings)!=1 || generation!=cup_rt_generation() ||
        !cup_rt_matches_payload(settings,CUP_BOOT_SETTINGS_TYPE,56u)) return 0;
    const uint32_t has_booted=settings[{offset("hasBootedUpGame")}];
    if (has_booted>1u) return 0;
    /* Exact original Windows get_ShowAchievements() is ldc.i4.0; ret.
     * Do not clone the optional toast on this authenticated branch. */
    return 1;
}}
'''
