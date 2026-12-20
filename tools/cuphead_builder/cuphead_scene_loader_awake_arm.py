"""Lower the original SceneLoader.Awake; SetIconAlpha remains a managed import."""
from hashlib import sha256

from . import cuphead_boot_prefab_awake_arm as base
from . import cuphead_persistent_awake_proof as persistent
from .cuphead_boot_engine_member import exact_linked_member
from .cuphead_original_scene_handoff import body, checked_method, token
from .cuphead_scene_loader_instance_arm import FIELD, GAME, OWNER, prove as prove_instance

ENTRY, ALPHA = 0x0600443c, 0x06004441


def prove(md, audit, sha):
    key = prove_instance(md, audit, sha)
    base.prove_base(md, audit, OWNER & 0xffffff)
    pe = md.game
    tables = pe.net.mdtables
    awake = checked_method(tables, OWNER, ENTRY, "SceneLoader", "Awake", "200001", False)
    checked_method(tables, OWNER, ALPHA, "SceneLoader", "SetIconAlpha", "2001010c", False)
    record = audit[ENTRY]
    persistent.verify_caller(ENTRY, record)
    code = body(pe, record, awake, GAME, "Awake", "200001")
    persistent.need(awake.Flags.mdVirtual and sha256(
        b"".join(i.get_bytes() for i in code)).hexdigest() == persistent.SITES[ENTRY][2]
        and tuple(token(code[i]) for i in (1, 3, 6, 8, 9))
        == (base.BASE, FIELD, ALPHA, persistent.GET_OWNER, persistent.DONT_DESTROY)
        and code[5].get_bytes() == bytes.fromhex("2200000000"),
        "scene_loader_exact_awake_unverified")
    for member in persistent.MEMBERS:
        persistent.need(exact_linked_member(md, tables, *member),
                        "scene_loader_exact_awake_engine_unverified")
    return key


def emit():
    return r"""
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

extern void cup_scene_loader_store_awake_instance(unsigned char *);
extern void cup_aot_06004441(unsigned char *,float);

void cup_aot_0600443c(unsigned char *self) {
    const uint32_t generation=cup_rt_generation();
    unsigned char *owner=0;
    if (!generation || !cup_u_is_registered_component(self,UINT32_C(0x02000afc)) ||
        !cup_u_set_monobehaviour_use_gui_layout(self,0u)) __builtin_trap();
    cup_scene_loader_store_awake_instance(self);
    cup_aot_06004441(self,0.0f);
    if (generation!=cup_rt_generation() || !cup_u_read_component_gameobject(self,&owner) ||
        !cup_u_scene_membership_mark_persistent(generation,owner)) __builtin_trap();
}
"""


