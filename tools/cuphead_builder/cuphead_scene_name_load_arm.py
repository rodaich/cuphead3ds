"""Compile original SceneLoader.LoadScene(string) and its closed Scenes parser."""
from hashlib import sha256

from .cuphead_collision_layout import blob, identity, rows, table_name, type_name
from .cuphead_level_scene_lookup_arm import GAME_SHA
from .cuphead_original_scene_handoff import GAME, METHODS, body, checked_method, row, token
from .cuphead_player_template_native import run_private_arm11
from .cuphead_scene_loader_static_arm import signature_enum

ENTRY=0x06004424
PARSE=0x06000b04
VALUES=0x06000aff
SCENES=0x020002f8
ENUM_UTILS=0x02000391


def need(ok):
    if not ok:
        raise ValueError("original_scene_name_load_unverified")


def normalized_scenes(entries):
    data=sorted(entries)
    need(0<len(data)<=512 and len({v for v,_ in data})==len(data)
         and len({s for _,s in data})==len(data))
    for v,s in data:
        need(type(v) is int and 0<=v<=0xffffffff and isinstance(s,tuple) and 0<len(s)<=255
             and all(type(c) is int and (48<=c<=57 or 65<=c<=90 or 97<=c<=122 or c==95) for c in s))
    return tuple(data)


def prove(md,audit,game_sha):
    need(game_sha==GAME_SHA)
    pe=md.game
    t=pe.net.mdtables

    def method(mid,owner,typ,name,sig,loc,digest):
        exact=checked_method(t,owner,mid,typ,name,sig,True)
        ins=body(pe,audit[mid],exact,GAME,name,sig,loc)
        need(sha256(b"".join(i.get_bytes() for i in ins)).hexdigest()==digest)
        return exact,ins

    _,load=method(ENTRY,*METHODS[ENTRY])
    parser,parse=method(PARSE,ENUM_UTILS,"EnumUtils","TryParse","100102020e101e00","07021d1e0008",
                       "b469a51839528103003e680d09965fbcd74f189154a53aa07bcb205d78c03147")
    values_method,values=method(VALUES,ENUM_UTILS,"EnumUtils","GetValues","1001001d1e00","",
                               "c939dad7acf91eb7891177090f10b6431944a022ad64cb5dc78f41a1fd716009")
    checked_method(t,METHODS[0x06004425][0],0x06004425,*METHODS[0x06004425][1:4],True)
    need(token(load[4])==0x2b0002cb and token(load[12])==0x06004425 and token(parse[0])==0x2b000046)
    for rid,inst,callee in ((0x2b0002cb,"0a01118be0",parser),(0x2b000046,"0a011e00",values_method)):
        spec=row(t,"MethodSpec",rid)
        need(table_name(spec.Method)=="MethodDef" and spec.Method.row is callee
             and blob(spec.Instantiation).hex()==inst)
    for item,signature in ((0x186,"1e00"),(0x187,"1d1e00"),(0x18b,"1e00")):
        spec=row(t,"TypeSpec",0x1b000000|item)
        need(blob(spec.Signature).hex()==signature)
    need(token(values[9])==0x0a0004f5 and token(parse[11])==0x0a000427
         and token(parse[12])==0x0a00000b)
    corlib=md.directory/"mscorlib.dll"
    need(corlib.is_file() and not corlib.is_symlink())
    lt=md.load(corlib).net.mdtables
    assemblies=rows(lt,"Assembly")
    for rid,typ,name,sig,linked_sig,static in (
        (0x0a0004f5,"System.Enum","GetValues","0001128235126d","00011280a41280cc",True),
        (0x0a000427,"System.Object","ToString","20000e","20000e",False),
        (0x0a00000b,"System.String","op_Equality","0002020e0e","0002020e0e",True),
        (0x0a000366,"System.Type","GetTypeFromHandle","0001126d1182ad","00011280cc1180f0",True),
        (0x0a0004f3,"System.Type","get_IsEnum","200002","200002",False),
    ):
        member=row(t,"MemberRef",rid)
        need(table_name(member.Class)=="TypeRef")
        ref=member.Class.row
        scope=ref.ResolutionScope
        need(type_name(ref)==typ and table_name(scope)=="AssemblyRef"
             and str(member.Name)==name and blob(member.Signature).hex()==sig)
        scoped=identity(scope.row)
        need(len(assemblies)==1 and identity(assemblies[0])==scoped
             and scoped[0]=="mscorlib" and scoped[-1]==bytes.fromhex("b77a5c561934e089"))
        types=[x for x in rows(lt,"TypeDef") if type_name(x)==typ]
        need(len(types)==1 and sum(str(e.row.Name)==name and e.row.Flags.mdStatic==static
                                   and blob(e.row.Signature).hex()==linked_sig
                                   for e in types[0].MethodList)==1)

    enum=row(t,"TypeDef",SCENES)
    need(type_name(enum)=="Scenes")
    signature_enum(md,t,SCENES&0xffffff)
    literals=[f.row for f in enum.FieldList if f.row.Flags.fdStatic]
    values={}
    wanted={id(f) for f in literals}
    for c in rows(t,"Constant"):
        f=c.Parent.row
        if table_name(c.Parent)!="Field" or id(f) not in wanted:
            continue
        value=blob(c.Value)
        need(id(f) not in values and c.Type==8 and c.Padding==0 and len(value)==4)
        values[id(f)]=int.from_bytes(value,"little")
    data=[]
    for f in literals:
        need(f.Flags.fdLiteral and f.Flags.fdHasDefault and not f.Flags.fdHasFieldRVA
             and blob(f.Signature).hex()=="06118be0" and id(f) in values)
        data.append((values[id(f)],tuple(map(ord,str(f.Name)))))
    return normalized_scenes(data)


