"""Lower the exact original enum overload; no SceneLoader instance is emulated here."""
from hashlib import sha256

from .cuphead_collision_layout import blob, rows, table_name, type_name
from .cuphead_level_scene_lookup_arm import GAME_SHA
from .cuphead_original_scene_handoff import GAME, METHODS, body, checked_method, row, token
from .cuphead_player_template_native import run_private_arm11
from .cuphead_scene_loader_static_arm import LOADER
from .cuphead_playerdata_layout import signed_mscorlib

ENTRY=0x06004425


def need(ok):
    if not ok:
        raise ValueError("original_scene_enum_load_unverified")


def prove(md,audit,game_sha):
    need(game_sha==GAME_SHA)
    pe=md.game
    t=pe.net.mdtables
    owner,typ,name,sig,loc,digest=METHODS[ENTRY]
    exact=checked_method(t,owner,ENTRY,typ,name,sig,True)
    code=body(pe,audit[ENTRY],exact,GAME,name,sig,loc)
    need(sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==digest)
    cls=row(t,"TypeDef",LOADER)
    need(not any(x.Extends and x.Extends.row is cls for x in rows(t,"TypeDef")))
    sites=((0,0x040049d7),(5,0x0600441f),(7,0x040049fa),(10,0x040049fb),(13,0x040049f9),
           (15,0x040049ce),(16,0x0600441d),(17,0x040049d3),(19,0x020002f8),(20,0x0a000427))
    need(all(token(code[i])==v for i,v in sites))
    for mid,declared,typename,name,sig,static,site in (
        (0x060010f0,0x0200045d,"InterruptingPrompt","SetCanInterrupt","00010102",True,4),
        (0x0600441e,LOADER,"SceneLoader","set_SceneName","0001010e",True,21),
        (0x06004422,LOADER,"SceneLoader","set_CurrentContext","00010112abf4",True,23),
        (0x0600441a,LOADER,"SceneLoader","get_instance","000012abf0",True,24),
        (0x0600443d,LOADER,"SceneLoader","load","200001",False,25),
    ):
        method=checked_method(t,declared,mid,typename,name,sig,static)
        need(token(code[site])==mid and (mid!=0x0600443d or not method.Flags.mdVirtual))
    member=row(t,"MemberRef",0x0a000427)
    need(table_name(member.Class)=="TypeRef" and type_name(member.Class.row)=="System.Object"
         and str(member.Name)=="ToString" and blob(member.Signature).hex()=="20000e")
    signed_mscorlib(md,member.Class.row,"System.Object")
    return int.from_bytes(code[14].get_bytes()[1:],"little")


def emit(bits):
    need(bits==0x3f19999a)
    return r"""
#include "cuphead_object_arena.h"
extern uint32_t cup_scene_loader_loading(void);
extern void cup_scene_loader_store_end_delay(uint32_t);
extern void cup_scene_loader_store_previous_scene(unsigned char *);
extern unsigned char *cup_scene_enum_to_string(uint32_t);
extern void cup_aot_060010f0(uint32_t);
extern unsigned char *cup_aot_0600441f(void);
extern unsigned char *cup_aot_0600441d(void);
extern void cup_aot_0600441e(unsigned char *);
extern void cup_aot_06004422(unsigned char *);
extern unsigned char *cup_aot_0600441a(void);
extern void cup_aot_0600443d(unsigned char *);

static void cup_scene_write_property(uint32_t offset,uint32_t word) {
    unsigned char *p=cup_aot_0600441f();
    if (!cup_rt_matches_payload(p,UINT32_C(0x02000b01),20u)) __builtin_trap();
    for (unsigned i=0;i<4u;++i) p[offset+i]=(unsigned char)(word>>(8u*i));
}

void cup_aot_06004425(uint32_t scene,uint32_t begin,uint32_t end,
                      uint32_t icon,unsigned char *callback) {
    if (cup_scene_loader_loading()) return;
    cup_aot_060010f0(0u);
    cup_scene_write_property(4u,begin);
    cup_scene_write_property(8u,end);
    cup_scene_write_property(0u,icon);
    cup_scene_loader_store_end_delay(UINT32_C(@bits@));
    cup_scene_loader_store_previous_scene(cup_aot_0600441d());
    unsigned char *name=cup_scene_enum_to_string(scene);
    if (!name) __builtin_trap();
    cup_aot_0600441e(name);
    cup_aot_06004422(callback);
    unsigned char *owner=cup_aot_0600441a();
    if (cup_rt_typeof(owner)!=UINT32_C(0x02000afc)) __builtin_trap();
    cup_aot_0600443d(owner);
}
""".replace("@bits@",f"0x{bits:08x}")


