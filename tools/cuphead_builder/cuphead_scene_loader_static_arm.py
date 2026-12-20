"""Compile SceneLoader's original class initialization and three static properties."""
from hashlib import sha256

from .cuphead_collision_layout import blob, rows, table_name, type_name
from .cuphead_level_scene_lookup_arm import GAME_SHA, prove_empty_string
from .cuphead_original_scene_handoff import GAME, METHODS, body, checked_method, row, token
from .cuphead_playerdata_layout import signed_mscorlib
from .cuphead_player_template_native import run_private_arm11
from .cuphead_transform_list_proof import CilMethodBody, _DnfileMethodBodyReader

LOADER,PROPS=0x02000afc,0x02000b01
INIT=0x06004417
PROPS_FIELDS=tuple(range(0x040049f9,0x040049fe))
STATICS=(0x040049d2,0x040049d4,0x040049d5,0x040049d6)
TRANSITION_STATICS=(
    (0x040049d7,"currentlyLoading","0602"),
    (0x040049ce,"EndTransitionDelay","060c"),
    (0x040049d3,"previousSceneName","060e"),
)
ACCESSORS=(
    (0x0600441b,0x0600441c,"CurrentLevel","118bb8","uint32_t","level",""),
    (0x0600441d,0x0600441e,"SceneName","0e","unsigned char *","scene_name","string"),
    (0x0600441f,0x06004420,"properties","12ac04","unsigned char *","properties","properties"),
    (0x06004421,0x06004422,"CurrentContext","12abf4","unsigned char *","context","context"),
)
METHOD_DIGESTS={
    INIT:"211bf56a46e5b62173919195ad0b80c3bda00ca22f6b111cbf9eb6743842a74a",
    0x0600441b:"805a7413d945bf5a117327dac91f541205ac5ca06c52418ffca162b58a2ddbb4",
    0x0600441c:"914ff74124136066e291212a963fdc339b08d8db0cc4bc22310036ebfaf20223",
    0x0600441d:"ff6e3eb369a9772ce2ebce652f8ff9eab43b015ae34b33a9391c6abd4e7ffb5e",
    0x0600441e:"5b7814d48a5568ce10fbdeb04021fd07e3fa689c6c2776ce3319702c6338db6e",
    0x0600441f:"afe7a6f948bda45e533d3f695e3e5c8faef6965561580c064cbe30d85fa63b90",
    0x06004420:"5267c72e6547720d1e935ac21f59574457180b1e8318a03a442635c7c0039c9e",
    0x06004421:"43eb610578bf5bf144c59a9459cee284ed68a4cf40eb3c840a9b806cab26ab6e",
    0x06004422:"1f20ef2ddc2072f32925c67247999c7fabe4693ebd3f476814db803c05d532d0",
    0x06004459:"4701f909763f02d554057592e3041893ec5cc0463c06d2775334fdf718ac81b9",
    0x0600445a:"01923bf76270e667f340ee12bdbed30dd04cff8c018368e8978a930594201fcd",
}


def need(ok):
    if not ok:
        raise ValueError("original_scene_loader_static_unverified")


def signature_enum(md,tables,rid):
    v=row(tables,"TypeDef",0x02000000|rid)
    base=v.Extends
    need(table_name(base)=="TypeRef")
    signed_mscorlib(md,base.row,"System.Enum")
    fields=[f.row for f in v.FieldList if not f.row.Flags.fdStatic]
    need(len(fields)==1 and str(fields[0].Name)=="value__"
         and fields[0].Flags.fdRTSpecialName and blob(fields[0].Signature)==b"\x06\x08")


