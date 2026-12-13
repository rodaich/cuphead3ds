"""Verify the original title's Awake and emit its private ARM11 call sequence."""
from hashlib import sha256
from dataclasses import dataclass

from .cuphead_boot_prefab_awake_arm import prove_base, verify_base
from .cuphead_collision_layout import blob, identity, rows, table_name, type_name
from .cuphead_playerinput_layout import playerinput_layout_from_metadata
from .cuphead_stage_managed_storage import ASSET_LOADER_GAME_SHA, RawStorage
from .cuphead_transform_list_proof import GAME, at, exact_body, exact_method

AWAKE, TYPE, SLOT, IN_GAME = 0x06003a38, 0x020009b2, 0x04004274, 0x040017bd
PREFIX = 0x7003b926
DEFINITIONS = {
    AWAKE: (TYPE, "Awake", "200001", False, True,
            "088e76c53fc39277cc35509c94136426e5c120627124fe0776f8f3ffc10c5d54"),
    0x06003ae6: (0x020009ca, "Reset", "000001", True, False,
                 "542d691aff826c8b802d6a36ef8a0c005fcc623219a8b545ebca7fa1487c621d"),
}
EDGES = {1:0x0600095f, 2:PREFIX, 3:0x0a000a8a, 4:0x0a00019f, 5:0x0a000479,
         7:0x06000d92, 8:0x06000da7, 9:0x06003ae6, 12:SLOT, 14:IN_GAME, 15:0x0600426d}


def need(condition):
    if not condition:
        raise ValueError("title_awake_original_contract")


def verify(methods):
    verify_base(methods)
    for token,(owner,name,sig,static,virtual,digest) in DEFINITIONS.items():
        row=methods[token]
        code=row["instructions"]
        need(tuple(row.get(k) for k in ("assembly","declaring_type_token","name","signature_hex",
                                     "is_static","is_virtual","exception_handlers"))==
             (GAME,f"0x{owner:08x}",name,sig,static,virtual,[]) and
             not row.get("local_signature_hex") and
             sha256(bytes.fromhex("".join(i["bytes"] for i in code))).hexdigest()==digest)
    need(methods[0x06003ae6]["instructions"][1]["offset"]==0x21098c)


@dataclass(frozen=True)
class AwakePlan:
    size: int
    slot: int
    prefix: tuple


def _plan(methods,size,offset,text):
    need(type(size) is int and 0<size<=65532 and size%4==0 and
         type(offset) is int and 0<=offset<size and type(text) is str and text and
         methods[AWAKE]["instructions"][2]["operand"]["value"]==text)
    raw=text.encode("utf-16-le",errors="surrogatepass")
    need(0<len(raw)<=256)
    return AwakePlan(size,offset,tuple(int.from_bytes(raw[i:i+2],"little") for i in range(0,len(raw),2)))


def _verify_member(md,t,token,owner,name,sig,module):
    m=at(t,"MemberRef",token&0xffffff)
    need(str(m.Name)==name and blob(m.Signature).hex()==sig and table_name(m.Class)=="TypeRef" and
         type_name(m.Class.row)==owner)
    ref=m.Class.row
    if module=="mscorlib":
        scope=ref.ResolutionScope
        need(table_name(scope)=="AssemblyRef" and identity(scope.row)[0]=="mscorlib" and
             identity(scope.row)[-1]==bytes.fromhex("b77a5c561934e089"))
        linked=md.directory/"mscorlib.dll"
        need(linked.is_file() and not linked.is_symlink())
        clr=md.load(linked).net.mdtables
        manifests=rows(clr,"Assembly")
        owners=[r for r in rows(clr,"TypeDef") if type_name(r)==owner]
        need(len(manifests)==len(owners)==1 and identity(manifests[0])==identity(scope.row))
        linked_type=owners[0]
    else:
        _,linked_type,mod=md.resolve_ref(t,ref)
        need(mod==module)
    matches=[x.row for x in linked_type.MethodList
             if str(x.row.Name)==name and blob(x.row.Signature).hex()==sig]
    need(len(matches)==1 and matches[0].Flags.mdStatic)


