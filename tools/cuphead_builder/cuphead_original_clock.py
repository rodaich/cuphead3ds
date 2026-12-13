"""Lower CupheadTime's original Reset and its closed four-layer storage."""
from hashlib import sha256

from .cuphead_collision_layout import (CilMethodBody, _DnfileMethodBodyReader, blob, identity, rows,
                                       table_name, type_name)
from .cuphead_pause_state_proof import read_uses
from .cuphead_boot_settings_get import resolve_catch_type
from .cuphead_playerdata_layout import signed_mscorlib
from .cuphead_stage_managed_storage import ASSET_LOADER_GAME_SHA, RawStorage
from .cuphead_transform_list_proof import GAME, at, exact_body, exact_method

OWNER=0x3f0
LAYER=0x3f1
DICT=0x0400171d
NAMES=("Default","Player","Enemy","UI")
BODY={
    0x0d9f:(OWNER,".cctor","000001","23e0936a2f84aad70ca39420154d3ee33751f516471628a93d826eb822632ee9"),
    0x0da0:(OWNER,"get_Delta","0000128fc8","7ea4ee069d2f206c3a13743c15bbd0afc23832cb56bad43b1a0ef92919ab4b73"),
    0x0da3:(OWNER,"get_GlobalSpeed","00000c","6ab1ff957073686466d2fc6e3a20d0b02143afb5f5e907ac6c01e47a3906ea62"),
    0x0da4:(OWNER,"set_GlobalSpeed","0001010c","27ae0111eff69e71ef5cf7f8920c59b998be9ab626f2610e95e1333fea4226f8"),
    0x0da5:(OWNER,"GetLayerSpeed","00010c118fc4","ce4d6158fea1115f7a096073f7ff43155af6c18552d712283c7e53d39d94f723"),
    0x0da6:(OWNER,"SetLayerSpeed","000201118fc40c","1243bcd6e1bbce70d24d7d527dd1e954b71da37e56079a7e44d2475f95f5f88b"),
    0x0da7:(OWNER,"Reset","000001","580df8c0e67e0a6fbd4472f3ee1311864366cd28211e249f505fceede34d54f2"),
    0x0da8:(OWNER,"SetAll","0001010c","2bb7072b2e9588f0b4ad77f566e94c69f4e288a12182149d79ac769fcb482224"),
    0x0da9:(OWNER,"OnChanged","000001","66c57db28b321916a727d773aee0d017941ae0129f4af0c52e50a4b0a1eb8533"),
}
# No external getter or escaping dictionary reference. All four occurrences
# of ldsfld immediately feed a known constructor loop/getter/setter.
DICT_USES={
    0x06000d9f:((0x8d041,"stsfld"),(0x8d059,"ldsfld")),
    0x06000da5:((0x8d0b6,"ldsfld"),),
    0x06000da6:((0x8d0c3,"ldsfld"),),
    0x06000da8:((0x8d107,"ldsfld"),),
}


def need(ok):
    if not ok:
        raise ValueError("original_clock_contract")


def verify(methods):
    for rid,(owner,name,sig,digest) in BODY.items():
        row=methods[0x06000000|rid]
        need(tuple(row.get(k) for k in ("assembly","declaring_type_token","name","signature_hex",
                                        "is_static","is_virtual","exception_handlers"))==
             (GAME,f"0x{0x02000000|owner:08x}",name,sig,True,False,[]) and
             sha256(bytes.fromhex("".join(i["bytes"] for i in row["instructions"]))).hexdigest()==digest)


