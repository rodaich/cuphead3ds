"""Lower the original StartScreen.Update state dispatch from the installed game."""
from hashlib import sha256
from pathlib import Path

from .cuphead_collision_layout import Metadata, blob, table_name, type_name
from .cuphead_playerinput_layout import playerinput_layout_from_metadata, prove_local_enum_i4
from .cuphead_stage_managed_storage import ASSET_LOADER_GAME_SHA, RawStorage
from .cuphead_transform_list_proof import (
    CilMethodBody, _DnfileMethodBodyReader, at, check_opcodes, exact_method,
)

OWNER=0x9b2
BODIES=(
    (0x3a36,"get_state","200011a6d0","6b881c2c504447408c33445d7af708dfa151c1c06eb50a11347a5fbfce4a6adf"),
    (0x3a3a,"Update","200001","ef79b6254743abe542c81cb7b3487538bc4ae73b7a961738b04b3c175d476c3a"),
    (0x3a3b,"UpdateSplashMDHR","200001","684888c0ebb17f374298b65ee2807526c066094c701bcc7ebbe1c1095f494fc1"),
    (0x3a3c,"UpdateTitleScreen","200001","4a6c26aed45e9c552ddcf2ccc444b79f9c827a707651c428fc9591823624fb0d"),
    (0x3a3d,"onPlayerJoined","20010111ab20","8e3f705c24fe193d3c786e33e5b443b79f5b7c04db62f113b36599f8bcb23878"),
)


def prove(pe):
    if sha256(pe.__data__).hexdigest()!=ASSET_LOADER_GAME_SHA:
        raise ValueError("title_update_original_image")
    table=pe.net.mdtables
    if str(table.TypeDef[OWNER-1].TypeName)!="StartScreen":
        raise ValueError("title_update_original_owner")
    for rid,name,signature,digest in BODIES:
        row=exact_method(table,OWNER,rid,name,signature)
        body=CilMethodBody(_DnfileMethodBodyReader(pe,row))
        code=body.instructions
        if row.Flags.mdStatic or not row.ImplFlags.miManaged or not row.ImplFlags.miIL or \
           body.exception_handlers or sha256(b"".join(i.get_bytes() for i in code)).hexdigest()!=digest:
            raise ValueError("title_update_original_body")
        if rid==0x3a3a:
            check_opcodes(code,edges={1:0x06003a36,11:0x06003a3b,14:0x06003a3c},
                          branches={5:10,8:13,9:16,12:16,15:16})
        if rid==0x3a3c:
            check_opcodes(code,edges={1:0x04004274,3:0x7003b966,4:0x06000bff,5:0x7003b6ec,
                          6:0x06000bff,12:0x06004425,15:0x0a00022b},branches={2:17})
        if rid==0x3a3d:
            check_opcodes(code,ops="ldarg.0 ldc.i4.1 stfld ret",edges={2:0x04004274})


def layout(md):
    table=md.game.net.mdtables
    if type_name(at(table,"TypeDef",0xac8))!="PlayerId":
        raise ValueError("title_update_original_player_id")
    prove_local_enum_i4(md,table.TypeDef.rows,0x2b20)

    # Behaviour.enabled in this exact script has no Unity event method to
    # invoke. Walk all managed ancestors, including the linked Unity engine
    # hierarchy, rather than treating a missing provider as success.
    tables=table
    owner=at(table,"TypeDef",OWNER)
    for _ in range(12):
        if any(str(e.row.Name) in ("OnDisable","OnEnable") for e in owner.MethodList):
            raise ValueError("title_update_unbound_enable_lifecycle")
        if type_name(owner)=="System.Object":
            break
        parent=owner.Extends
        kind=table_name(parent)
        if kind=="TypeDef":
            owner=parent.row
        elif kind=="TypeRef":
            scoped=parent.row.ResolutionScope
            if table_name(scoped)=="AssemblyRef" and str(scoped.row.Name)=="mscorlib":
                tables,owner=RawStorage(md,ASSET_LOADER_GAME_SHA).scoped(parent.row,"mscorlib","System.Object")
            else:
                tables,owner,_=md.resolve_ref(tables,parent.row)
        else:
            raise ValueError("title_update_unbound_enable_lifecycle")
    else:
        raise ValueError("title_update_unbound_enable_lifecycle")

    for owner,rid,name,sig in ((0x3b7,0xbff,"Play","0001010e"),
                              (0xafc,0x4425,"LoadScene","000501118be011abfc11abfc11ac0012abf4")):
        entry=exact_method(table,owner,rid,name,sig)
        if not entry.Flags.mdStatic or not entry.ImplFlags.miManaged or not entry.ImplFlags.miIL:
            raise ValueError("title_update_original_service")
    entry=at(table,"MemberRef",0x22b)
    if (str(entry.Name)!="set_enabled" or blob(entry.Signature).hex()!="20010102" or
            table_name(entry.Class)!="TypeRef" or type_name(entry.Class.row)!="UnityEngine.Behaviour"):
        raise ValueError("title_update_original_service")
    _,owner,module=md.resolve_ref(table,entry.Class.row)
    matches=[e.row for e in owner.MethodList if str(e.row.Name)=="set_enabled" and
             blob(e.row.Signature).hex()=="20010102"]
    if module!="UnityEngine.CoreModule" or len(matches)!=1 or matches[0].Flags.mdStatic:
        raise ValueError("title_update_original_service")
    report=RawStorage(md,ASSET_LOADER_GAME_SHA).build(("Assembly-CSharp.dll","","StartScreen"),
              (playerinput_layout_from_metadata(md,ASSET_LOADER_GAME_SHA),))
    abi=report["authoritative_component"]
    size=abi["instance_payload_bytes"]
    state,flag=(report["fields"][k] for k in ("0x0400426d","0x04004274"))
    if (abi["typedef_token"]!=0x020009b2 or not 0<size<=65532 or size%4 or
            any(x["owner_token"]!="0x020009b2" or x["object_size"]!=size for x in (state,flag)) or
            state["signature_hex"]!="0611a6d0" or flag["signature_hex"]!="0602" or
            not 0<=state["offset"]<=size-4 or state["offset"]%4 or
            not state["offset"]+4<=flag["offset"]<size):
        raise ValueError("title_update_original_layout")
    strings=[]
    for key in (0x3b966,0x3b6ec):
        value=getattr(md.game.net.user_strings.get(key),"value",None)
        if not isinstance(value,str) or not 0<len(value)<=64:
            raise ValueError("title_update_original_strings")
        raw=value.encode("utf-16-le")
        strings.append(",".join(str(int.from_bytes(raw[i:i+2],"little")) for i in range(0,len(raw),2)))
    return (size,state["offset"],flag["offset"],*strings)


