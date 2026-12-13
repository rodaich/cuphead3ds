"""Lower the original generation-local OnlineManager and PlmManager getters.

This allocates their actual managed objects. It does not implement Steam,
initialize either interface, or pretend that the original already booted.
"""
from hashlib import sha256

from .cuphead_collision_layout import blob, table_name, type_name
from .cuphead_stage_managed_storage import ASSET_LOADER_GAME_SHA, RawStorage
from .cuphead_transform_list_proof import GAME, at, exact_body, exact_method

OWNERS = (
    ("OnlineManager", 0x9c7, 0x3ad5, 0x3ad6, 0x3ada, 0x429f, "12a71c", "12a714",
     "d2c4c99f406acbe51a87c660959931b3b3e29e729d7bd1eafde2328172dd0ddf"),
    ("PlmManager", 0xae2, 0x4334, 0x4335, 0x433d, 0x4929, "12ab88", "12ab84",
     "3a118f16940075f8bf05c212ed148bc7e8f28ee0844adbb22338f1f1ae759916"),
)
CTOR_SHA = "35063fe8f70a26e6e6e5b76c461da04bb3d8e0c1d6196a646fdc62780e7259dd"
CCTOR_SHA = "684888c0ebb17f374298b65ee2807526c066094c701bcc7ebbe1c1095f494fc1"


def need(ok):
    if not ok:
        raise ValueError("original_manager_singletons_unverified")


def specs():
    for _,owner,ctor,get,cctor,field,sig,_,digest in OWNERS:
        static=0x04000000|field
        yield (owner,ctor,".ctor","200001",False,CTOR_SHA,{1:0x0a00018c},{})
        yield (owner,get,"get_Instance","0000"+sig,True,digest,
               {0:static,2:0x06000000|ctor,3:static,4:static},{1:4})
        yield (owner,cctor,".cctor","000001",True,CCTOR_SHA,{},{})


def verify_archive(game):
    for owner,method,name,signature,static,digest,edges,branches in specs():
        row=game[0x06000000|method]
        need(tuple(row.get(k) for k in (
            "assembly","declaring_type_token","name","signature_hex","is_static","exception_handlers"
        ))==(GAME,f"0x{0x02000000|owner:08x}",name,signature,static,[]))
        code=row["instructions"]
        need(sha256(bytes.fromhex("".join(i["bytes"] for i in code))).hexdigest()==digest)
        for i,target in edges.items():
            need(int.from_bytes(bytes.fromhex(code[i]["bytes"])[-4:],"little")==target)
        for i,target in branches.items():
            need(code[i]["operand"]==code[target]["offset"])


def prove(md,game,digest):
    verify_archive(game)
    need(digest==ASSET_LOADER_GAME_SHA and sha256(bytes(md.game.__data__)).hexdigest()==digest)
    t=md.game.net.mdtables
    raw=RawStorage(md,digest)
    for owner,method,name,signature,static,_,edges,branches in specs():
        exact_body(md.game,game,owner,method,name,signature,edges=edges,branches=branches)
        flags=exact_method(t,owner,method,name,signature).Flags
        need(bool(flags.mdStatic)==static and not flags.mdVirtual)
    for name,owner,_,_,_,field,sig,interface,_ in OWNERS:
        cls=at(t,"TypeDef",owner)
        need(type_name(cls)==name and cls.Flags.tdAutoLayout and not cls.Flags.tdAbstract and
             id(cls) not in raw.explicit and id(cls) not in raw.generic and
             table_name(cls.Extends)=="TypeRef")
        raw.scoped(cls.Extends.row,"mscorlib","System.Object")
        instance=at(t,"Field",field)
        need(tuple(entry.row for entry in cls.FieldList)==(instance,at(t,"Field",field+1)) and
             str(instance.Name)=="instance" and instance.Flags.fdStatic and not instance.Flags.fdInitOnly and
             not instance.Flags.fdLiteral and not instance.Flags.fdHasFieldRVA and
             blob(instance.Signature).hex()=="06"+sig and
             tuple(raw.row_fields(cls))==((f"0x{0x04000000|field+1:08x}","<Interface>k__BackingField",
                                          bytes.fromhex("06"+interface)),))
    ctor=at(t,"MemberRef",0x18c)
    need(str(ctor.Name)==".ctor" and blob(ctor.Signature).hex()=="200001" and
         table_name(ctor.Class)=="TypeRef")
    _,base=raw.scoped(ctor.Class.row,"mscorlib","System.Object")
    obj_ctor,=tuple(f.row for f in base.MethodList if str(f.row.Name)==".ctor" and
                    blob(f.row.Signature).hex()=="200001")
    from .cuphead_collision_layout import CilMethodBody, _DnfileMethodBodyReader
    pe=md.load(md.directory/"mscorlib.dll")
    body=CilMethodBody(_DnfileMethodBodyReader(pe,obj_ctor))
    need(not body.exception_handlers and b"".join(x.get_bytes() for x in body.instructions)==b"\x2a")
    return True


