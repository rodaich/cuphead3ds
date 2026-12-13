"""Lower the original nested title override iterator (not the title scene)."""
from hashlib import sha256

from .cuphead_boot_settings_source import layout,raw_layout
from .cuphead_collision_layout import blob,rows,table_name,type_name
from .cuphead_first_start_proof import MOVE,prove_iterator_storage,verify_archive as verify_entry
from .cuphead_stage_managed_storage import RawStorage
from .cuphead_transform_list_proof import (
    GAME,CilMethodBody,_DnfileMethodBodyReader,at,exact_body,same_assembly,
)

LABEL="start_title_original_unverified"
BODIES={
    0x06000a54:(0x379,"get_PreloadSettingsData","000002","84a0936ff1fba6d2811d094757231685673447aed2170738872305076026a316"),
    0x06003a43:(0x9b3,".ctor","200001","35063fe8f70a26e6e6e5b76c461da04bb3d8e0c1d6196a646fdc62780e7259dd"),
    0x06003af2:(0x9ce,".ctor","20010112a6cc","4d3cd71f3461ae23fa7abd77ae5677824eba153b7be463eb79208510dc73a811"),
    0x06003af3:(0x9ce,"GetTitleScreenOverrideStatus_cr","20011251128089","aa482fba21eb7b43830b3e6798efa5908e1de46ff92d4d86ab1b4da94e714dbd"),
    0x0600843b:(0x1567,".ctor","200001","35063fe8f70a26e6e6e5b76c461da04bb3d8e0c1d6196a646fdc62780e7259dd"),
    0x0600843c:(0x1567,"MoveNext","200002","5b1bf6bc98a481120a2645ed3460e7595ee16801223716a8f3ccb3e423716290"),
}
PARENT={61:0x06000a54,86:0x06003a43,87:0x04006044,90:0x04006044,
        91:0x06003af2,92:0x04006045,97:0x04006045,100:0x06003af3,101:0x0a00016c,
        102:0x04006058,108:0x0400605a,111:0x04006044,112:0x0400426c}


def need(ok):
    if not ok:
        raise ValueError(LABEL)


def verify_archive(game):
    verify_entry(game)
    for token,(owner,name,sig,digest) in BODIES.items():
        r=game[token]
        need(tuple(r.get(k) for k in ("assembly","declaring_type_token","name","signature_hex",
                                     "is_static","exception_handlers"))==
             (GAME,f"0x{0x02000000|owner:08x}",name,sig,token==0x06000a54,[]) and
             sha256(bytes.fromhex("".join(i["bytes"] for i in r["instructions"]))).hexdigest()==digest)
    code=game[MOVE]["instructions"]
    need(code[62]["operand"]==code[85]["offset"] and code[105]["operand"]==code[109]["offset"])
    for i,token in PARENT.items():
        body=bytes.fromhex(code[i]["bytes"])
        need(int.from_bytes(body[-4:],"little")==token and code[i]["operand"]["rid"]==(token&0xffffff))