def source(assembly):
    assembly=Path(assembly)
    if assembly.name!="Assembly-CSharp.dll" or assembly.is_symlink() or not assembly.is_file():
        raise ValueError("title_update_original_image")
    md=Metadata(assembly)
    try:
        prove(md.game)
        size,state,flag,confirm,select=layout(md)
    finally:
        md.close()
    return r'''#include "cuphead_title_update.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
#include "cuphead_unity_objects.h"

int cup_aot_title_update_original(const CupTitleUpdateCalls *ops,unsigned char *receiver)
{
    const uint32_t generation=cup_rt_generation();
    if (!generation || !ops || !ops->get_state || !ops->title_screen ||
        cup_rt_typeof(receiver)!=CUP_START_SCREEN_TAG) return 0;
    const CupTitleUpdateCalls calls=*ops;
    int32_t state=0;
    if (calls.get_state(calls.context,receiver,&state)!=1 ||
        generation!=cup_rt_generation() || cup_rt_typeof(receiver)!=CUP_START_SCREEN_TAG) return 0;
    /* State 1 calls UpdateSplashMDHR, proven ret-only. State 2 calls the
       exact UpdateTitleScreen entry. Every other value returns unchanged. */
    if (state!=2) return 1;
    return calls.title_screen(calls.context,receiver)==1 &&
           generation==cup_rt_generation();
}

static int valid_screen(const unsigned char *r)
{
    return cup_rt_matches_payload(r,CUP_START_SCREEN_TAG,@SIZE@);
}

int cup_aot_title_on_player_joined(unsigned char *receiver,int32_t player_id)
{
    (void)player_id; /* original callback ignores this signed System.Int32 enum */
    if (!valid_screen(receiver)) return 0;
    receiver[@FLAG@]=1u;
    return 1;
}

static int no_enable_message(void *unused,unsigned char *receiver,uint32_t enabled)
{
    (void)unused;
    (void)enabled;
    return valid_screen(receiver); /* exact original inheritance has no such callback */
}

int cup_aot_title_set_enabled(void *unused,unsigned char *receiver,uint32_t enabled)
{
    (void)unused;
    return valid_screen(receiver) &&
           cup_u_set_behaviour_enabled_scoped(receiver,CUP_START_SCREEN_TAG,enabled,no_enable_message,0);
}

int cup_aot_title_update_read_state(void *unused,unsigned char *receiver,int32_t *state)
{
    (void)unused;
    if (!state || !valid_screen(receiver)) return 0;
    const unsigned char *p=receiver+@STATE@;
    const uint32_t w=(uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
    *state=w<=INT32_MAX?(int32_t)w:-1-(int32_t)(UINT32_MAX-w);
    return 1;
}

int cup_aot_title_update_screen(void *opaque,unsigned char *receiver)
{
    const uint32_t generation=cup_rt_generation();
    if (!generation || !valid_screen(receiver)) return 0;
    if (!receiver[@FLAG@]) return 1;
    const CupTitleScreenServices *ops=opaque;
    if (!ops || !ops->play || !ops->load_scene || !ops->set_enabled) return 0;
    const CupTitleScreenServices calls=*ops;
    static const uint16_t confirm[]={@CONFIRM@},select[]={@SELECT@};
    unsigned char *name=cup_rt_intern_string(confirm,sizeof confirm/sizeof *confirm);
    if (!name || calls.play(calls.context,name)!=1 || generation!=cup_rt_generation()) return 0;
    name=cup_rt_intern_string(select,sizeof select/sizeof *select);
    if (!name || calls.play(calls.context,name)!=1 || generation!=cup_rt_generation()) return 0;
    if (calls.load_scene(calls.context,2,0,1,0,0)!=1 ||
        generation!=cup_rt_generation() || !valid_screen(receiver)) return 0;
    return calls.set_enabled(calls.context,receiver,0)==1 && generation==cup_rt_generation();
}
'''.replace("@SIZE@",str(size)).replace("@STATE@",str(state)).replace("@FLAG@",str(flag)).replace(
        "@CONFIRM@",confirm).replace("@SELECT@",select)