def prove(md,audit,game_sha):
    need(game_sha==GAME_SHA)
    pe=md.game
    t=pe.net.mdtables
    cls,props=(row(t,"TypeDef",k) for k in (LOADER,PROPS))
    need(not cls.Flags.tdBeforeFieldInit and props.Flags.tdAutoLayout and not props.Flags.tdAbstract)
    need(sum(n.NestedClass.row is props and n.EnclosingClass.row is cls for n in rows(t,"NestedClass"))==1)
    need(table_name(props.Extends)=="TypeRef")
    signed_mscorlib(md,props.Extends.row,"System.Object")
    prove_empty_string(md,t)
    context=row(t,"TypeDef",0x02000afd)
    gauntlet=row(t,"TypeDef",0x0200052f)
    need(type_name(context)=="Context" and type_name(gauntlet)=="GauntletContext"
         and [x for x in rows(t,"TypeDef") if x.Extends and x.Extends.row is context]==[gauntlet]
         and not any(x.Extends and x.Extends.row is gauntlet for x in rows(t,"TypeDef")))
    for rid in (0x2ee,0xaff,0xb00):
        signature_enum(md,t,rid)

    def instructions(mid,owner,typename,name,sig,static,shape):
        entry=checked_method(t,owner,mid,typename,name,sig,static)
        raw=body(pe,audit[mid],entry,GAME,name,sig)
        need(tuple(i.opcode.name for i in raw)==tuple(shape.split())
             and sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()==METHOD_DIGESTS[mid])
        return entry,raw

    for field,name,sig in TRANSITION_STATICS:
        v=row(t,"Field",field)
        need(any(f.row is v for f in cls.FieldList) and v.Flags.fdStatic
             and not (v.Flags.fdInitOnly or v.Flags.fdHasFieldRVA or v.Flags.fdLiteral)
             and str(v.Name)==name and blob(v.Signature).hex()==sig)
    owner,typ,name,sig,loc,digest=METHODS[0x06008652]
    loop=checked_method(t,owner,0x06008652,typ,name,sig,False)
    code=body(pe,audit[0x06008652],loop,GAME,name,sig,loc)
    need(sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==digest)
    writes=tuple((i.offset,code[n-1].opcode.name) for n,i in enumerate(code)
                 if i.opcode.name=="stsfld" and token(i)==TRANSITION_STATICS[0][0])
    need(writes==((0x23fd0e,"ldc.i4.1"),(0x23fe8d,"ldc.i4.0")))
    for field,(get,set_,name,sig,*_) in zip(STATICS,ACCESSORS):
        v=row(t,"Field",field)
        need(any(f.row is v for f in cls.FieldList) and v.Flags.fdStatic and v.Flags.fdPrivate
             and not (v.Flags.fdInitOnly or v.Flags.fdHasFieldRVA or v.Flags.fdLiteral)
             and str(v.Name)==f"<{name}>k__BackingField" and blob(v.Signature).hex()=="06"+sig)
        _,read=instructions(get,LOADER,"SceneLoader","get_"+name,"0000"+sig,True,"ldsfld ret")
        _,write=instructions(set_,LOADER,"SceneLoader","set_"+name,"000101"+sig,True,"ldarg.0 stsfld ret")
        need(token(read[0])==token(write[1])==field)

    instance=[f.row for f in props.FieldList if not f.row.Flags.fdStatic]
    need(instance==[row(t,"Field",i) for i in PROPS_FIELDS] and
         [blob(f.Signature).hex() for f in instance]==["0611ac00","0611abfc","0611abfc","060c","060c"])
    _,ctor=instructions(0x06004459,PROPS,"Properties",".ctor","200001",False,
                        "ldarg.0 call ldarg.0 call ret")
    root_ctor=row(t,"MemberRef",0x0a00018c)
    need(token(ctor[1])==0x0a00018c and token(ctor[3])==0x0600445a
         and table_name(root_ctor.Class)=="TypeRef" and root_ctor.Class.row is props.Extends.row
         and str(root_ctor.Name)==".ctor" and blob(root_ctor.Signature)==b"\x20\x00\x01")
    clr=md.load(md.directory/"mscorlib.dll")
    roots=[r for r in rows(clr.net.mdtables,"TypeDef") if type_name(r)=="System.Object"]
    need(len(roots)==1 and not roots[0].FieldList)
    ctors=[m.row for m in roots[0].MethodList if str(m.row.Name)==".ctor"
           and blob(m.row.Signature)==b"\x20\x00\x01"]
    need(len(ctors)==1)
    root_body=CilMethodBody(_DnfileMethodBodyReader(clr,ctors[0]))
    need(not root_body.exception_handlers and [i.opcode.name for i in root_body.instructions]==["ret"])
    _,reset=instructions(0x0600445a,PROPS,"Properties","Reset","200001",False,
                         "ldarg.0 ldc.i4.6 stfld ldarg.0 ldc.i4.1 stfld ldarg.0 ldc.i4.1 stfld "
                         "ldarg.0 ldc.r4 stfld ldarg.0 ldc.r4 stfld ret")
    need(tuple(token(reset[i]) for i in (2,5,8,11,14))==PROPS_FIELDS)
    init,program=instructions(INIT,LOADER,"SceneLoader",".cctor","000001",True,
                              "ldsfld call ldc.i4.6 call newobj call ret")
    need(init.Flags.mdSpecialName and init.Flags.mdRTSpecialName and
         tuple(token(program[i]) for i in (0,1,3,4,5))==
         (0x0a00000e,0x0600441e,0x0600441c,0x06004459,0x06004420))
    return (6,(6,1,1,*(int.from_bytes(reset[i].get_bytes()[1:],"little") for i in (10,13))))