def prove(md,methods):
    verify(methods)
    need(sha256(bytes(md.game.__data__)).hexdigest()==ASSET_LOADER_GAME_SHA)
    t=md.game.net.mdtables
    prove_base(md,methods,TYPE&0xffffff)
    for tok,(owner,name,sig,static,virtual,_) in DEFINITIONS.items():
        method=at(t,"MethodDef",tok&0xffffff)
        need(bool(method.Flags.mdStatic)==static and bool(method.Flags.mdVirtual)==virtual and
             method.ImplFlags.miManaged and method.ImplFlags.miIL)
        exact_body(md.game,methods,owner&0xffffff,tok&0xffffff,name,sig,
                   edges=EDGES if tok==AWAKE else {1:0x040042a4})
    for own,m,name,sig in ((0x3ed,0xd92,"Init","00010102"),
                           (0x3f0,0xda7,"Reset","000001"),
                           (0xacb,0x426d,"ResetPlayers","000001")):
        method=exact_method(t,own,m,name,sig)
        need(method.Flags.mdStatic and method.ImplFlags.miManaged and method.ImplFlags.miIL)
    for tok,own,name,sig,mod in (
        (0x0a000a8a,"UnityEngine.Application","get_version","00000e","UnityEngine.CoreModule"),
        (0x0a00019f,"System.String","Concat","00020e0e0e","mscorlib"),
        (0x0a000479,"UnityEngine.Debug","Log","0001011c","UnityEngine.CoreModule"),
    ):
        _verify_member(md,t,tok,own,name,sig,mod)
    for tok,own,typename,name,static in (
        (SLOT,TYPE,"StartScreen","shouldLoadSlotSelect",False),
        (IN_GAME,0x0200040b,"PlayerData","inGame",True),
    ):
        cls=at(t,"TypeDef",own&0xffffff)
        f=at(t,"Field",tok&0xffffff)
        need(type_name(cls)==typename and str(f.Name)==name and blob(f.Signature)==b"\x06\x02" and
             bool(f.Flags.fdStatic)==static and not f.Flags.fdLiteral and not f.Flags.fdHasFieldRVA and
             sum(e.row is f for e in cls.FieldList)==1)
    fields=RawStorage(md,ASSET_LOADER_GAME_SHA).build((GAME,"","StartScreen"),
                                                     (playerinput_layout_from_metadata(md,ASSET_LOADER_GAME_SHA),))
    abi=fields["authoritative_component"]
    slot=fields["fields"][f"0x{SLOT:08x}"]
    need(abi["typedef_token"]==TYPE and slot["owner_token"]==f"0x{TYPE:08x}" and
         slot["signature_hex"]=="0602" and slot["object_size"]==abi["instance_payload_bytes"])
    prefix=getattr(md.game.net.user_strings.get(PREFIX&0xffffff),"value",None)
    return _plan(methods,abi["instance_payload_bytes"],slot["offset"],prefix)


def emit(plan):
    need(isinstance(plan,AwakePlan) and type(plan.size) is int and 0<plan.size<=65532 and
         plan.size%4==0 and type(plan.slot) is int and 0<=plan.slot<plan.size and
         type(plan.prefix) is tuple and 0<len(plan.prefix)<=128 and
         all(type(x) is int and 0<=x<=65535 for x in plan.prefix))
    return r"""
#include "cuphead_title_awake.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_original_clock.h"
#include "cuphead_pause_state.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

static int same_title(const CupTitleAwake *s)
{
    return s->generation==cup_rt_generation() &&
           s->epoch==cup_u_scene_membership_world_epoch(s->generation);
}

static unsigned char *version_log(const unsigned char *version)
{
    static const uint16_t prefix[]={@PREFIX@};
    enum { LENGTH=sizeof prefix/sizeof *prefix };
    uint16_t joined[512];
    uint32_t n=0;
    unsigned char *literal=cup_rt_intern_string(prefix,LENGTH);
    if (!literal || (version && !cup_rt_string_length(version,&n))) return 0;
    if (!n) return literal;
    if (n>sizeof joined/sizeof *joined-LENGTH ||
        !cup_rt_copy_string_units(version,joined+LENGTH,n)) return 0;
    for (uint32_t i=0;i<LENGTH;++i) joined[i]=prefix[i];
    return cup_rt_new_serialized_string(joined,LENGTH+n);
}

int cup_aot_title_awake(CupTitleAwake *s,unsigned char *self,const CupTitleAwakeServices *api)
{
    const uint32_t g=cup_rt_generation(), epoch=cup_u_scene_membership_world_epoch(g);
    unsigned char *go=0,*version=0;
    uint32_t active=0;
    if (!s || s->owner || !api || !api->boot || !api->get_version || !api->debug_log ||
        !api->store_in_game || !api->reset_players || !epoch ||
        !cup_rt_matches_payload(self,0x020009b2u,@SIZE@u) ||
        !cup_u_read_component_gameobject(self,&go)) return 0;
    const unsigned char *tr=cup_u_get_transform(go,CUP_NATIVE_TRANSFORM);
    if (!cup_u_scene_contains_live(g,self,0x020009b2u,tr) ||
        !cup_u_read_transform_owner_active_in_hierarchy(tr,CUP_NATIVE_TRANSFORM,&active) ||
        active!=1u || !cup_u_set_monobehaviour_use_gui_layout(self,0)) return 0;
    s->owner=s; s->receiver=self; s->generation=g; s->epoch=epoch; s->finished=0;
    if (!api->get_version(api->context,&version) || !same_title(s)) return 0;
    unsigned char *message=version_log(version);
    if (!message || !api->debug_log(api->context,message) || !same_title(s) ||
        !cup_boot_full_init_original((void *)api->boot) || !same_title(s) ||
        !cup_aot_clock_reset() || !same_title(s) ||
        !cup_u_pause_state_write(0x21098cu,0)) return 0;
    self[@OFFSET@u]=0; /* Exactly one managed Boolean at the verified field offset. */
    if (!api->store_in_game(api->context,0) || !same_title(s) ||
        !api->reset_players(api->context) || !same_title(s)) return 0;
    s->finished=1;
    return 1;
}
""".replace("@SIZE@",str(plan.size)).replace("@OFFSET@",str(plan.slot)).replace(
        "@PREFIX@",",".join(str(x) for x in plan.prefix))
