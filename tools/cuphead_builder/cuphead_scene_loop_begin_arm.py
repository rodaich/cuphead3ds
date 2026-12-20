"""Verified lowering of SceneLoader.load and its original loop iterator factory."""
from hashlib import sha256

from .cuphead_collision_layout import blob, rows, table_name, type_name
from .cuphead_level_scene_lookup_arm import GAME_SHA
from .cuphead_original_scene_handoff import GAME, METHODS, bind_core_method, body, checked_method, row, token
from .cuphead_player_template_native import run_private_arm11
from .cuphead_playerdata_layout import signed_mscorlib
from .cuphead_scene_loader_static_arm import LOADER, signature_enum
from .cuphead_transform_list_proof import CilMethodBody, _DnfileMethodBodyReader

LOOP_TYPE=0x020015c0
LOAD=0x0600443d
FACTORY=0x06004444


def need(ok):
    if not ok:
        raise ValueError("original_scene_loop_begin_unverified")


def prove(md,audit,sha):
    need(sha==GAME_SHA)
    pe=md.game
    t=pe.net.mdtables

    def read(mid,owner,typename,name,sig,loc,digest):
        exact=checked_method(t,owner,mid,typename,name,sig,False)
        code=body(pe,audit[mid],exact,GAME,name,sig,loc)
        need(sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==digest)
        return code

    load=read(LOAD,*METHODS[LOAD])
    factory=read(FACTORY,*METHODS[FACTORY])
    ctor=read(0x06008651,LOOP_TYPE,"<loop_cr>c__Iterator0",".ctor","200001","",
              "35063fe8f70a26e6e6e5b76c461da04bb3d8e0c1d6196a646fdc62780e7259dd")
    need(tuple(token(load[i]) for i in (0,4,5,6,8,12,13,14,19,20,22,25,26))==
         (0x0600441d,0x020002f8,0x0a000427,0x0a000161,0x0600441d,0x020002f8,0x0a000427,
          0x0a000161,0x020003ba,0x0a000427,0x06000c14,FACTORY,0x0a00016c))
    need(token(factory[0])==0x06008651 and token(factory[4])==0x04009112
         and token(ctor[1])==0x0a00018c)
    checked_method(t,0x020003b7,0x06000c14,"AudioManager",
                   "HandleSnapshot","0002010e0c",True)
    bind_core_method(md,t,0x0a00016c,"UnityEngine.MonoBehaviour","StartCoroutine","200112451251")
    loop=row(t,"TypeDef",LOOP_TYPE)
    cls=row(t,"TypeDef",LOADER)
    need(loop.Flags.tdAutoLayout and not loop.Flags.tdAbstract and table_name(loop.Extends)=="TypeRef"
         and sum(n.NestedClass.row is loop and n.EnclosingClass.row is cls for n in rows(t,"NestedClass"))==1)
    signed_mscorlib(md,loop.Extends.row,"System.Object")
    ctor_ref=row(t,"MemberRef",0x0a00018c)
    need(table_name(ctor_ref.Class)=="TypeRef" and ctor_ref.Class.row is loop.Extends.row
         and str(ctor_ref.Name)==".ctor" and blob(ctor_ref.Signature)==b"\x20\x00\x01")
    clr=md.load(md.directory/"mscorlib.dll")
    root=[r for r in rows(clr.net.mdtables,"TypeDef") if type_name(r)=="System.Object"]
    need(len(root)==1 and not root[0].FieldList)
    matches=[f.row for f in root[0].MethodList if str(f.row.Name)==".ctor"
             and blob(f.row.Signature)==b"\x20\x00\x01"]
    need(len(matches)==1)
    b=CilMethodBody(_DnfileMethodBodyReader(clr,matches[0]))
    need(not b.exception_handlers and [i.opcode.name for i in b.instructions]==["ret"])
    props=[f.row for f in loop.FieldList]
    need(props==[row(t,"Field",v) for v in range(0x04009111,0x04009116)]
         and all(not v.Flags.fdStatic for v in props) and
         [blob(v.Signature).hex() for v in props]==["061283c5","0612abf0","061c","0602","0608"])
    for rid,cls,name,sig in ((0x0a000427,"System.Object","ToString","20000e"),
                            (0x0a000161,"System.String","op_Inequality","0002020e0e")):
        member=row(t,"MemberRef",rid)
        need(table_name(member.Class)=="TypeRef" and type_name(member.Class.row)==cls
             and str(member.Name)==name and blob(member.Signature).hex()==sig
             and table_name(member.Class.row.ResolutionScope)=="AssemblyRef"
             and member.Class.row.ResolutionScope.row is loop.Extends.row.ResolutionScope.row)
    signature_enum(md,t,0x3ba)
    snap=row(t,"TypeDef",0x020003ba)
    fields={id(f.row):f.row for f in snap.FieldList if f.row.Flags.fdStatic}
    const=[c for c in rows(t,"Constant") if table_name(c.Parent)=="Field" and id(c.Parent.row) in fields]
    matched=[c for c in const if c.Type==8 and c.Padding==0 and blob(c.Value)==b"\x05\x00\x00\x00"]
    need(len(const)==len(fields) and len(matched)==1)
    name=str(matched[0].Parent.row.Name)
    need(name.isascii() and name.isidentifier() and 0<len(name)<=255)
    return tuple(map(ord,name))