def emit(entries):
    entries=normalized_scenes(entries)
    arrays="\n".join(f"static const uint16_t cup_scene_chars_{n}[]={{ {','.join(map(str,s))} }};"
                    for n,(_,s) in enumerate(entries))
    rows=",\n".join(f"    {{UINT32_C({v}),{len(s)},cup_scene_chars_{n}}}" for n,(v,s) in enumerate(entries))
    return r"""
#include "cuphead_managed_string.h"
extern int cup_scene_loader_ensure_initialized(void);
extern void cup_aot_06004425(uint32_t,uint32_t,uint32_t,uint32_t,unsigned char *);
@arrays@
static const struct { uint32_t value,len; const uint16_t *name; } scene_table[]={
@rows@
};
unsigned char *cup_scene_enum_to_string(uint32_t value) {
    for (unsigned i=0;i<sizeof scene_table/sizeof scene_table[0];++i)
        if (scene_table[i].value==value)
            return cup_rt_intern_string(scene_table[i].name,scene_table[i].len);
    /* Unnamed signed values require the original culture-aware number service. */
    return 0;
}
static int cup_try_parse_scenes(unsigned char *name,uint32_t *out) {
    uint32_t len;
    if (name) {
        if (!cup_rt_string_length(name,&len)) __builtin_trap();
        for (unsigned i=0;i<sizeof scene_table/sizeof scene_table[0];++i) {
            if (scene_table[i].len!=len) continue;
            uint32_t j=0;
            while (j<len) {
                uint16_t unit;
                if (!cup_rt_string_char_at(name,j,&unit)) __builtin_trap();
                if (unit!=scene_table[i].name[j]) break;
                ++j;
            }
            if (j==len) {
                *out=scene_table[i].value;
                return 1;
            }
        }
    }
    *out=scene_table[0].value;
    return 0;
}
void cup_aot_06004424(unsigned char *name,uint32_t begin,uint32_t end,
                      uint32_t icon,unsigned char *callback) {
    if (!cup_scene_loader_ensure_initialized()) __builtin_trap();
    uint32_t scene=0;
    if (cup_try_parse_scenes(name,&scene))
        cup_aot_06004425(scene,begin,end,icon,callback);
}
""".replace("@arrays@",arrays).replace("@rows@",rows)


def verify_arm11(source,compiler,*,pipeline=""):
    # Keep the last SceneLoader overload absent; the test records calls to it.
    # A real pipeline can provide genuine .cctor, GetLevelScene and LoadLevel.
    if pipeline:
        prefix=pipeline
        tail=r"""
    calls=0;
    expected_end=0;
    expected_icon=9;
    cup_aot_06004426(6,4,9,&callback);
    if (error || calls!=1 || seen!=13 || cup_aot_0600441b()!=6u) return 7;
    calls=0;
    cup_aot_06004426(UINT32_C(0xffffffff),4,9,&callback);
    if (calls || cup_aot_0600441b()!=UINT32_C(0xffffffff)) return 8;
"""
    else:
        prefix="int cup_scene_loader_ensure_initialized(void) { return 1; }"
        tail=""
    run_private_arm11(prefix+source+r"""
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char scene_parse_arena[65536];
static unsigned char callback;
static unsigned calls,error;
static uint32_t seen,expected_end=9,expected_icon;
void cup_aot_06004425(uint32_t scene,uint32_t begin,uint32_t end,
                      uint32_t icon,unsigned char *cb) {
    seen=scene;
    calls++;
    error |= begin!=4 || end!=expected_end || icon!=expected_icon || cb!=&callback;
}
int main(void) {
    if (!cup_rt_bind_arena(scene_parse_arena,sizeof scene_parse_arena)) return 1;
    for (unsigned i=0;i<sizeof scene_table/sizeof scene_table[0];++i) {
        unsigned char *name=cup_rt_new_serialized_string(scene_table[i].name,scene_table[i].len);
        if (!name) return 2;
        calls=0;
        cup_aot_06004424(name,4,9,0,&callback);
        if (error || calls!=1 || seen!=scene_table[i].value) return 3;
    }
    calls=0;
    const uint16_t wrong[]={0,0x31};
    uint32_t miss=~scene_table[0].value;
    unsigned char *bad=cup_rt_intern_string(wrong,2);
    if (!bad || cup_try_parse_scenes(bad,&miss) || miss!=scene_table[0].value) return 4;
    cup_aot_06004424(0,4,9,0,&callback);
    cup_aot_06004424(bad,4,9,0,&callback);
    if (calls) return 5;
@tail@
    return error!=0;
}
""".replace("@tail@",tail),compiler,extra_sources=("cuphead_managed_string.c",))
