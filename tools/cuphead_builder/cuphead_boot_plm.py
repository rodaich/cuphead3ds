"""Lower the original PlmManager.Init and its four authored delegate registrations."""
from hashlib import sha256

from .cuphead_boot_manager_instances import CCTOR_SHA, CTOR_SHA, need, prove as prove_managers
from .cuphead_collision_layout import blob, rows, table_name, type_name
from .cuphead_stage_managed_storage import RawStorage
from .cuphead_transform_list_proof import GAME, at, exact_body, exact_method

EVENTS=("OnSuspend","OnResume","OnConstrained","OnUnconstrained")
SIGNATURES=("12ab74","12ab78","12ab7c","12ab80")
EVENT_DIGESTS=(
    "233a073d42cd3adf97796e19f6f3cac006b6126a89d0772994c3fc4439689c5b",
    "34bae4ff1277ff7eacf9f4da7255caf305fff1b4b32ba61a4764ae13b37a8ee4",
    "5ab770fc3acb1fa0650eb8dfa8629b7f189e36b01d80bac443d18105bf61cbae",
    "749e8d6973da61065b5fd5bd65a02ac81609c21445fac882932603cd8a19b917",
)
INIT="d6bc9c0c67e3cfb88b8a60e6a01f9aced1dfc61bef01ef97306848c21ebe7890"


def specs():
    edges={1:0x0600430f,2:0x06004337,4:0x06004336,5:0x06004332}
    for i in range(4):
        edges.update({7+6*i:0x06004336,9+6*i:0x06004339+i,
                      10+6*i:0x0600431a+4*i,11+6*i:0x0600432a+2*i})
    yield 0xae2,0x4338,"Init","200001",INIT,edges,{}
    yield 0xae2,0x4336,"get_Interface","200012ab84","949e624ca58369a55cacd72699d080395e41fc370b990cb1bc132b0660537932",{1:0x0400492a},{}
    yield 0xae2,0x4337,"set_Interface","20010112ab84","1687ab1cd82675f771208c6353586e5305f5a6ff3289104b04ded64008e028c8",{2:0x0400492a},{}
    yield 0xadc,0x430f,".ctor","200001",CTOR_SHA,{1:0x0a00018c},{}
    yield 0xadc,0x4318,"Init","200001",CCTOR_SHA,{},{}
    for i,(event,sig,digest) in enumerate(zip(EVENTS,SIGNATURES,EVENT_DIGESTS)):
        yield 0xae2,0x4339+i,event,"200001",CCTOR_SHA,{},{}
        yield 0xadc,0x4310+2*i,"add_"+event,"200101"+sig,digest,            {1:0x04004925+i,6:0x04004925+i,9:0x0a00035d,10:0x02000add+i,12:0x2b0002bf+i},{16:3}


def verify_archive(game):
    for owner,rid,name,sig,digest,_,branches in specs():
        row=game[0x06000000|rid]
        need(tuple(row.get(k) for k in ("assembly","declaring_type_token","name","signature_hex","is_static",
                                       "exception_handlers"))==(GAME,f"0x{0x02000000|owner:08x}",name,sig,False,[]))
        code=row["instructions"]
        need(sha256(bytes.fromhex("".join(x["bytes"] for x in code))).hexdigest()==digest)
        for index,target in branches.items():
            need(code[index]["operand"]==code[target]["offset"])


def prove(md,game,digest,*,managers_verified=False):
    verify_archive(game)
    if not managers_verified:
        prove_managers(md,game,digest)
    tables=md.game.net.mdtables
    storage=RawStorage(md,digest)
    for owner,rid,name,sig,_,edges,branches in specs():
        exact_body(md.game,game,owner,rid,name,sig,edges=edges,branches=branches)
    concrete,iface=at(tables,"TypeDef",0xadc),at(tables,"TypeDef",0xae1)
    need(type_name(concrete)=="DummyPlmInterface" and type_name(iface)=="PlmInterface" and
         iface.Flags.tdInterface and concrete.Flags.tdAutoLayout and not concrete.Flags.tdAbstract and
         id(concrete) not in storage.explicit and id(concrete) not in storage.generic and
         table_name(concrete.Extends)=="TypeRef")
    storage.scoped(concrete.Extends.row,"mscorlib","System.Object")
    matches=[it for it in rows(tables,"InterfaceImpl") if it.Class.row is concrete]
    need(len(matches)==1 and table_name(matches[0].Interface)=="TypeDef" and matches[0].Interface.row is iface)
    need(tuple(storage.row_fields(concrete))==tuple(
        (f"0x{0x04004925+i:08x}",name,bytes.fromhex("06"+sig)) for i,(name,sig) in enumerate(zip(EVENTS,SIGNATURES))))
    for i,(event,sig) in enumerate(zip(EVENTS,SIGNATURES)):
        method=exact_method(tables,0xae1,0x432a+2*i,"add_"+event,"200101"+sig)
        impl=exact_method(tables,0xadc,0x4310+2*i,"add_"+event,"200101"+sig)
        delegate=at(tables,"TypeDef",0xadd+i)
        ctor=exact_method(tables,0xadd+i,0x431a+4*i,".ctor","2002011c18")
        invoke=exact_method(tables,0xadd+i,0x431b+4*i,"Invoke","200001")
        need(method.Flags.mdAbstract and method.Flags.mdVirtual and impl.Flags.mdVirtual and
             not impl.Flags.mdAbstract and table_name(delegate.Extends)=="TypeRef" and
             ctor.ImplFlags.miRuntime and invoke.ImplFlags.miRuntime)
        storage.scoped(delegate.Extends.row,"mscorlib","System.MulticastDelegate")
        compare=at(tables,"MethodSpec",0x2bf+i)
        need(blob(compare.Instantiation).hex()=="0a01"+sig and table_name(compare.Method)=="MemberRef")
        member=compare.Method.row
        need(str(member.Name)=="CompareExchange" and table_name(member.Class)=="TypeRef")
        storage.scoped(member.Class.row,"mscorlib","System.Threading.Interlocked")
    combine=at(tables,"MemberRef",0x35d)
    need(str(combine.Name)=="Combine" and table_name(combine.Class)=="TypeRef")
    storage.scoped(combine.Class.row,"mscorlib","System.Delegate")
    original=exact_method(tables,0xae1,0x4332,"Init","200001")
    implementation=exact_method(tables,0xadc,0x4318,"Init","200001")
    need(original.Flags.mdAbstract and original.Flags.mdVirtual and implementation.Flags.mdVirtual and
         not implementation.Flags.mdAbstract)
    return True


