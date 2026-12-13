"""Private, exact ARM11 lowering of the original title audio prefab's Awake."""
from hashlib import sha256

from .cuphead_boot_engine_member import exact_linked_member
from .cuphead_boot_prefab_awake_arm import prove_base,verify_base
from .cuphead_collision_layout import blob,type_name
from .cuphead_stage_managed_storage import ASSET_LOADER_GAME_SHA
from .cuphead_transform_list_proof import GAME,at,exact_body

AWAKE,GET,TYPE,FIELD=0x06003a48,0x06003a45,0x020009b5,0x0400427c
EDGES={1:0x0600095f,3:FIELD,5:0x0a00015c,6:0x0a000430}
BODIES={
    AWAKE:("Awake","200001",False,True,"02285f09000602807c42000402285c01000a283004000a2a"),
    GET:("get_Instance","000012a6d4",True,False,"7e7c4200042a"),
}


def need(ok):
    if not ok:
        raise ValueError("title_audio_awake_original_contract")


def verify(methods):
    verify_base(methods)
    for token,(name,sig,static,virtual,body) in BODIES.items():
        row=methods[token]
        need(tuple(row.get(k) for k in ("assembly","type","declaring_type_token","name","signature_hex",
                                       "is_static","is_virtual","exception_handlers"))==
             (GAME,"StartScreenAudio",f"0x{TYPE:08x}",name,sig,static,virtual,[]) and
             not row.get("local_signature_hex") and
             "".join(code["bytes"] for code in row["instructions"])==body)


def prove(md,methods):
    verify(methods)
    need(sha256(bytes(md.game.__data__)).hexdigest()==ASSET_LOADER_GAME_SHA)
    prove_base(md,methods,TYPE&0xffffff)
    t=md.game.net.mdtables
    cls=at(t,"TypeDef",TYPE&0xffffff)
    field=at(t,"Field",FIELD&0xffffff)
    need(type_name(cls)=="StartScreenAudio" and str(field.Name)=="startScreenAudio" and
         field.Flags.fdStatic and not field.Flags.fdHasFieldRVA and not field.Flags.fdLiteral and
         blob(field.Signature)==bytes.fromhex("0612a6d4") and any(x.row is field for x in cls.FieldList))
    for token,(name,sig,static,virtual,_) in BODIES.items():
        raw=at(t,"MethodDef",token&0xffffff)
        need(bool(raw.Flags.mdStatic)==static and bool(raw.Flags.mdVirtual)==virtual and
             raw.ImplFlags.miManaged and raw.ImplFlags.miIL)
        exact_body(md.game,methods,TYPE&0xffffff,token&0xffffff,name,sig,
                   edges=EDGES if token==AWAKE else {0:FIELD})
    for token,declaring,name,sig,static in (
        (0x0a00015c,"UnityEngine.Component","get_gameObject","20001249",False),
        (0x0a000430,"UnityEngine.Object","DontDestroyOnLoad","000101128205",True)):
        need(exact_linked_member(md,t,token,declaring,name,sig,static))


def emit(methods):
    verify(methods)
    return r"""
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

static uint32_t current_generation;
static unsigned char *current;

int cup_aot_title_audio_read_current(unsigned char **out)
{
    const uint32_t g=cup_rt_generation();
    if (!g || !out) return 0;
    /* Original ldsfld returns the CLR reference, even after destruction.
       Unity's caller-side equality test is separate. */
    *out=g==current_generation ? current : 0;
    return 1;
}

int cup_aot_title_audio_awake(unsigned char *self)
{
    const uint32_t g=cup_rt_generation();
    unsigned char *owner=0;
    uint32_t active=0;
    if (!cup_u_read_component_gameobject(self,&owner)) return 0;
    const unsigned char *transform=cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM);
    if (!cup_u_scene_contains_live(g,self,0x020009b5u,transform) ||
        !cup_u_read_transform_owner_active_in_hierarchy(transform,CUP_NATIVE_TRANSFORM,&active) || active!=1u ||
        !cup_u_set_monobehaviour_use_gui_layout(self,0)) return 0;
    current_generation=g;
    current=self;
    return cup_u_scene_membership_mark_persistent(g,owner);
}
"""