def emit(verified):
    level,words=verified
    need(level==6 and len(words)==5)
    access=[]
    for get,set_,_,_,ctype,field,kind in ACCESSORS:
        optional={"":"", "string":"    uint32_t n;\n    if (value && !cup_rt_string_length(value,&n)) __builtin_trap();\n",
                  "properties":"    if (value && !cup_rt_matches_payload(value,PROPERTIES_TAG,20)) __builtin_trap();\n",
                  "context":"    if (value && cup_rt_typeof(value)!=UINT32_C(0x02000afd)"
                            " && cup_rt_typeof(value)!=UINT32_C(0x0200052f)) __builtin_trap();\n"}[kind]
        access.append(f"""{ctype} cup_aot_{get:08x}(void) {{
    if (!cup_scene_loader_ensure_initialized()) __builtin_trap();
    return {field};
}}
void cup_aot_{set_:08x}({ctype} value) {{
    if (!cup_scene_loader_ensure_initialized()) __builtin_trap();
{optional}    {field}=value;
}}
""")
    return r"""
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#define PROPERTIES_TAG UINT32_C(0x02000b01)
static uint32_t generation, ready, level, loading, end_delay;
static unsigned char *scene_name, *properties, *previous_scene_name, *context;

static void write_word(unsigned char *p, uint32_t v) {
    for (unsigned i=0;i<4;++i) p[i]=(unsigned char)(v>>(8u*i));
}

int cup_scene_loader_ensure_initialized(void) {
    const uint32_t cur=cup_rt_generation();
    if (!cur) return 0;
    if (generation==cur) return ready!=0;
    generation=cur;
    ready=0;
    level=0;
    scene_name=0;
    properties=0;
    previous_scene_name=0;
    context=0;
    loading=0;
    end_delay=0;
    /* Original .cctor order: String.Empty, CurrentLevel, new Properties.
       On allocation failure the type remains failed for this arena. */
    scene_name=cup_rt_intern_string(0,0);
    if (!scene_name) return 0;
    level=@level@;
    unsigned char *p=cup_rt_new(PROPERTIES_TAG,20);
    if (!p) return 0;
@stores@
    properties=p;
    ready=1;
    return 1;
}

uint32_t cup_scene_loader_loading(void) {
    if (!cup_scene_loader_ensure_initialized()) __builtin_trap();
    return loading;
}
void cup_scene_loader_store_loading(uint32_t site,uint32_t value) {
    if (!cup_scene_loader_ensure_initialized()
        || !((site==UINT32_C(0x23fd0e) && value==1u) ||
             (site==UINT32_C(0x23fe8d) && value==0u))) __builtin_trap();
    loading=value;
}
void cup_scene_loader_store_end_delay(uint32_t bits) {
    if (!cup_scene_loader_ensure_initialized()) __builtin_trap();
    end_delay=bits;
}
uint32_t cup_scene_loader_end_delay(void) {
    if (!cup_scene_loader_ensure_initialized()) __builtin_trap();
    return end_delay;
}
void cup_scene_loader_store_previous_scene(unsigned char *value) {
    uint32_t n;
    if (!cup_scene_loader_ensure_initialized()
        || (value && !cup_rt_string_length(value,&n))) __builtin_trap();
    previous_scene_name=value;
}
unsigned char *cup_scene_loader_previous_scene(void) {
    if (!cup_scene_loader_ensure_initialized()) __builtin_trap();
    return previous_scene_name;
}
void cup_aot_06004417(void) {
    if (!cup_scene_loader_ensure_initialized()) __builtin_trap();
}
""".replace("@level@",str(level)).replace("@stores@","\n".join(
        f"    write_word(p+{4*i},UINT32_C(0x{word:08x}));" for i,word in enumerate(words)))+"\n".join(access)


def verify_arm11(source,compiler):
    run_private_arm11(source+r"""
static _Alignas(8) unsigned char arena[1024],small[32];
static uint32_t read_word(const unsigned char *p) {
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}
int main(void) {
    if (cup_scene_loader_ensure_initialized() || !cup_rt_bind_arena(small,sizeof small)
        || cup_scene_loader_ensure_initialized()) return 1;
    uint32_t checkpoint=cup_rt_allocation_checkpoint();
    if (cup_scene_loader_ensure_initialized() || cup_rt_allocation_checkpoint()!=checkpoint
        || !cup_rt_bind_arena(arena,sizeof arena)) return 2;
    if (cup_aot_0600441b()!=6u) return 3; /* First getter must trigger .cctor. */
    unsigned char *p=cup_aot_0600441f();
    const uint32_t expected[]={6,1,1,UINT32_C(0x3ecccccd),UINT32_C(0x3ecccccd)};
    if (!cup_rt_matches_payload(p,PROPERTIES_TAG,20)) return 4;
    for (unsigned i=0;i<5;++i) if (read_word(p+i*4)!=expected[i]) return 5;
    if (cup_aot_0600441d()!=cup_rt_intern_string(0,0) || cup_aot_06004421()) return 6;
    unsigned char *child=cup_rt_new(UINT32_C(0x0200052f),4);
    if (!child) return 9;
    cup_aot_06004422(child);
    if (cup_aot_06004421()!=child) return 10;
    cup_aot_0600441c(UINT32_C(0x8ab597cd));
    cup_aot_0600441e(0);
    cup_aot_06004420(0);
    cup_aot_06004417(); /* Cannot reset the class after its first access. */
    if (cup_aot_0600441b()!=UINT32_C(0x8ab597cd) || cup_aot_0600441d() || cup_aot_0600441f()) return 7;
    if (!cup_rt_bind_arena(arena,sizeof arena) || cup_aot_0600441b()!=6u ||
        !cup_rt_matches_payload(cup_aot_0600441f(),PROPERTIES_TAG,20) || cup_aot_06004421()) return 8;
    return 0;
}
""",compiler,extra_sources=("cuphead_managed_string.c",))