def prove(md,game,digest):
    verify_archive(game)
    t=md.game.net.mdtables
    for token,(owner,name,sig,_) in BODIES.items():
        exact_body(md.game,game,owner,token&0xffffff,name,sig)
    exact_body(md.game,game,0xe8e,MOVE&0xffffff,"MoveNext","200002",
               edges=PARENT,branches={62:85,105:109})
    parent,sizes=prove_iterator_storage(md,digest,move_fields=True)
    for tok,sig,offset in (
            ("0x04006044","0612a6cc",0),("0x04006045","0612a738",4),
            ("0x04006057","06128fb8",76),("0x04006058","061c",80),
            ("0x04006059","0602",84),("0x0400605a","0608",88)):
        record=parent[tok]
        need(record["signature_hex"]==sig and record["offset"]==offset and record["object_size"]==92)
    need(sizes["0x02000e8e"]==92)
    coroutine_type=at(t,"TypeRef",0x11)
    core,handle,module=md.resolve_ref(t,coroutine_type)
    need(module=="UnityEngine.CoreModule" and type_name(handle)=="UnityEngine.Coroutine" and
         handle is at(core,"TypeDef",0x1b))
    fields=raw_layout(md,game,digest)
    settings_at,settings_width=layout(fields)["forceOriginalTitleScreen"]
    need(settings_width==1 and any(tok=="0x04001844" and name=="forceOriginalTitleScreen" and sig==b"\x06\x02"
                                   for tok,name,sig in fields))
    raw=RawStorage(md,digest)
    clr=md.load(md.directory/"mscorlib.dll")
    ct=clr.net.mdtables
    asm=at(ct,"Assembly",1)
    roots=[r for r in rows(ct,"TypeDef") if type_name(r)=="System.Object"]
    need(len(roots)==1 and not roots[0].FieldList)
    ctor=[r.row for r in roots[0].MethodList if str(r.row.Name)==".ctor" and blob(r.row.Signature)==b"\x20\x00\x01"]
    need(len(ctor)==1)
    body=CilMethodBody(_DnfileMethodBodyReader(clr,ctor[0]))
    need(not body.exception_handlers and b"".join(i.get_bytes() for i in body.instructions)==b"\x2a")
    data,override,child=(at(t,"TypeDef",i) for i in (0x9b3,0x9ce,0x1567))
    need(tuple(str(r.TypeName) for r in (data,override,child))==
         ("InitialLoadData","PlatformHandlingTitleScreenOverride","<GetTitleScreenOverrideStatus_cr>c__Iterator0"))
    need(sum(n.NestedClass.row is child and n.EnclosingClass.row is override for n in rows(t,"NestedClass"))==1)
    for r in (data,override,child):
        base=r.Extends
        need(r.Flags.tdAutoLayout and not r.Flags.tdAbstract and id(r) not in raw.explicit and id(r) not in raw.generic
             and table_name(base)=="TypeRef" and type_name(base.row)=="System.Object"
             and same_assembly(base.row.ResolutionScope,asm,"mscorlib"))
    need(tuple(raw.row_fields(data))==(("0x04004276","forceOriginalTitleScreen",b"\x06\x02"),))
    need(tuple(raw.row_fields(override))==(("0x040042b0","startScreenLoadData",b"\x06\x12\xa6\xcc"),))
    need(tuple(raw.row_fields(child))==(
        ("0x04008f10","$this",b"\x06\x12\xa7\x38"),
        ("0x04008f11","$current",b"\x06\x1c"),
        ("0x04008f12","$disposing",b"\x06\x02"),
        ("0x04008f13","$PC",b"\x06\x08"),
    ))
    return settings_at


