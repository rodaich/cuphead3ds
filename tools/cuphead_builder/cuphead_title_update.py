"""Lower the original StartScreen.Update state dispatch from the installed game."""
from hashlib import sha256
from pathlib import Path

from .cuphead_stage_managed_storage import ASSET_LOADER_GAME_SHA
from .cuphead_transform_list_proof import (
    CilMethodBody, _DnfileMethodBodyReader, check_opcodes, exact_method,
)

OWNER=0x9b2
BODIES=(
    (0x3a36,"get_state","200011a6d0","6b881c2c504447408c33445d7af708dfa151c1c06eb50a11347a5fbfce4a6adf"),
    (0x3a3a,"Update","200001","ef79b6254743abe542c81cb7b3487538bc4ae73b7a961738b04b3c175d476c3a"),
    (0x3a3b,"UpdateSplashMDHR","200001","684888c0ebb17f374298b65ee2807526c066094c701bcc7ebbe1c1095f494fc1"),
    (0x3a3c,"UpdateTitleScreen","200001","4a6c26aed45e9c552ddcf2ccc444b79f9c827a707651c428fc9591823624fb0d"),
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


def source(assembly):
    import dnfile
    assembly=Path(assembly)
    if assembly.name!="Assembly-CSharp.dll" or assembly.is_symlink() or not assembly.is_file():
        raise ValueError("title_update_original_image")
    pe=dnfile.dnPE(str(assembly))
    try:
        prove(pe)
    finally:
        pe.close()
    return r'''#include "cuphead_title_update.h"
#include "cuphead_object_arena.h"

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
'''
