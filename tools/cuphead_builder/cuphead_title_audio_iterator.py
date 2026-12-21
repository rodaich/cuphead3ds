"""Lower the successful asynchronous outer AssetBundleLoader iterator for AudioClip."""
from hashlib import sha256
from pathlib import Path

from .cuphead_collision_layout import Metadata, blob, table_name, type_name
from .cuphead_stage_managed_storage import ASSET_LOADER_GAME_SHA
from .cuphead_transform_list_proof import CilMethodBody, _DnfileMethodBodyReader, at, check_opcodes, exact_method


def need(ok):
    if not ok:
        raise ValueError("title_audio_original_iterator_contract")


def prove(md):
    p=md.game
    need(sha256(p.__data__).hexdigest()==ASSET_LOADER_GAME_SHA)
    t=p.net.mdtables
    for owner,rid,name,sig,digest in (
        (0x3a1,0xb5d,"LoadMusic","000212450e15125d01128121",
         "d412c097fa8db888334403434a476da869cf57a38790ae124d8103dd4eaaa870"),
        (0x3a1,0xb64,"loadAsset","30010412510e118e880e15125d011e00",
         "cec6fb49dd5033a52824993e479288dc79346b7b01a687c74c4881fb552630ed"),
        (0xe6c,0x5aa6,"MoveNext","200002",
         "c4e34fe9533732046478c29b5a7776d1f6d630be0f8eca5c9c147767b0fc3f67"),
    ):
        method=exact_method(t,owner,rid,name,sig)
        b=CilMethodBody(_DnfileMethodBodyReader(p,method))
        need(method.ImplFlags.miManaged and method.ImplFlags.miIL and not b.exception_handlers and
             sha256(b"".join(i.get_bytes() for i in b.instructions)).hexdigest()==digest)
    check_opcodes(b.instructions,edges={9:0x06000b6b,12:0x06000b6c,20:0x0a00052d,
        31:0x06000b62,32:0x0a00016c,47:0x0a00053b,55:0x2b000051,
        72:0x0a000540,75:0x0a000541,102:0x06000b6b,105:0x06000b6c},
        branches={21:49,80:102,82:102,87:102})
    need(b.instructions[81].operand.value==0x06003a50)
    for rid,kind,index,sig in ((0x4b,"MethodDef",0xb64,"0a01128121"),
                               (0x51,"MemberRef",0x53d,"0a011300")):
        spec=at(t,"MethodSpec",rid)
        need(blob(spec.Instantiation).hex()==sig and table_name(spec.Method)==kind and spec.Method.row_index==index)
    ref=at(t,"TypeRef",0x48)
    need(type_name(ref)=="UnityEngine.AudioClip" and str(ref.ResolutionScope.row.Name)=="UnityEngine.AudioModule")
    need(type_name(at(t,"TypeRef",0x21))!="UnityEngine.AudioClip")
    for rid,name,sig in ((0x52d,"TryGetValue","2002021300101301"),(0x53b,"get_Item","200113011300"),
                         (0x53d,"LoadAssetAsync","3001011283650e"),(0x540,"get_asset","2000128205"),
                         (0x541,"Invoke","2001011300")):
        ref=at(t,"MemberRef",rid)
        need(str(ref.Name)==name and blob(ref.Signature).hex()==sig)
    for rid,name,sig,ops,index in (
        (0xb6b,"get_loadCounter","000008","ldsfld ret",0),
        (0xb6c,"set_loadCounter","00010108","ldarg.0 stsfld ret",1)):
        m=exact_method(t,0x3a1,rid,name,sig)
        counter=CilMethodBody(_DnfileMethodBodyReader(p,m))
        need(m.Flags.mdStatic and m.ImplFlags.miManaged and m.ImplFlags.miIL and not counter.exception_handlers)
        check_opcodes(counter.instructions,ops=ops,edges={index:0x04001509})
    field=at(t,"Field",0x1509)
    need(field.Flags.fdStatic and blob(field.Signature).hex()=="0608")


def source(assembly):
    assembly=Path(assembly)
    need(assembly.name=="Assembly-CSharp.dll" and assembly.is_file() and not assembly.is_symlink())
    md=Metadata(assembly)
    try:
        prove(md)
    finally:
        md.close()
    return C