def emit(snapshot):
    need(type(snapshot) is tuple and 0<len(snapshot)<=255)
    return r"""
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
extern unsigned char *cup_aot_0600441d(void);
extern unsigned char *cup_scene_enum_to_string(uint32_t);
extern void cup_aot_06000c14(unsigned char *,float);
extern unsigned char *cup_scene_start_loop_coroutine(unsigned char *,unsigned char *);
static const uint16_t load_snapshot[]={@name@};

static int scene_loop_equal(unsigned char *a,unsigned char *b) {
    uint32_t n,m;
    if (!b) __builtin_trap();
    if (!a) return 0;
    if (!cup_rt_string_length(a,&n) || !cup_rt_string_length(b,&m)) __builtin_trap();
    if (n!=m) return 0;
    for (uint32_t i=0;i<n;++i) {
        uint16_t x,y;
        if (!cup_rt_string_char_at(a,i,&x) || !cup_rt_string_char_at(b,i,&y)) __builtin_trap();
        if (x!=y) return 0;
    }
    return 1;
}

unsigned char *cup_aot_06004444(unsigned char *self) {
    if (cup_rt_typeof(self)!=UINT32_C(0x02000afc)) __builtin_trap();
    unsigned char *iterator=cup_rt_new(UINT32_C(0x020015c0),20u);
    if (!iterator || !cup_rt_store_ref(iterator+4u,self,UINT32_C(0x02000afc))) __builtin_trap();
    return iterator;
}

void cup_aot_0600443d(unsigned char *self) {
    if (cup_rt_typeof(self)!=UINT32_C(0x02000afc)) __builtin_trap();
    unsigned char *scene=cup_aot_0600441d();
    if (!scene_loop_equal(scene,cup_scene_enum_to_string(2u))) {
        scene=cup_aot_0600441d();
        if (!scene_loop_equal(scene,cup_scene_enum_to_string(77u))) {
            unsigned char *snapshot=cup_rt_intern_string(load_snapshot,sizeof load_snapshot/sizeof load_snapshot[0]);
            if (!snapshot) __builtin_trap();
            cup_aot_06000c14(snapshot,5.0f);
        }
    }
    unsigned char *iterator=cup_aot_06004444(self);
    (void)cup_scene_start_loop_coroutine(self,iterator);
}
""".replace("@name@",",".join(map(str,snapshot)))


def verify_arm11(source,compiler,*,pipeline):
    run_private_arm11(pipeline+source+r"""
static _Alignas(8) unsigned char loop_arena[8192];
static unsigned char *expected_owner,*last_iterator;
static unsigned calls,snapshots,error;

void cup_aot_06004425(uint32_t a,uint32_t b,uint32_t c,uint32_t d,unsigned char *e) {
    (void)a; (void)b; (void)c; (void)d; (void)e;
    error=1;
}
void cup_aot_06000c14(unsigned char *name,float duration) {
    uint32_t n;
    error |= calls!=0 || duration!=5.0f || !cup_rt_string_length(name,&n) ||
        n!=sizeof load_snapshot/sizeof load_snapshot[0] ||
        name!=cup_rt_intern_string(load_snapshot,sizeof load_snapshot/sizeof load_snapshot[0]);
    ++snapshots;
}

unsigned char *cup_scene_start_loop_coroutine(unsigned char *owner,unsigned char *iterator) {
    if (owner!=expected_owner || !cup_rt_matches_payload(iterator,UINT32_C(0x020015c0),20u)) {
        error=1;
        return 0;
    }
    const uintptr_t expected=(uintptr_t)owner;
    for (unsigned i=0;i<20u;++i) {
        unsigned byte=i>=4u && i<8u ? (expected>>(8u*(i-4u)))&0xffu : 0u;
        error |= iterator[i]!=byte;
    }
    error |= last_iterator==iterator;
    last_iterator=iterator;
    ++calls;
    return 0;
}
int main(void) {
    if (!cup_rt_bind_arena(loop_arena,sizeof loop_arena)) return 1;
    expected_owner=cup_rt_new(UINT32_C(0x02000afc),4);
    if (!expected_owner) return 2;
    const uint32_t scenes[]={2u,77u,13u};
    for (unsigned i=0;i<3;++i) {
        unsigned char *scene=cup_scene_enum_to_string(scenes[i]);
        if (!scene) return 3;
        cup_aot_0600441e(scene);
        calls=0;
        cup_aot_0600443d(expected_owner);
        if (error || calls!=1 || snapshots!=(i==2u ? 1u : 0u)) return 4;
    }
    return 0;
}
""",compiler,extra_sources=("cuphead_managed_string.c",))
