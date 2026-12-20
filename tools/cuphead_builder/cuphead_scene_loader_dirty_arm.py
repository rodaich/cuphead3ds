"""Lower linked UI Graphic.SetVerticesDirty for the original loader Image."""
from . import cuphead_scene_loader_alpha_arm as alpha
from .cuphead_collision_layout import blob, CilMethodBody, _DnfileMethodBodyReader, rows, type_name
from .cuphead_original_scene_handoff import checked_method, row, token
from .cuphead_playerinput_layout import coded_index, playerinput_layout_from_metadata
from .cuphead_stage_managed_storage import RawStorage

DIRTY_FIELD, CALLBACK_FIELD = 0x04000115, 0x04000118


def prove(md,audit,sha):
    _,_,tag,size,_=alpha.prove(md,audit,sha)
    raw=RawStorage(md,sha)
    linked=raw.linked_ui()
    ui=linked.tables
    pe=md.load(md.directory/(alpha.UI+".dll"))
    alpha.need(pe.net.mdtables is ui)
    graphic=row(ui,"TypeDef",alpha.GRAPHIC)
    behaviour=row(ui,"TypeDef",0x0200001f)
    alpha.need(graphic.Extends.row is behaviour)
    for cls in (0x0200004e,0x02000062,alpha.GRAPHIC):
        derived=row(ui,"TypeDef",cls)
        alpha.need(not any(str(x.row.Name)=="IsActive" for x in derived.MethodList)
                   and not any(x.Class.row is derived and str(x.MethodDeclaration.row.Name)=="IsActive"
                               for x in rows(ui,"MethodImpl")))

    for tok,owner,ty,name,sig,static,hash_,edges in (
        (0x06000233,alpha.GRAPHIC,"UnityEngine.UI.Graphic","SetVerticesDirty","200001",False,
         "9e73d1bb4f5515083f6519047b87fc825165475996fbc94056603ccf4116651d",
         {2:0x06000086,7:DIRTY_FIELD,9:0x0600019a,11:CALLBACK_FIELD,14:CALLBACK_FIELD,15:0x0a000174}),
        (0x06000086,0x0200001f,"UnityEngine.EventSystems.UIBehaviour","IsActive","200002",False,
         "dca846183bda9b1affbd8311298e5a1682f83c963b949ab9e24af567089d2a67",{2:0x0a000043}),
        (0x0600019a,0x0200003e,"UnityEngine.UI.CanvasUpdateRegistry","RegisterCanvasElementForGraphicRebuild",
         "0001011280f4",True,"29b3816c631e1666514b6534c06801df59df91e9a577877b7dd7702eb9073330",
         {1:0x06000191,3:0x0600019c}),
    ):
        m=checked_method(ui,owner,tok,ty,name,sig,static)
        b=CilMethodBody(_DnfileMethodBodyReader(pe,m))
        alpha.need(not b.exception_handlers and alpha.digest(b.instructions)==hash_
                   and all(token(b.instructions[i])==want for i,want in edges.items()))

    active=row(ui,"MemberRef",0x0a000043)
    core,owner=raw.scoped(active.Class.row,"UnityEngine.CoreModule","UnityEngine.Behaviour")
    thunk=row(core,"MethodDef",0x06000219)
    alpha.need(str(active.Name)==str(thunk.Name)=="get_isActiveAndEnabled" and
               blob(active.Signature)==blob(thunk.Signature)==bytes.fromhex("200002") and
               any(x.row is thunk for x in owner.MethodList) and not thunk.Flags.mdStatic and
               thunk.ImplFlags.miInternalCall and not thunk.Rva)
    callback=row(ui,"MemberRef",0x0a000174)
    tables,action=raw.scoped(callback.Class.row,"UnityEngine.CoreModule","UnityEngine.Events.UnityAction")
    invoke=row(tables,"MethodDef",0x06001690)
    alpha.need(tables is core and str(callback.Name)==str(invoke.Name)=="Invoke" and
               blob(callback.Signature)==blob(invoke.Signature)==bytes.fromhex("200001") and
               any(x.row is invoke for x in action.MethodList) and invoke.Flags.mdVirtual)
    for tok,name,sig in ((DIRTY_FIELD,"m_VertsDirty","0602"),(CALLBACK_FIELD,"m_OnDirtyVertsCallback","061271")):
        f=row(ui,"Field",tok)
        alpha.need(str(f.Name)==name and blob(f.Signature).hex()==sig and not f.Flags.fdStatic
                   and any(x.row is f for x in graphic.FieldList))
    f=row(ui,"Field",CALLBACK_FIELD)
    coded,end=coded_index(blob(f.Signature),2)
    alpha.need(end==3 and coded&3==1)
    cb_tables,cb_type=raw.scoped(row(ui,"TypeRef",0x01000000|(coded>>2)),
                                 "UnityEngine.CoreModule","UnityEngine.Events.UnityAction")
    alpha.need(cb_tables is core and cb_type is action)
    layout=linked.build((alpha.UI+".dll",alpha.UI,"Image"),(playerinput_layout_from_metadata(md,sha),))
    dirty=layout["fields"][f"0x{DIRTY_FIELD:08x}"]["offset"]
    offset=layout["fields"][f"0x{CALLBACK_FIELD:08x}"]["offset"]
    slot=layout["reference_slot_shapes"][f"0x{CALLBACK_FIELD:08x}"]
    alpha.need(layout["authoritative_component"]["instance_payload_bytes"]==size and slot["width"]==4)
    return tag,size,dirty,offset