C=r'''#include "cuphead_title_audio_iterator.h"
#include "cuphead_title_audio_clip_type.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
#include "cuphead_start_preload.h"

#define FIRST 1u
#define DONE 4u
#define FAILED 5u

static int live(const CupTitleAudioIterator *s)
{
    return s && s->owner==s && s->generation && s->generation==cup_rt_generation() &&
        cup_rt_typeof(s->coroutine)==s->coroutine_type;
}

int cup_aot_title_audio_iterator_bind(CupTitleAudioIterator *s,const CupTitleAudioIteratorOps *ops,
    unsigned char *key,unsigned char *option,unsigned char *coroutine,uint32_t coroutine_type,uint32_t location)
{
    uint32_t length;
    if (!s || s->owner || s->generation || s->state || !ops || !ops->read_counter || !ops->write_counter ||
        !ops->find_bundle || !ops->start_bundle || !ops->poll || !ops->read_bundle || !ops->start_clip ||
        !ops->read_clip || !ops->finish || !ops->unload_immediately || location>1u || coroutine_type<=0x02000000u || coroutine_type>0x02ffffffu ||
        cup_rt_typeof(coroutine)!=coroutine_type || !cup_rt_matches_payload(option,CUP_START_ASSET_OPTION,8u) ||
        !cup_rt_string_length(key,&length) || !length || !cup_rt_generation()) return 0;
    for (unsigned i=0;i<8u;++i) if (option[i]) return 0;
    *s=(CupTitleAudioIterator){.owner=s,.ops=*ops,.key=key,.option=option,.coroutine=coroutine,
        .generation=cup_rt_generation(),.coroutine_type=coroutine_type,.state=FIRST,.location=(uint8_t)location};
    return 1;
}

static int counter(CupTitleAudioIterator *s,uint32_t delta)
{
    uint32_t value;
    const CupTitleAudioIteratorOps *o=&s->ops;
    return o->read_counter(o->context,&value)==1 && live(s) &&
        o->write_counter(o->context,value+delta)==1 && live(s);
}

static int step(CupTitleAudioIterator *s)
{
    const CupTitleAudioIteratorOps *o=&s->ops;
    uint32_t bundle=0,handle=0;
    if (s->state==FIRST) {
        uint32_t found=2;
        if (!counter(s,1u) || o->find_bundle(o->context,s->key,&found,&bundle)!=1 ||
            !live(s) || found>1u || ((bundle!=0)!=(found!=0))) return CUP_TITLE_AUDIO_FAILED;
        if (!found) {
            if (o->start_bundle(o->context,s->key,&handle)!=1 || !handle || !live(s))
                return CUP_TITLE_AUDIO_FAILED;
            s->state=2u;
            s->yielded=handle;
            return CUP_TITLE_AUDIO_WAIT;
        }
    } else {
        uint32_t ready=2;
        if (o->poll(o->context,s->state==2u?CUP_TITLE_AWAIT_BUNDLE:CUP_TITLE_AWAIT_CLIP,
                    s->yielded,&ready)!=1 || ready>1u || !live(s)) return CUP_TITLE_AUDIO_FAILED;
        if (!ready) return CUP_TITLE_AUDIO_WAIT;
        if (s->state==2u) {
            if (o->read_bundle(o->context,s->key,s->yielded,&bundle)!=1 || !bundle || !live(s))
                return CUP_TITLE_AUDIO_FAILED;
        } else {
            unsigned char *clip=0;
            if (o->read_clip(o->context,s->yielded,&clip)!=1 || !live(s) ||
                cup_rt_typeof(clip)!=CUP_TITLE_AUDIO_CLIP_HANDLE ||
                o->finish(o->context,s->key,s->option,s->coroutine,clip)!=1 || !live(s))
                return CUP_TITLE_AUDIO_FAILED;
            /* Preserve the DLC service query in order. Only the final
             * type-specific removal and Unload are SpriteAtlas-only. */
            if (s->location==1u) {
                uint32_t enabled=2;
                if (o->unload_immediately(o->context,&enabled)!=1 || enabled>1u || !live(s))
                    return CUP_TITLE_AUDIO_FAILED;
            }
            if (!counter(s,UINT32_MAX)) return CUP_TITLE_AUDIO_FAILED;
            s->state=DONE;
            s->yielded=0;
            return CUP_TITLE_AUDIO_DONE;
        }
    }
    if (o->start_clip(o->context,s->key,bundle,&handle)!=1 || !handle || !live(s))
        return CUP_TITLE_AUDIO_FAILED;
    s->yielded=handle;
    s->state=3u;
    return CUP_TITLE_AUDIO_WAIT;
}

int cup_aot_title_audio_iterator_step(CupTitleAudioIterator *s,uint32_t frame)
{
    if (!live(s) || s->busy || !frame || frame<s->frame) return CUP_TITLE_AUDIO_REJECT;
    if (s->state==DONE) return CUP_TITLE_AUDIO_DONE;
    if (s->state==FAILED) return CUP_TITLE_AUDIO_FAILED;
    if (s->state<FIRST || s->state>3u) return CUP_TITLE_AUDIO_REJECT;
    if (frame==s->frame) return CUP_TITLE_AUDIO_WAIT;
    s->frame=frame;
    s->busy=1u;
    const int result=step(s);
    s->busy=0u;
    if (result==CUP_TITLE_AUDIO_FAILED) s->state=FAILED;
    return result;
}
'''