def verify_arm11(structure, key, compiler, *, statics=None, alpha=None, dirty=None):
    from .cuphead_player_template_native import run_private_arm11
    from .cuphead_scene_loader_instance_arm import emit as instance
    initialization = statics if statics is not None else r"""
int cup_scene_loader_ensure_initialized(void) { return cup_rt_generation()!=0; }
"""
    alpha_source=("#define VERIFY_LINKED_ALPHA 1\n"+alpha) if alpha is not None else ""
    dirty_source=("#define VERIFY_LINKED_DIRTY 1\n"+dirty) if dirty is not None else ""
    run_private_arm11(structure+instance(key)+emit()+initialization+alpha_source+dirty_source+r"""
static _Alignas(8) unsigned char arena[32768];
static unsigned char *owner_handles[LOADER_OWNER_COUNT],*component_handles[LOADER_COMP_COUNT];
static unsigned calls;
unsigned char *cup_scene_loader_resource_load(unsigned char *key) { (void)key; __builtin_trap(); }
unsigned char *cup_scene_loader_resource_instantiate(unsigned char *obj) { (void)obj; __builtin_trap(); }
static void verify_awake_boundary(unsigned char *self,uint32_t bits) {
    uint32_t gui=9;
    if (self!=component_handles[LOADER_ROOT_SCRIPT] || bits!=0 ||
        cup_aot_0600441a()!=self ||
        !cup_u_read_monobehaviour_use_gui_layout(self,&gui) || gui!=0 ||
        cup_u_scene_membership_is_persistent(cup_rt_generation(),owner_handles[0])) __builtin_trap();
    ++calls;
}
#ifdef VERIFY_LINKED_ALPHA
static unsigned char *verified_icon;
#ifdef VERIFY_LINKED_DIRTY
static unsigned expected_calls=1;
void cup_ui_invoke_dirty_vertices_action(unsigned char *action) { (void)action; __builtin_trap(); }
void cup_ui_register_graphic_rebuild(unsigned char *image) {
    if (image!=verified_icon || image[DIRTY_IMAGE_FLAG]!=1) __builtin_trap();
    verify_awake_boundary(component_handles[LOADER_ROOT_SCRIPT],
                          alpha_read_word(image+ALPHA_COLOR_OFFSET+12));
}
#else
void cup_ui_graphic_set_vertices_dirty(unsigned char *image) {
    if (image!=verified_icon) __builtin_trap();
    verify_awake_boundary(component_handles[LOADER_ROOT_SCRIPT],
                          alpha_read_word(image+ALPHA_COLOR_OFFSET+12));
}
#endif
#else
void cup_aot_06004441(unsigned char *self,float alpha) {
    union { float f; uint32_t bits; } raw={.f=alpha};
    verify_awake_boundary(self,raw.bits);
}
#endif

int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    uint32_t generation=cup_rt_generation();
    if (!cup_original_scene_loader_materialize_structure(generation,owner_handles,LOADER_OWNER_COUNT,
                     component_handles,LOADER_COMP_COUNT)) return 2;
    CupSceneMembershipComponent table[LOADER_COMP_COUNT];
    for (uint32_t i=0;i<LOADER_COMP_COUNT;++i) {
        unsigned char *owner=owner_handles[loader_components[i].owner_index];
        table[i]=(CupSceneMembershipComponent){component_handles[i],cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM),0};
        if (!table[i].transform) return 3;
    }
    unsigned char *script=component_handles[LOADER_ROOT_SCRIPT];
    unsigned char *root=cup_u_get_transform(owner_handles[0],CUP_NATIVE_TRANSFORM);
    if (!cup_u_scene_membership_open(generation,0,0) ||
        !cup_u_scene_membership_admit(generation,root,table,LOADER_COMP_COUNT) ||
        !cup_u_publish_monobehaviour_provenance(script) ||
        !cup_u_set_monobehaviour_use_gui_layout(script,1u)) return 4;
#ifdef VERIFY_LINKED_ALPHA
    verified_icon=(unsigned char *)(uintptr_t)alpha_read_word(script+ALPHA_ICON_OFFSET);
    if (!cup_rt_matches_payload(verified_icon,ALPHA_IMAGE_TAG,ALPHA_IMAGE_SIZE)) return 6;
#ifdef VERIFY_LINKED_DIRTY
    unsigned char *icon_owner=0;
    uint32_t current=9,active=9;
    if (!cup_original_scene_loader_restore_behaviours(generation,owner_handles,LOADER_OWNER_COUNT,
              component_handles,LOADER_COMP_COUNT) ||
        !cup_u_read_current_behaviour_enabled(verified_icon,&current) ||
        !cup_u_read_component_gameobject(verified_icon,&icon_owner) ||
        !cup_u_read_transform_owner_active_in_hierarchy(cup_u_get_transform(icon_owner,CUP_NATIVE_TRANSFORM),
             CUP_NATIVE_TRANSFORM,&active)) return 7;
    if (verified_icon[DIRTY_IMAGE_FLAG]) return 8;
    expected_calls=current && active;
#endif
    /* Force a distinct alpha to exercise the genuine setter and its dirty edge. */
    alpha_write_word(verified_icon+ALPHA_COLOR_OFFSET+12,UINT32_C(0x3f800000));
#endif
    cup_aot_0600443c(script);
#ifdef VERIFY_LINKED_DIRTY
    if (calls!=expected_calls || verified_icon[DIRTY_IMAGE_FLAG]!=expected_calls ||
        alpha_read_word(verified_icon+ALPHA_COLOR_OFFSET+12)!=0u) return 9;
#else
    if (calls!=1) return 9;
#endif
    if (cup_aot_0600441a()!=script ||
        !cup_u_scene_membership_is_persistent(generation,owner_handles[0])) return 5;
    return 0;
}
""", compiler, extra_sources=("cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c",
                            "cuphead_managed_string.c","cuphead_unity_scene_view_state.c",
                            "cuphead_scene_membership.c"))