def emit(game):
    verify_archive(game)
    return r"""
#include "cuphead_boot_plm.h"
#include "cuphead_boot_manager_instances.h"
#include "cuphead_delegate.h"
#include "cuphead_object_arena.h"

static unsigned char *read_plm_ref(const unsigned char *field)
{
    uint32_t v=(uint32_t)field[0]|(uint32_t)field[1]<<8|(uint32_t)field[2]<<16|(uint32_t)field[3]<<24;
    return (unsigned char *)(uintptr_t)v;
}

int cup_aot_plm_init(void *unused,unsigned char *manager)
{
    (void)unused;
    if (!cup_rt_matches_payload(manager,CUP_PLM_MANAGER_TAG,4u)) return 0;
    unsigned char *iface=cup_rt_new(CUP_DUMMY_PLM_TAG,16u);
    if (!iface || !cup_rt_store_ref(manager,iface,CUP_DUMMY_PLM_TAG)) return 0;
    /* Original DummyPlmInterface.Init returns immediately. Each original
     * event starts null on this NEW object. Combine(null, closure) returns
     * closure, and the first CAS succeeds: startup is single-threaded and
     * this provider has no event source or intervening managed callbacks. */
    for (uint32_t i=0;i<4u;++i) {
        const uint32_t tag=CUP_PLM_DELEGATE_FIRST+i;
        unsigned char *field=iface+4u*i,*combined=0;
        unsigned char *leaf=cup_delegate_bind_plm(tag,manager,0x06004339u+i);
        if (read_plm_ref(manager)!=iface || read_plm_ref(field) || !leaf ||
            !cup_delegate_combine(tag,0,leaf,&combined) || combined!=leaf ||
            !cup_rt_store_ref(field,combined,tag)) return 0;
    }
    return 1;
}
"""


def verify_arm11(source,compiler):
    from .cuphead_player_template_native import run_private_arm11
    return run_private_arm11(source+r"""
static _Alignas(8) unsigned char arena[1024];
static unsigned char *manager;
static uint32_t awaited;
static int visit(unsigned char *target,uint32_t method,void *opaque,int invoke)
{
    return target==manager && method==awaited && opaque==&awaited && !invoke;
}
int main(void)
{
    unsigned char *bad=0,*prior=0;
    if (!cup_rt_bind_arena(arena,sizeof arena) || !cup_aot_plm_manager_get(0,&manager) ||
        !(bad=cup_rt_new(0x020009c7u,4u)) || cup_aot_plm_init(0,bad) ||
        cup_delegate_bind_plm(CUP_PLM_DELEGATE_FIRST,manager,0x0600433au)) return 1;
    for (uint32_t pass=0;pass<2u;++pass) {
        if (!cup_aot_plm_init(0,manager)) return 2;
        unsigned char *iface=read_plm_ref(manager);
        if (iface==prior || !cup_rt_matches_payload(iface,CUP_DUMMY_PLM_TAG,16u)) return 3;
        for (uint32_t i=0;i<4u;++i) {
            unsigned char *d=read_plm_ref(iface+4u*i);
            awaited=0x06004339u+i;
            if (!cup_delegate_inspect_plm(CUP_PLM_DELEGATE_FIRST+i,d,visit,&awaited) ||
                cup_delegate_inspect_plm(CUP_PLM_DELEGATE_FIRST+((i+1u)%4u),d,visit,&awaited)) return 4;
        }
        prior=iface;
    }
    return 0;
}
""",compiler,extra_sources=("cuphead_delegate.c",))