def prove_action_list(md,methods):
    t=md.game.net.mdtables
    owner=at(t,"TypeDef",0xb26)
    fields=[]
    for e in owner.FieldList:
        if not e.row.Flags.fdStatic:
            fields.append((str(e.row.Name),blob(e.row.Signature).hex()))
    need(type_name(owner)=="GCFreeUtils.GCFreeActionList" and owner.Flags.tdAutoLayout and
         fields==[("<Count>k__BackingField","0608"),("actionList","061d1209"),
                  ("autoResizeable","0602")])
    for rid,name,sig,digest in (
        (0x452a,"get_Count","200008","958cb1c48c4752908eacd371cd966161515dcfee6092bdadd657359f93a39e89"),
        (0x452b,"set_Count","20010108","4292befdeca194eccca24bb066ac13fa49a8f69de0d58ed884d10cc77c96963a"),
        (0x452c,"Add","2001011209","b618eb030a4843ba92b794ef48556934412066f69852521d8d7c732945d2c71f"),
        (0x452d,"Remove","2001011209","6a41eadc22876dd57b8a093e3e625d08ae51c809049ee63c8ecc9e6190571bca"),
    ):
        code,_=exact_body(md.game,methods,0xb26,rid,name,sig)
        need(sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==digest)
    method=exact_method(t,0xb26,0x452e,"Call","200001")
    body=CilMethodBody(_DnfileMethodBodyReader(md.game,method))
    record=methods[0x0600452e]
    need(len(body.exception_handlers)==1 and len(body.instructions)==len(record["instructions"]) and
         sha256(b"".join(i.get_bytes() for i in body.instructions)).hexdigest()==
         "72be8753aa6360d37c433cb2a2d47de66112cd151c2b4c8a86e42079132cfdde" and
         all((i.offset,i.opcode.name,i.get_bytes().hex())==(a["offset"],a["opcode"],a["bytes"])
             for i,a in zip(body.instructions,record["instructions"])))
    eh,=body.exception_handlers
    need(eh.exception_type==0 and eh.catch_type and eh.catch_type.table==1 and
         (eh.try_start,eh.try_end,eh.handler_start,eh.handler_end)==(7,38,38,51))
    catch=at(t,"TypeRef",eh.catch_type.rid)
    need(type_name(catch)=="System.Exception")
    resolve_catch_type(md,catch)
    invoke=at(t,"MemberRef",964)
    need(table_name(invoke.Class)=="TypeRef" and invoke.Class.row is at(t,"TypeRef",2) and
         str(invoke.Name)=="Invoke" and blob(invoke.Signature).hex()=="200001")
    raw=RawStorage(md,ASSET_LOADER_GAME_SHA)
    core,target=raw.scoped(invoke.Class.row,"System.Core","System.Action")
    raw.prove_system_core_action(core,target)