def verify_arm11(source,compiler,*,pipeline):
    run_private_arm11(pipeline+source+r"""
#include "cuphead_managed_string.h"
static _Alignas(8) unsigned char loader_enum_arena[16384];
static unsigned char *loader_owner;
static unsigned char *callback;
static unsigned calls,error;
static uint32_t pending_properties[3];

void cup_aot_060010f0(uint32_t allow) {
    error |= allow!=0 || calls!=0;
    ++calls;
}
static void check_transition(void) {
    error |= cup_aot_06004421()!=callback || calls!=1;
    error |= cup_scene_loader_end_delay()!=UINT32_C(0x3f19999a);
    unsigned char *p=cup_aot_0600441f();
    if (!p) { error=1; return; }
    for (unsigned i=0;i<3;++i) {
        uint32_t v=0;
        for (unsigned b=0;b<4;++b) v|=(uint32_t)p[4u*i+b]<<(8u*b);
        error |= v!=pending_properties[i];
    }
    ++calls;
}
unsigned char *cup_aot_0600441a(void) {
    check_transition();
    error |= calls!=2;
    ++calls;
    return loader_owner;
}
void cup_aot_0600443d(unsigned char *owner) {
    error |= owner!=loader_owner || calls!=3;
    ++calls;
}
static int equal_words(unsigned char *s,const uint16_t *words,uint32_t n) {
    uint32_t len;
    if (!cup_rt_string_length(s,&len) || len!=n) return 0;
    for (uint32_t i=0;i<n;++i) {
        uint16_t u;
        if (!cup_rt_string_char_at(s,i,&u) || u!=words[i]) return 0;
    }
    return 1;
}
int main(void) {
    if (!cup_rt_bind_arena(loader_enum_arena,sizeof loader_enum_arena)) return 1;
    loader_owner=cup_rt_new(UINT32_C(0x02000afc),4u);
    callback=cup_rt_new(UINT32_C(0x0200052f),4u);
    unsigned char *old=cup_aot_0600441d();
    if (!callback || !loader_owner || !old || cup_scene_loader_previous_scene()) return 2;
    cup_scene_loader_store_loading(UINT32_C(0x23fd0e),1);
    cup_aot_06004426(6,4,9,callback);
    if (calls || cup_aot_0600441d()!=old || cup_scene_loader_end_delay()!=0) return 3;
    cup_scene_loader_store_loading(UINT32_C(0x23fe8d),0);
    pending_properties[0]=9u;
    pending_properties[1]=4u;
    pending_properties[2]=0u;
    cup_aot_06004426(6,4,9,callback);
    unsigned char *name=cup_aot_0600441d();
    if (calls!=4 || error || cup_scene_loader_previous_scene()!=old
        || name!=cup_aot_06000005(6) || cup_scene_loader_loading()) return 4;
    calls=0;
    pending_properties[0]=13;
    pending_properties[1]=11;
    pending_properties[2]=12;
    cup_aot_06004425(scene_table[0].value,11,12,13,callback);
    if (calls!=4 || error || cup_scene_loader_previous_scene()!=name
        || !equal_words(cup_aot_0600441d(),scene_table[0].name,scene_table[0].len)) return 5;
    return 0;
}
""",compiler,extra_sources=("cuphead_managed_string.c",))