def emit(proof):
    tag,size,dirty,callback=proof
    alpha.need(alpha.UI_NATIVE_BASE<tag<alpha.UI_NATIVE_BASE+0x100000
               and 0<=dirty<size<=65532 and callback%4==0 and 0<=callback<=size-4
               and not callback<=dirty<callback+4)
    return r'''
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#define DIRTY_IMAGE_TAG UINT32_C(@tag@)
#define DIRTY_IMAGE_SIZE @size@u
#define DIRTY_IMAGE_FLAG @dirty@u
#define DIRTY_IMAGE_CALLBACK @callback@u

/* Scoped UnityEngine.UI.CanvasUpdateRegistry slot and UnityAction dispatch.
 * The real queue and delegate providers are required, not optional hooks. */
extern void cup_ui_register_graphic_rebuild(unsigned char *image);
extern void cup_ui_invoke_dirty_vertices_action(unsigned char *action);

void cup_ui_graphic_set_vertices_dirty(unsigned char *image) {
    const uint32_t generation=cup_rt_generation();
    unsigned char *owner=0;
    uint32_t enabled=0,active=0;
    if (!generation || !cup_rt_matches_payload(image,DIRTY_IMAGE_TAG,DIRTY_IMAGE_SIZE) ||
        !cup_u_is_registered_component(image,DIRTY_IMAGE_TAG) ||
        !cup_u_read_current_behaviour_enabled(image,&enabled) ||
        !cup_u_read_component_gameobject(image,&owner)) __builtin_trap();
    if (!enabled) return;
    unsigned char *transform=cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM);
    if (!transform || !cup_u_read_transform_owner_active_in_hierarchy(transform,CUP_NATIVE_TRANSFORM,&active))
        __builtin_trap();
    if (!active) return;
    image[DIRTY_IMAGE_FLAG]=1;
    cup_ui_register_graphic_rebuild(image);
    if (generation!=cup_rt_generation() ||
        !cup_rt_matches_payload(image,DIRTY_IMAGE_TAG,DIRTY_IMAGE_SIZE)) __builtin_trap();
    /* Reload the field after the original registration call, not before. */
    const unsigned char *p=image+DIRTY_IMAGE_CALLBACK;
    uint32_t bits=(uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
    unsigned char *action=(unsigned char *)(uintptr_t)bits;
    if (action) {
        if (!cup_rt_typeof(action)) __builtin_trap();
        cup_ui_invoke_dirty_vertices_action(action);
    }
}
'''.replace("@tag@",hex(tag)).replace("@size@",str(size)).replace("@dirty@",str(dirty)).replace(
        "@callback@",str(callback))


def verify_arm11(source,compiler):
    from .cuphead_player_template_native import run_private_arm11
    run_private_arm11(source+r"""
static _Alignas(8) unsigned char arena[4096];
static unsigned char *action;
static unsigned calls,invoke;
void cup_ui_register_graphic_rebuild(unsigned char *image) {
    if (image[DIRTY_IMAGE_FLAG]!=1) __builtin_trap();
    ++calls;
    if (calls==2 && !cup_rt_store_ref(image+DIRTY_IMAGE_CALLBACK,action,0x020002aau))
        __builtin_trap();
}
void cup_ui_invoke_dirty_vertices_action(unsigned char *obj) {
    if (obj!=action || calls!=2) __builtin_trap();
    ++invoke;
}
static const CupTransformPoseWords pose={{0,0,0},{0,0,0,0x3f800000},{0x3f800000,0x3f800000,0x3f800000}};
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *image=cup_rt_new(DIRTY_IMAGE_TAG,DIRTY_IMAGE_SIZE);
    unsigned char *disabled=cup_rt_new(DIRTY_IMAGE_TAG,DIRTY_IMAGE_SIZE);
    action=cup_rt_new(0x020002aau,4);
    const CupPrefabOwnerBoot owner={go,transform,UINT32_MAX,0,1,0,&pose};
    const CupPrefabComponentBoot comps[]={{transform,0},{image,0},{disabled,0}};
    const CupAuthoredBehaviour authored[]={{image,DIRTY_IMAGE_TAG,1},{disabled,DIRTY_IMAGE_TAG,0}};
    if (!go || !transform || !image || !disabled || !action ||
        !cup_u_register_prefab_structure(&owner,1,comps,3) ||
        !cup_u_restore_authored_behaviour_batch(cup_rt_generation(),authored,2)) return 2;
    cup_ui_graphic_set_vertices_dirty(image);
    if (calls || invoke || image[DIRTY_IMAGE_FLAG]) return 3;
    if (!cup_u_publish_gameobject_active_self(go,1)) return 4;
    cup_ui_graphic_set_vertices_dirty(disabled);
    if (calls || invoke || disabled[DIRTY_IMAGE_FLAG]) return 5;
    cup_ui_graphic_set_vertices_dirty(image);
    if (calls!=1 || invoke || image[DIRTY_IMAGE_FLAG]!=1) return 6;
    cup_ui_graphic_set_vertices_dirty(image);
    if (calls!=2 || invoke!=1) return 7;
    return 0;
}
""",compiler,extra_sources=("cuphead_managed_string.c","cuphead_unity_scene_view_state.c"))
