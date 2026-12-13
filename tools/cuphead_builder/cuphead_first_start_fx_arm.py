"""Translate the original state-2 screen-effect calls and null-yield edge."""
from hashlib import sha256

from .cuphead_collision_layout import blob,rows,table_name,type_name
from .cuphead_first_start_arm import _flow
from .cuphead_first_start_proof import MOVE
from .cuphead_start_fx_source import verified_route
from .cuphead_transform_list_proof import at,exact_body,exact_method,CilMethodBody,_DnfileMethodBodyReader

HEAP=0x06000a58
LABEL="first_start_screen_fx_unverified"
EDGES={30:0x06000b8f,31:0x0a00065e,33:0x2b000074,35:0x0a000660,36:0x06000d54,
       37:HEAP,53:0x04006058,55:0x04006059,59:0x0400605a}


def need(ok):
    if not ok:
        raise ValueError(LABEL)


def verify_archive(game):
    _flow(game)
    verified_route(game)
    code=game[MOVE]["instructions"]
    heap=game[HEAP]
    need(heap["declaring_type_token"]=="0x02000379" and heap["name"]=="get_ForceAdditionalHeapMemory"
         and heap["signature_hex"]=="000002" and heap["is_static"] and not heap["exception_handlers"]
         and "".join(x["bytes"] for x in heap["instructions"])=="162a"
         and code[38]["operand"]==code[61]["offset"] and code[56]["operand"]==code[60]["offset"]
         and code[60]["operand"]==code[410]["offset"])
    for i,token in EDGES.items():
        need(int.from_bytes(bytes.fromhex(code[i]["bytes"])[-4:],"little")==token and
             code[i]["operand"]["rid"]==token&0xffffff)
    return code[29]["operand"]["value"]


def prove_query(md,t,member):
    owner=member.Class
    need(table_name(owner)=="TypeRef" and type_name(owner.row)=="UnityEngine.Object" and
         blob(member.Signature).hex()=="1001001e00")
    core,object_type,module=md.resolve_ref(t,owner.row)
    need(module=="UnityEngine.CoreModule" and object_type is at(core,"TypeDef",0xc3))
    pe=md.files[md.directory/(module+".dll")]
    for rid,sig,digest in (
        (0xfad,"1001001e00","80be7f34c647c66d9f1f51f5c231f5bb5f2ee7847239a6e622b881dc75cad712"),
        (0xfaf,"000112830c121d","32e5e5ba638bc2051538d38e317ef533f5b262ef988c8999ffc65df298b1f439"),
    ):
        raw=exact_method(core,0xc3,rid,"FindObjectOfType",sig)
        body=CilMethodBody(_DnfileMethodBodyReader(pe,raw))
        need(raw.Flags.mdStatic and not body.exception_handlers and
             sha256(b"".join(i.get_bytes() for i in body.instructions)).hexdigest()==digest)
    search=exact_method(core,0xc3,0xf8e,"FindObjectsOfType","00011d12830c121d")
    need(not search.Rva and search.Flags.mdStatic and search.ImplFlags.miInternalCall)
    cls=at(t,"TypeDef",0x3e2)
    need(type_name(cls)=="ChromaticAberrationFilmGrain" and
         not any(table_name(r.Extends)=="TypeDef" and r.Extends.row is cls for r in rows(t,"TypeDef")))


def prove(md,game):
    key=verify_archive(game)
    t=md.game.net.mdtables
    exact_body(md.game,game,0xe8e,MOVE&0xffffff,"MoveNext","200002",
               edges=EDGES,branches={38:61,56:60,60:410})
    heap,_=exact_body(md.game,game,0x379,HEAP&0xffffff,"get_ForceAdditionalHeapMemory","000002","ldc.i4.0 ret")
    need(b"".join(x.get_bytes() for x in heap)==b"\x16\x2a")
    init,_=exact_body(md.game,game,0x3e2,0xd54,"Initialize","2001011d1280a5")
    need(sha256(b"".join(i.get_bytes() for i in init)).hexdigest()==
         "b6334b5f0a95d35e3db8254059e72575f15afdbde79a9db8393492e7a849e2c3")
    query=at(t,"MethodSpec",0x74)
    need(table_name(query.Method)=="MemberRef" and str(query.Method.row.Name)=="FindObjectOfType"
         and blob(query.Instantiation).hex()=="0a01128f88")
    prove_query(md,t,query.Method.row)
    return key


