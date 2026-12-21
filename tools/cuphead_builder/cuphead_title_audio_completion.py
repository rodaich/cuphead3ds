"""Lower the original AssetLoader<AudioClip> completion callback, not its coroutine."""
from hashlib import sha256
from pathlib import Path

from .cuphead_collision_layout import Metadata, blob, rows, table_name
from .cuphead_stage_managed_storage import ASSET_LOADER_GAME_SHA
from .cuphead_transform_list_proof import CilMethodBody, _DnfileMethodBodyReader, at, check_opcodes, exact_method


def need(ok):
    if not ok:
        raise ValueError("title_audio_completion_original_contract")


def prove(md):
    p=md.game
    need(sha256(p.__data__).hexdigest()==ASSET_LOADER_GAME_SHA)
    t=p.net.mdtables
    loader=at(t,"TypeDef",0x3af)
    need(str(loader.TypeName)=="MusicLoader" and table_name(loader.Extends)=="TypeSpec" and
         blob(loader.Extends.row.Signature).hex()=="15128e9001128121")
    entry=exact_method(t,0x3af,0xba3,"loadAsset","200212450e15125d01128121")
    forward=CilMethodBody(_DnfileMethodBodyReader(p,entry))
    check_opcodes(forward.instructions,ops="ldarg.1 ldarg.2 call ret",edges={2:0x06000b5d})
    need(not forward.exception_handlers)
    method=exact_method(t,0xe70,0x5abe,"<>m__0","2001011300")
    owner=at(t,"TypeDef",0xe70)
    need(len([n for n in rows(t,"NestedClass") if n.NestedClass.row is owner and
              n.EnclosingClass.row is at(t,"TypeDef",0x3a4)])==1 and not method.Flags.mdStatic and
         method.ImplFlags.miManaged and method.ImplFlags.miIL)
    body=CilMethodBody(_DnfileMethodBodyReader(p,method))
    code=body.instructions
    need(sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==
         "cbb784b6c195a75de829ecb09114a6519d5b4051a58ae67fbe2fbbce9b609ec1")
    region,=body.exception_handlers
    need((region.exception_type,region.try_start,region.try_end,region.handler_start,region.handler_end)==
         (2,64,107,107,121))
    check_opcodes(code,edges={7:0x0a000580,8:0x0a000581,14:0x0a00059d,17:0x0a00057d,
          18:0x0a00059e,22:0x0a00059f,28:0x0a000573,30:0x0a0005a0,35:0x0a00016b,
          42:0x0a0005a1},branches={20:29,25:29,31:21,32:37})
    for rid,name,sig in ((0x581,"cacheAsset","2002010e15128e940213001300"),
                         (0x59d,"get_Item","200113011300"),(0x59e,"GetEnumerator","20001511825d011300"),
                         (0x59f,"get_Current","20001300"),(0x573,"Invoke","2001011300"),
                         (0x5a0,"MoveNext","200002"),(0x16b,"Dispose","200001"),
                         (0x5a1,"Remove","2001021300")):
        edge=at(t,"MemberRef",rid)
        need(str(edge.Name)==name and blob(edge.Signature).hex()==sig)


def source(assembly):
    assembly=Path(assembly)
    need(assembly.name=="Assembly-CSharp.dll" and assembly.is_file() and not assembly.is_symlink())
    md=Metadata(assembly)
    try:
        prove(md)
    finally:
        md.close()
    return r"""#include "cuphead_title_audio_completion.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
#include "cuphead_title_audio_clip_type.h"
#include "cuphead_start_preload.h"

#define MUSIC UINT32_C(0x020003af)

int cup_aot_title_audio_complete(const CupTitleAudioCompletion *ops,unsigned char *loader,
    unsigned char *key,unsigned char *option,unsigned char *clip)
{
    const uint32_t g=cup_rt_generation();
    uint32_t len;
    if (!g || !ops || !ops->admit || !ops->cache || !ops->operation || !ops->start_handlers || !ops->next ||
        !ops->current || !ops->invoke || !ops->dispose || !ops->remove ||
        cup_rt_typeof(loader)!=MUSIC || cup_rt_typeof(clip)!=CUP_TITLE_AUDIO_CLIP_HANDLE ||
        !cup_rt_matches_payload(option,CUP_START_ASSET_OPTION,8u) || !cup_rt_string_length(key,&len) || !len) return 0;
    for (unsigned i=0;i<8u;++i) if (option[i]) return 0;
    const CupTitleAudioCompletion s=*ops;
    unsigned char *operation=0;
    uint32_t cursor[4]={0};
    if (s.admit(s.context,loader,key,clip,option)!=1 || g!=cup_rt_generation() ||
        s.cache(s.context,loader,key,clip,option)!=1 || g!=cup_rt_generation() ||
        s.operation(s.context,loader,key,&operation)!=1 || !operation || g!=cup_rt_generation() ||
        s.start_handlers(s.context,operation,cursor)!=1 || g!=cup_rt_generation()) return 0;
    /* Mono foreach: null entries are skipped. Stop on the first refusing
       service, including version mutation; Dispose is still executed
       while the arena is live. Do not remove the operation on failure. */
    int ok=1;
    for (;;) {
        uint32_t more=2u;
        if (s.next(s.context,cursor,&more)!=1 || more>1u || g!=cup_rt_generation()) {
            ok=0;
            break;
        }
        if (!more) break;
        unsigned char *handler=0;
        if (s.current(s.context,cursor,&handler)!=1 || g!=cup_rt_generation() ||
            (handler && s.invoke(s.context,handler,clip)!=1) || g!=cup_rt_generation()) {
            ok=0;
            break;
        }
    }
    if (g!=cup_rt_generation() || s.dispose(s.context,cursor)!=1 ||
        g!=cup_rt_generation() || !ok) return 0;
    return s.remove(s.context,loader,key)==1 && g==cup_rt_generation();
}
"""