def prove(md,methods):
    verify(methods)
    need(sha256(bytes(md.game.__data__)).hexdigest()==ASSET_LOADER_GAME_SHA)
    t=md.game.net.mdtables
    clock,layer=at(t,"TypeDef",OWNER),at(t,"TypeDef",LAYER)
    need(type_name(clock)=="CupheadTime" and type_name(layer)=="Layer" and
         sum(x.NestedClass.row is layer and x.EnclosingClass.row is clock for x in rows(t,"NestedClass"))==1 and
         table_name(layer.Extends)=="TypeRef" and len(layer.FieldList)==5)
    signed_mscorlib(md,layer.Extends.row,"System.Enum")
    val=at(t,"Field",0x171f)
    need(layer.FieldList[0].row is val and str(val.Name)=="value__" and blob(val.Signature).hex()=="0608"
         and val.Flags.fdRTSpecialName and not val.Flags.fdStatic and not val.Flags.fdLiteral)
    keys=[]
    for i,name in enumerate(NAMES):
        f=at(t,"Field",0x1720+i)
        matches=[v for v in rows(t,"Constant") if table_name(v.Parent)=="Field" and v.Parent.row is f]
        need(layer.FieldList[i+1].row is f and str(f.Name)==name and f.Flags.fdLiteral and
             f.Flags.fdStatic and f.Flags.fdHasDefault and blob(f.Signature).hex()=="06118fc4" and
             len(matches)==1 and matches[0].Type==8 and matches[0].Padding==0 and len(blob(matches[0].Value))==4)
        keys.append(int.from_bytes(blob(matches[0].Value),"little",signed=True))
    need(len(set(keys))==4 and all(x>=0 for x in keys))
    for rid,(owner,name,sig,_) in BODY.items():
        method=at(t,"MethodDef",rid)
        need(method.Flags.mdStatic and not method.Flags.mdVirtual and
             method.ImplFlags.miManaged and method.ImplFlags.miIL)
        exact_body(md.game,methods,owner,rid,name,sig)
    for rid,name,sig in ((0x171b,"delta","06128fc8"),(0x171c,"globalSpeed","060c"),
                         (0x171d,"layers","0615122502080c"),(0x171e,"OnChangedEvent","0612ac98")):
        f=at(t,"Field",rid)
        need(str(f.Name)==name and f.Flags.fdStatic and not f.Flags.fdLiteral and not f.Flags.fdHasFieldRVA
             and blob(f.Signature).hex()==sig and sum(e.row is f for e in clock.FieldList)==1)
    need(at(t,"Field",0x171d).Flags.fdPrivate and read_uses(md.game,t,DICT)==DICT_USES)
    for rid,name,sig in ((0x66a,".ctor","200001"),(0x66b,"Add","20020113001301"),
                         (0x66c,"get_Item","200113011300"),(0x66d,"set_Item","20020113001301")):
        m=at(t,"MemberRef",rid)
        need(str(m.Name)==name and blob(m.Signature).hex()==sig and table_name(m.Class)=="TypeSpec" and
             blob(m.Class.row.Signature).hex()=="15122502080c")
    dictionary=at(t,"TypeRef",9)
    scope=dictionary.ResolutionScope
    need(table_name(scope)=="AssemblyRef" and type_name(dictionary)=="System.Collections.Generic.Dictionary`2")
    assembly=identity(scope.row)
    need(assembly[0]=="mscorlib" and assembly[-1]==bytes.fromhex("b77a5c561934e089"))
    clr=md.load(md.directory/"mscorlib.dll").net.mdtables
    need(len(rows(clr,"Assembly"))==1 and identity(at(clr,"Assembly",1))==assembly)
    spec=at(t,"MethodSpec",0x75)
    need(table_name(spec.Method)=="MethodDef" and spec.Method.row is at(t,"MethodDef",0xaff) and
         blob(spec.Instantiation).hex()=="0a01118fc4")
    code,_=exact_body(md.game,methods,0x391,0xaff,"GetValues","1001001d1e00")
    need(type_name(at(t,"TypeDef",0x391))=="EnumUtils" and sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==
         "c939dad7acf91eb7891177090f10b6431944a022ad64cb5dc78f41a1fd716009")
    for owner,typename,rid,sig,digest in (
        (0x3f2,"DeltaObject",0xdb0,"200001",
         "35063fe8f70a26e6e6e5b76c461da04bb3d8e0c1d6196a646fdc62780e7259dd"),
        (0xb26,"GCFreeUtils.GCFreeActionList",0x4529,"2002010802",
         "d01a009116e40ee98438ac025e8d34ef980531e96b4c81ef44265defeadfa1ca"),
    ):
        ctor=exact_method(t,owner,rid,".ctor",sig)
        code,_=exact_body(md.game,methods,owner,rid,".ctor",sig)
        need(type_name(at(t,"TypeDef",owner))==typename and not ctor.Flags.mdStatic and
             ctor.Flags.mdRTSpecialName and ctor.ImplFlags.miManaged and ctor.ImplFlags.miIL and
             sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==digest)
    call=exact_method(t,0xb26,0x452e,"Call","200001")
    need(not call.Flags.mdStatic and call.ImplFlags.miManaged and call.ImplFlags.miIL)
    clamp=at(t,"MemberRef",0x1a6)
    need(table_name(clamp.Class)=="TypeRef" and str(clamp.Name)=="Clamp" and
         blob(clamp.Signature).hex()=="00030c0c0c0c")
    core,owner,module=md.resolve_ref(t,clamp.Class.row)
    method=at(core,"MethodDef",0x9d0)
    need(module=="UnityEngine.CoreModule" and type_name(owner)=="UnityEngine.Mathf" and
         str(method.Name)=="Clamp" and blob(method.Signature).hex()=="00030c0c0c0c" and
         method.Flags.mdStatic and sum(e.row is method for e in owner.MethodList)==1)
    pe=md.load(md.directory/"UnityEngine.CoreModule.dll")
    body=CilMethodBody(_DnfileMethodBodyReader(pe,method))
    need(not body.exception_handlers and sha256(b"".join(i.get_bytes() for i in body.instructions)).hexdigest()==
         "876bced3419ec9ee7d6a37a91eefbd5a0adfd8752d390c0c99c5a9b9a21efd4a")
    prove_action_list(md,methods)
    # For System.Int32 enum literals in the nonnegative range, both the
    # signed Mono comparer and the unsigned CLR order agree exactly.
    return tuple(sorted(keys))