def emit(game):
    key=verify_archive(game)
    units=",".join(str(ord(c)) for c in key)
    return r'''
#include "cuphead_first_start_fx.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
#include "cuphead_scene_membership.h"
#include "cuphead_scene_component_query.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"

static int fx_accept(uint32_t tag) { return tag==CUP_START_FX_COMPONENT; }
int cup_start_fx_find_original(void *unused,unsigned char **effect)
{
    (void)unused;
    /* Normalized UnityEngine.Object[] tag derives from CoreModule TypeDef 0xc3. */
    return cup_u_find_first_active_component(fx_accept,UINT32_C(0x02d000c3),effect);
}

static uint32_t fx_word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static void fx_put(unsigned char *p,uint32_t n)
{
    for (unsigned i=0;i<4u;++i) p[i]=(unsigned char)(n>>(8u*i));
}

int cup_first_start_move_screen_fx(void *opaque,unsigned char *iterator,uint32_t *more,unsigned char **current)
{
    const CupFirstStartFx *s=opaque;
    const uint32_t g=cup_rt_generation();
    if (!s || !g || !more || !current || !cup_rt_matches_payload(iterator,CUP_FIRST_START_ITERATOR,92u))
        return 0;
    const uint32_t pc=fx_word(iterator+88u);
    if (pc>=4u && pc<20u)
        return s->later.move && s->later.move(s->later.context,iterator,more,current);
    if (pc!=2u && pc!=3u) return 0;
    unsigned char *receiver=(unsigned char *)(uintptr_t)fx_word(iterator+76u);
    unsigned char *owner=0,*tr=0;
    if (!cup_u_read_component_gameobject(receiver,&owner) ||
        !(tr=cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM)) ||
        !cup_u_scene_contains_live(g,receiver,CUP_FIRST_START_RECEIVER,tr)) return 0;
    if (pc==2u) {
        if (!s->load_retained || !s->find || !s->get_cached || !s->initialize || !s->later.move) return 0;
        static const uint16_t text[]={@KEY@};
        unsigned char *key=cup_rt_intern_string(text,(uint32_t)(sizeof text/sizeof *text));
        unsigned char *loaded=0,*cached=0,*effect=0;
        uint32_t count=0;
        if (!key) return 0;
        /* The generated MoveNext writes -1 before making any managed calls. */
        fx_put(iterator+88u,UINT32_MAX);
        if (!s->load_retained(s->context,key,&loaded) || g!=cup_rt_generation() ||
            !cup_rt_read_mapped_array_count(loaded,CUP_START_FX_TEXTURES,4,0,&count) || !count ||
            !s->find(s->context,&effect) || g!=cup_rt_generation() ||
            !s->get_cached(s->context,key,&cached) || g!=cup_rt_generation() ||
            cached!=loaded || !cup_u_read_component_gameobject(effect,&owner) ||
            !(tr=cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM)) ||
            !cup_u_scene_contains_live(g,effect,CUP_START_FX_COMPONENT,tr) ||
            !s->initialize(s->context,effect,cached) || g!=cup_rt_generation()) return 0;
        /* The false platform getter skips the allocation and both heap
           yields. Resume state 4's original body in this same MoveNext. */
        fx_put(iterator+88u,4u);
        return s->later.move(s->later.context,iterator,more,current);
    }
    fx_put(iterator+88u,UINT32_MAX);
    /* State 3 is the one extra yield after a heap allocation on a
       different platform. Preserve its entry behavior if reached. */
    fx_put(iterator+80u,0u);
    if (!iterator[84u]) fx_put(iterator+88u,4u);
    *more=1u;
    *current=0;
    return 1;
}
'''.replace("@KEY@",units)