def emit(game):
    verify_archive(game)
    return r"""
#include "cuphead_boot_manager_instances.h"
#include "cuphead_object_arena.h"

static uint32_t managers_generation;
static unsigned char *online_manager,*plm_manager;

static int manager_instance(unsigned char **slot,uint32_t type,unsigned char **out)
{
    const uint32_t generation=cup_rt_generation();
    if (!out || !generation) return 0;
    if (generation!=managers_generation) {
        /* Authenticated empty class constructors and default CLR null. */
        online_manager=plm_manager=0;
        managers_generation=generation;
    }
    if (!*slot) {
        /* Exact System.Object-only constructor and a single initially-null
         * interface field (no Unity wrapper, no platform service). */
        unsigned char *fresh=cup_rt_new(type,4u);
        if (!fresh) return 0;
        *slot=fresh;
    }
    if (!cup_rt_matches_payload(*slot,type,4u)) return 0;
    *out=*slot;
    return 1;
}

int cup_aot_online_manager_get(void *unused,unsigned char **out)
{
    (void)unused;
    return manager_instance(&online_manager,0x020009c7u,out);
}

int cup_aot_plm_manager_get(void *unused,unsigned char **out)
{
    (void)unused;
    return manager_instance(&plm_manager,0x02000ae2u,out);
}
"""


def verify_arm11(source,compiler):
    from .cuphead_player_template_native import run_private_arm11
    return run_private_arm11(source+r"""
static _Alignas(8) unsigned char space[96],next_space[96],tiny[16];
int main(void)
{
    unsigned char *a=0,*b=0,*same=0,*unwritten=(void *)4;
    if (cup_aot_online_manager_get(0,&unwritten) || unwritten!=(void *)4) return 1;
    if (!cup_rt_bind_arena(tiny,sizeof tiny) || !cup_rt_new(0x02000002u,4u) ||
        cup_aot_online_manager_get(0,&unwritten) || unwritten!=(void *)4) return 2;
    if (!cup_rt_bind_arena(space,sizeof space) || cup_aot_online_manager_get(0,0) ||
        !cup_aot_online_manager_get(0,&a) || !cup_aot_plm_manager_get(0,&b) || a==b ||
        !cup_rt_matches_payload(a,0x020009c7u,4u) || !cup_rt_matches_payload(b,0x02000ae2u,4u) ||
        *(const uint32_t *)a || *(const uint32_t *)b) return 3;
    if (!cup_aot_online_manager_get(0,&same) || same!=a ||
        !cup_aot_plm_manager_get(0,&same) || same!=b) return 4;
    if (!cup_rt_bind_arena(next_space,sizeof next_space) ||
        !cup_aot_plm_manager_get(0,&same) || same==a || same==b ||
        !cup_rt_matches_payload(same,0x02000ae2u,4u) || *(const uint32_t *)same) return 5;
    return 0;
}
""",compiler)