def emit(keys):
    need(type(keys) is tuple and len(keys)==4 and all(type(k) is int and 0<=k<=0x7fffffff for k in keys)
         and all(a<b for a,b in zip(keys,keys[1:])))
    return r"""
#include "cuphead_object_arena.h"
#include "cuphead_original_clock.h"

#define ONE 0x3f800000u
static const int32_t keys[]={@KEYS@};
static uint32_t generation,global_speed,layer_speed[4];
static unsigned char *delta_object,*event_list;
static CupClockChanged changed;
static void *context;

static int live(void) { return generation && generation==cup_rt_generation(); }
static int layer_slot(int32_t key)
{
    for (int i=0;i<4;++i) if (keys[i]==key) return i;
    return -1;
}
static int on_changed(void)
{
    const uint32_t g=generation;
    return live() && (!event_list || (cup_rt_typeof(event_list)==0x02000b26u &&
           changed(context,event_list)==1 && g==cup_rt_generation()));
}
int cup_aot_clock_publish(uint32_t g,unsigned char *delta,unsigned char *event,CupClockChanged call,void *p)
{
    if (!g || g!=cup_rt_generation() || g==generation || !call ||
        cup_rt_typeof(delta)!=0x020003f2u || cup_rt_typeof(event)!=0x02000b26u) return 0;
    global_speed=ONE;
    for (int i=0;i<4;++i) layer_speed[i]=ONE;
    delta_object=delta; event_list=event; changed=call; context=p; generation=g;
    return 1;
}
int cup_aot_clock_init(CupClockActionDispatch *dispatch)
{
    const uint32_t g=cup_rt_generation();
    if (!g || g==generation || !dispatch || !dispatch->invoke || !dispatch->log_error) return 0;
    unsigned char *event=cup_clock_action_list_new();
    /* Original DeltaObject has an empty managed payload; the arena uses
     * one padding word for a distinct, typed reference. */
    unsigned char *delta=event ? cup_rt_new(0x020003f2u,4u) : 0;
    return delta && cup_aot_clock_publish(g,delta,event,cup_clock_action_list_call,dispatch);
}
int cup_aot_clock_read_global(uint32_t *out)
{
    if (!live() || !out) return 0;
    *out=global_speed; return 1;
}
int cup_aot_clock_read_layer(int32_t key,uint32_t *out)
{
    const int i=layer_slot(key);
    if (!live() || i<0 || !out) return 0;
    *out=layer_speed[i]; return 1;
}
int cup_aot_clock_read_event(unsigned char **out)
{
    if (!live() || !out) return 0;
    *out=event_list; return 1;
}
int cup_aot_clock_read_delta(unsigned char **out)
{
    if (!live() || !out) return 0;
    *out=delta_object; return 1;
}
int cup_aot_clock_set_layer(int32_t key,uint32_t bits)
{
    const int i=layer_slot(key);
    if (!live() || i<0) return 0;
    layer_speed[i]=bits; return on_changed();
}
int cup_aot_clock_set_global(uint32_t bits)
{
    if (!live()) return 0;
    const uint32_t abs=bits&0x7fffffffu;
    /* Exact ordered Mathf.Clamp(v, 0, 1) comparisons. Neither NaNs nor
     * negative zero take either branch; keep the original binary32 bits. */
    if (abs<=0x7f800000u) {
        if ((bits>>31) && abs) bits=0;
        else if (!(bits>>31) && bits>ONE) bits=ONE;
    }
    global_speed=bits; return on_changed();
}
int cup_aot_clock_reset(void)
{
    /* set_GlobalSpeed dispatches before the layer writes. SetAll dispatches
     * again after all original enum entries have been written. */
    if (!cup_aot_clock_set_global(ONE)) return 0;
    for (int i=0;i<4;++i) layer_speed[i]=ONE;
    return on_changed();
}
""".replace("@KEYS@",",".join(str(k) for k in keys))