def emit(game,settings_at):
    verify_archive(game)
    need(type(settings_at) is int and 0<=settings_at<56)
    return r"""
#include "cuphead_start_title.h"
#include "cuphead_boot_settings.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

static uint32_t title_word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static void title_put(unsigned char *p,uint32_t n)
{
    for (unsigned i=0;i<4u;++i) p[i]=(unsigned char)(n>>(8u*i));
}

int cup_start_title_factory(unsigned char **load,unsigned char **owner,unsigned char **iterator)
{
    if (!load || !owner || !iterator || load==owner || load==iterator || owner==iterator) return 0;
    unsigned char *a=cup_rt_new(CUP_START_TITLE_DATA,1u);
    if (!a) return 0;
    unsigned char *b=cup_rt_new(CUP_START_TITLE_OVERRIDE,4u);
    if (!b || !cup_rt_store_ref(b,a,CUP_START_TITLE_DATA)) return 0;
    unsigned char *c=cup_rt_new(CUP_START_TITLE_ITERATOR,16u);
    if (!c || !cup_rt_store_ref(c,b,CUP_START_TITLE_OVERRIDE)) return 0;
    *load=a;
    *owner=b;
    *iterator=c;
    return 1;
}

int cup_start_title_move_original(void *opaque,unsigned char *it,uint32_t *more,unsigned char **current)
{
    const CupStartTitleSource *s=opaque;
    if (!more || !current || !cup_rt_matches_payload(it,CUP_START_TITLE_ITERATOR,16u)) return 0;
    uint32_t before=title_word(it+12u);
    title_put(it+12u,UINT32_MAX);
    if (before<2u) {
        title_put(it+4u,0u);
        if (!it[8]) title_put(it+12u,before+1u);
        *current=0;
        *more=1u;
        return 1;
    }
    if (before==2u) {
        const uint32_t g=cup_rt_generation();
        unsigned char *owner=(unsigned char *)(uintptr_t)title_word(it);
        if (!cup_rt_matches_payload(owner,CUP_START_TITLE_OVERRIDE,4u)) return 0;
        unsigned char *load=(unsigned char *)(uintptr_t)title_word(owner),*settings=0;
        if (!s || !s->settings || !s->settings(s->context,&settings) || g!=cup_rt_generation() ||
            !cup_rt_matches_payload(settings,CUP_BOOT_SETTINGS_TYPE,56u) ||
            !cup_rt_matches_payload(load,CUP_START_TITLE_DATA,1u) || settings[@OFFSET@]>1u) return 0;
        load[0]=settings[@OFFSET@];
    }
    *more=0;
    return 1;
}

int cup_start_title_move_parent(void *opaque,unsigned char *it,uint32_t *more,unsigned char **current)
{
    CupStartTitleParent *s=opaque;
    if (!s || !s->later.move || !more || !current ||
        !cup_rt_matches_payload(it,CUP_FIRST_START_ITERATOR,92u)) return 0;
    uint32_t pc=title_word(it+88u);
    if (pc>=6u && pc<20u) return s->later.move(s->later.context,it,more,current);
    /* PC5 is unreachable in this original assembly's false preload branch.
       Never substitute a completion for the original online/cloud path. */
    if (pc!=4u || !s->start_child || !s->source.settings) return 0;
    const uint32_t g=cup_rt_generation();
    unsigned char *receiver=(unsigned char *)(uintptr_t)title_word(it+76u);
    unsigned char *game_object=0;
    if (cup_rt_typeof(receiver)!=CUP_FIRST_START_RECEIVER ||
        !cup_u_read_component_gameobject(receiver,&game_object)) return 0;
    title_put(it+88u,UINT32_MAX);
    unsigned char *load=0,*owner=0,*child=0,*handle=0;
    if (!cup_start_title_factory(&load,&owner,&child) ||
        !cup_rt_store_ref(it,load,CUP_START_TITLE_DATA) ||
        !cup_rt_store_ref(it+4u,owner,CUP_START_TITLE_OVERRIDE) ||
        !s->start_child(s->context,receiver,child,cup_start_title_move_original,&s->source,&handle) ||
        g!=cup_rt_generation() ||
        cup_rt_typeof(handle)!=CUP_START_TITLE_HANDLE ||
        title_word(child+12u)!=1u || title_word(child+4u)!=0u ||
        !cup_rt_store_ref(it+80u,handle,CUP_START_TITLE_HANDLE)) return 0;
    if (!it[84]) title_put(it+88u,6u);
    *current=handle;
    *more=1u;
    return 1;
}
""".replace("@OFFSET@",str(settings_at))


def verify_arm11(source,settings_at,compiler):
    from .cuphead_player_template_native import run_private_arm11
    run_private_arm11(source+r"""
static _Alignas(8) unsigned char arena[32768];
#include "cuphead_unity_create.h"
static unsigned char *value,*parent,*receiver;
static unsigned good,calls,reset;
static CupFirstStart scheduler;
static CupStartTitleCoroutine coroutine;
static int settings(void *context,unsigned char **out)
{
    if (context!=&good) return 0;
    ++calls;
    if (reset) return cup_rt_bind_arena(arena,sizeof arena);
    if (!good) return 0;
    *out=value;
    return 1;
}
static int later(void *ctx,unsigned char *it,uint32_t *more,unsigned char **current)
{
    (void)current;
    const unsigned char *d=(const unsigned char *)(uintptr_t)title_word(it);
    if (ctx!=&scheduler || it!=parent || title_word(it+88u)!=6u || calls!=1u ||
        title_word(it+80u)!=(uint32_t)(uintptr_t)coroutine.handle ||
        !cup_rt_matches_payload(d,CUP_START_TITLE_DATA,1u) || d[0]!=1u) return 0;
    *more=0u;
    return 1;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    value=cup_rt_new(CUP_BOOT_SETTINGS_TYPE,56u);
    unsigned char *load=0,*owner=0,*iter=0,*current=value;
    unsigned more=3;
    const CupStartTitleSource source={&good,settings};
    if (!value || !cup_start_title_factory(&load,&owner,&iter) || !load || load[0] ||
        !cup_rt_matches_payload(owner,CUP_START_TITLE_OVERRIDE,4u) ||
        !cup_rt_matches_payload(iter,CUP_START_TITLE_ITERATOR,16u)) return 2;
    for (unsigned i=0;i<2;++i) {
        current=value;
        if (!cup_start_title_move_original((void *)&source,iter,&more,&current) ||
            more!=1u || current || calls || title_word(iter+12u)!=i+1u) return 3;
    }
    good=1;
    value[@TEST_OFFSET@]=1;
    if (!cup_start_title_move_original((void *)&source,iter,&more,&current) ||
        more || calls!=1u || load[0]!=1u || title_word(iter+12u)!=UINT32_MAX) return 4;
    value[@TEST_OFFSET@]=0;
    if (!cup_start_title_move_original((void *)&source,iter,&more,&current) || more || calls!=1u || load[0]!=1u)
        return 5;
    if (!cup_start_title_factory(&load,&owner,&iter)) return 6;
    iter[8]=1;
    if (!cup_start_title_move_original((void *)&source,iter,&more,&current) || more!=1u ||
        title_word(iter+12u)!=UINT32_MAX ||
        !cup_start_title_move_original((void *)&source,iter,&more,&current) || more || load[0] || calls!=1u)
        return 7;
    if (!cup_start_title_factory(&load,&owner,&iter)) return 8;
    title_put(iter+12u,2u);
    value[@TEST_OFFSET@]=2;
    if (cup_start_title_move_original((void *)&source,iter,&more,&current) || load[0] || calls!=2u)
        return 9;
    title_put(iter+12u,2u);
    reset=1;
    if (cup_start_title_move_original((void *)&source,iter,&more,&current) ||
        cup_start_title_move_original((void *)&source,iter,&more,&current)) return 10;
    reset=calls=0;
    value=cup_rt_new(CUP_BOOT_SETTINGS_TYPE,56u);
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    receiver=cup_rt_new(CUP_FIRST_START_RECEIVER,4u);
    parent=cup_rt_new(CUP_FIRST_START_ITERATOR,92u);
    if (!value || !go || !receiver || !parent || !cup_u_register(go,go) ||
        !cup_u_register(receiver,go) || !cup_rt_store_ref(parent+76u,receiver,CUP_FIRST_START_RECEIVER)) return 11;
    value[@TEST_OFFSET@]=1;
    title_put(parent+88u,4u);
    CupStartTitleParent s={&coroutine,source,cup_start_title_coroutine_start,{later,&scheduler}};
    if (!cup_start_title_coroutine_bind(&coroutine,&scheduler,cup_start_title_move_original) ||
        cup_start_title_coroutine_bind(&coroutine,&scheduler,cup_start_title_move_original) ||
        cup_first_start(&scheduler,1u,receiver,parent,cup_start_title_move_parent,&s)!=CUP_FIRST_START_HANDOFF ||
        !cup_first_start_yielded(&scheduler,&current) || current!=coroutine.handle || calls ||
        cup_first_start_poll_handoff(&scheduler,2u,cup_start_title_coroutine_poll,&coroutine)!=CUP_FIRST_START_HANDOFF ||
        calls || cup_first_start_poll_handoff(&scheduler,3u,cup_start_title_coroutine_poll,&coroutine)!=CUP_FIRST_START_DONE ||
        calls!=1u || !coroutine.done) return 12;
    return 0;
}
""".replace("@TEST_OFFSET@",str(settings_at)),compiler,extra_sources=("cuphead_first_start.c","cuphead_start_title_coroutine.c"))
