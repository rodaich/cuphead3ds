/* Standalone witness executable. No original game or scene data is required. */
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_prefab_materialize.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_physics_state.h"
#include "cuphead_unity_sprite_state.h"
#include "cuphead_unity_animator_state.h"
#include "cuphead_unity_scene_view_state.h"
#include "cuphead_unity_audio_source_state.h"
#ifdef CUP_PREFAB_ABI_HOST_REPORT
#include <stdio.h>
#endif

static _Alignas(8) unsigned char arena[1024];
static const uint16_t name[] = { 'a','b','i' };
static const uint32_t size_xy[] = { 0x3f800000u, 0x40000000u };

static CupPrefabOwnerSpec owners[] = {
    {0,UINT32_MAX,1,CUP_U_TRANSFORM_PLAIN,1,{{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}}},
    {0,0,1,CUP_U_TRANSFORM_RECT,1,{{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}}}
};
static CupPrefabComponentSpec components[] = {
    {0,CUP_NATIVE_TRANSFORM,0}, {0,CUP_NATIVE_BOX_COLLIDER_2D,0},
    {0,CUP_NATIVE_RIGIDBODY_2D,0}, {1,CUP_NATIVE_TRANSFORM,0},
    {1,CUP_NATIVE_SPRITE_RENDERER,0}, {1,CUP_NATIVE_ANIMATOR,0},
    {1,CUP_NATIVE_AUDIO_LISTENER,0},{1,CUP_NATIVE_CAMERA,0},{1,CUP_NATIVE_AUDIO_SOURCE,0},
    {1,CUP_NATIVE_GUI_LAYER,0},{1,CUP_NATIVE_FLARE_LAYER,0},
    {1,CUP_NATIVE_CANVAS_RENDERER,0},{1,CUP_NATIVE_CANVAS_GROUP,0},{1,CUP_NATIVE_CANVAS,0}
};

static CupBootCanvasViewRow canvas={13,4,1,0,1,0,1,2,0xffffffffu,
                                    0xfffffffdu,0xffff8000u,0xffffff80u,0x80000000u,0x3f000000u};

int main(void)
{
    static unsigned char *owner_row[2], *component_row[14];
    uint32_t sizes[14], check, sprite_bytes, animator_bytes;
    if (!cup_rt_bind_arena(arena,sizeof(arena)))
        return 1;
    unsigned char *label = cup_rt_intern_string(name,3);
    unsigned char *owner = cup_u_create_named_gameobject(label);
    if (!owner)
        return 2;
    unsigned char *transform = cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM);
    unsigned char *box = cup_u_add_box_collider_2d(owner);
    unsigned char *body = cup_u_add_rigidbody_2d(owner);
    if (!cup_rt_read_payload_size(owner,CUP_NATIVE_GAMEOBJECT,&sizes[0])
        || !cup_rt_read_payload_size(transform,CUP_NATIVE_TRANSFORM,&sizes[1])
        || !cup_rt_read_payload_size(box,CUP_NATIVE_BOX_COLLIDER_2D,&sizes[2])
        || !cup_rt_read_payload_size(body,CUP_NATIVE_RIGIDBODY_2D,&sizes[3]))
        return 3;

    owners[0].payload_bytes = owners[1].payload_bytes = sizes[0];
    components[0].payload_bytes = components[3].payload_bytes = sizes[1];
    components[1].payload_bytes = sizes[2];
    components[2].payload_bytes = sizes[3];
    sizes[4] = components[4].payload_bytes = cup_u_sprite_renderer_payload_bytes();

    sizes[5] = components[5].payload_bytes = cup_u_animator_payload_bytes();

    sizes[6] = components[6].payload_bytes = cup_u_audio_listener_payload_bytes();
    sizes[7] = components[7].payload_bytes = cup_u_camera_payload_bytes();
    sizes[8] = components[8].payload_bytes = cup_u_audio_source_scalar_payload_bytes();
    sizes[9] = components[9].payload_bytes = cup_u_legacy_view_layer_payload_bytes();
    sizes[10] = components[10].payload_bytes = cup_u_legacy_view_layer_payload_bytes();

    sizes[11]=components[11].payload_bytes=cup_u_canvas_renderer_payload_bytes();
    sizes[12]=components[12].payload_bytes=cup_u_canvas_group_payload_bytes();

    sizes[13]=components[13].payload_bytes=cup_u_canvas_payload_bytes();
    const uint32_t generation=cup_rt_generation();
    /* Wrong clone target rolls back, including outputs and the registered owner. */
    if (cup_u_materialize_scene_forest_with_canvas(generation,owners,2,components,14,1,
        0,0,0,0,0,0,0,0,0,&canvas,1,owner_row,component_row) || owner_row[0] || component_row[13])
        return 19;
    canvas.camera_index=UINTPTR_MAX==UINT32_MAX ? 7u : UINT32_MAX;
    if (!cup_u_materialize_scene_forest_with_canvas(generation,owners,2,components,14,1,
        0,0,0,0,0,0,0,0,0,&canvas,1,owner_row,component_row)
        || !cup_u_transform_is_plain(component_row[0])
        || cup_u_transform_is_plain(component_row[3])
        || cup_u_get_transform(owner_row[1],CUP_NATIVE_TRANSFORM)!=component_row[3]
        || !cup_rt_read_payload_size(component_row[3],CUP_NATIVE_TRANSFORM,&check) || check!=sizes[1]
        || !cup_u_set_box_collider_size(component_row[1],size_xy)
        || !cup_u_set_box_collider_trigger(component_row[1],0)
        || !cup_u_set_rigidbody_gravity_scale(component_row[2],0x3f800000u)
        || !cup_u_set_rigidbody_drag(component_row[2],0)
        || !cup_u_set_rigidbody_angular_drag(component_row[2],0)
        || !cup_u_set_rigidbody_kinematic(component_row[2],0))
        return 4;

    CupBoxCollider2DState box_state;
    CupRigidbody2DState body_state;
    if (!cup_u_read_box_collider_state(component_row[1],&box_state)
        || box_state.size_xy[0]!=size_xy[0] || box_state.size_xy[1]!=size_xy[1] || box_state.is_trigger
        || !cup_u_read_rigidbody_state(component_row[2],&body_state)
        || body_state.gravity_scale!=0x3f800000u || body_state.is_kinematic)
        return 5;
    unsigned char *sprite = component_row[4], *owner_of_sprite = 0;
    unsigned char *wrong_abi = cup_rt_new(CUP_NATIVE_SPRITE_RENDERER, sizes[4]+4);
    if (!wrong_abi || !cup_u_register(wrong_abi, owner_row[1]))
        return 7;
    static CupSpriteRendererAppearance authored = {1,1,0,0,0xbcb9dd43u,0xfffffffeu,
                                                   {0x80000000u,0x3f800000u,0x40800000u,0x3f000000u}};
    CupSpriteRendererAppearance readback;
    readback.sorting_layer_id = 42;
    if (!cup_rt_read_payload_size(sprite,CUP_NATIVE_SPRITE_RENDERER,&sprite_bytes)
        || sprite_bytes!=sizes[4] || !cup_u_read_component_gameobject(sprite,&owner_of_sprite)
        || owner_of_sprite!=owner_row[1] || cup_u_read_sprite_renderer_appearance(sprite,&readback)
        || readback.sorting_layer_id!=42 || cup_u_publish_sprite_renderer_appearance(component_row[3],&authored)
        || cup_u_publish_sprite_renderer_appearance(wrong_abi,&authored)
        || !cup_u_publish_sprite_renderer_appearance(sprite,&authored))
        return 7;
    authored.draw_mode = 1;
    if (cup_u_publish_sprite_renderer_appearance(sprite,&authored))
        return 8;
    authored.draw_mode = 0;
    authored.rgba[0] = 0x7fc00000u;
    if (cup_u_publish_sprite_renderer_appearance(sprite,&authored)
        || !cup_u_read_sprite_renderer_appearance(sprite,&readback)
        || readback.enabled!=1 || readback.flip_x!=1 || readback.flip_y || readback.draw_mode
        || readback.sorting_layer_id!=authored.sorting_layer_id
        || readback.sorting_order_bits!=authored.sorting_order_bits || readback.rgba[0]!=0x80000000u
        || readback.rgba[1]!=authored.rgba[1] || readback.rgba[2]!=authored.rgba[2]
        || readback.rgba[3]!=authored.rgba[3] || !cup_u_finalize_destroy(sprite)
        || cup_u_read_sprite_renderer_appearance(sprite,&readback)
        || cup_u_publish_sprite_renderer_appearance(sprite,&authored))
        return 9;
    unsigned char *animator = component_row[5], *animator_owner = 0;
    CupAnimatorSettings animator_in = {0,1,0,1,1,0x80000000u,2u};
    CupAnimatorSettings animator_out;
    animator_out.update_mode_bits = 23;
    if (!cup_rt_read_payload_size(animator,CUP_NATIVE_ANIMATOR,&animator_bytes)
        || animator_bytes!=sizes[5] || !cup_u_read_component_gameobject(animator,&animator_owner)
        || animator_owner!=owner_row[1] || cup_u_read_animator_settings(animator,&animator_out)
        || animator_out.update_mode_bits!=23 || cup_u_publish_animator_settings(component_row[3],&animator_in)
        || !cup_u_publish_animator_settings(animator,&animator_in))
        return 10;
    animator_in.enabled = 2;
    animator_in.update_mode_bits = 3;
    if (cup_u_publish_animator_settings(animator,&animator_in)
        || !cup_u_read_animator_settings(animator,&animator_out)
        || animator_out.enabled || animator_out.apply_root_motion!=1 || animator_out.linear_velocity_blending
        || animator_out.has_transform_hierarchy!=1 || animator_out.allow_constant_clip_sampling!=1
        || animator_out.culling_mode_bits!=0x80000000u || animator_out.update_mode_bits!=2u)
        return 11;
    animator_in.enabled = 1;
    uint32_t listener_value=31, listener_bytes, camera_bytes;
    unsigned char *listener=component_row[6], *camera=component_row[7], *view_owner=0;
    CupCameraAuthoredState camera_in={1,1,0x80000000u,0x42700000u,0x3f800000u,0x447a0000u,0u,0x80000001u};
    CupCameraAuthoredState camera_out;
    camera_out.enabled=31;
    if (!cup_rt_read_payload_size(listener,CUP_NATIVE_AUDIO_LISTENER,&listener_bytes) ||
        !cup_rt_read_payload_size(camera,CUP_NATIVE_CAMERA,&camera_bytes) ||
        listener_bytes!=sizes[6] || camera_bytes!=sizes[7] ||
        !cup_u_read_component_gameobject(camera,&view_owner) || view_owner!=owner_row[1] ||
        !cup_u_read_component_gameobject(listener,&view_owner) || view_owner!=owner_row[1] ||
        cup_u_read_audio_listener_enabled(listener,&listener_value) || listener_value!=31 ||
        cup_u_read_camera_state(camera,&camera_out) || camera_out.enabled!=31 ||
        cup_u_publish_audio_listener_enabled(camera,0) || cup_u_publish_camera_state(listener,&camera_in) ||
        cup_u_publish_audio_listener_enabled(listener,2) ||
        !cup_u_publish_audio_listener_enabled(listener,0) ||
        !cup_u_read_audio_listener_enabled(listener,&listener_value) || listener_value!=0 ||
        !cup_u_publish_camera_state(camera,&camera_in) ||
        !cup_u_read_camera_state(camera,&camera_out) ||
        camera_out.enabled!=1 || camera_out.orthographic!=1 || camera_out.orthographic_size!=0x80000000u ||
        camera_out.fov!=camera_in.fov || camera_out.near_clip!=camera_in.near_clip ||
        camera_out.far_clip!=camera_in.far_clip || camera_out.depth!=camera_in.depth ||
        camera_out.culling_mask!=0x80000001u)
        return 13;
    uint32_t canvas_size,canvas_words[CUP_CANVAS_WORD_COUNT];
    const unsigned char *canvas_camera=0;
    if (!cup_rt_read_payload_size(component_row[13],CUP_NATIVE_CANVAS,&canvas_size) ||
        canvas_size!=sizes[13] || !cup_u_read_canvas(component_row[13],&canvas_words,&canvas_camera) ||
        canvas_camera!=(canvas.camera_index==UINT32_MAX ? 0 : component_row[7]) ||
        canvas_words[0]!=1u || canvas_words[1]!=0u || canvas_words[8]!=0xffff8000u ||
        canvas_words[9]!=0xffffff80u || canvas_words[10]!=0x80000000u || canvas_words[11]!=0x3f000000u)
        return 20;
    camera_in.depth=0x7f800000u;
    if (cup_u_publish_camera_state(camera,&camera_in) || !cup_u_read_camera_state(camera,&camera_out) ||
        camera_out.depth!=0u || !cup_u_finalize_destroy(camera) ||
        cup_u_read_camera_state(camera,&camera_out) || cup_u_publish_camera_state(camera,&camera_in) ||
        (canvas.camera_index!=UINT32_MAX && cup_u_read_canvas(component_row[13],&canvas_words,&canvas_camera)))
        return 14;
    uint32_t audio_bytes;
    unsigned char *audio=component_row[8], *audio_owner=0;
    static const CupAudioSourceAuthoredScalars audio_in={1u,17u,0u,0x3f800000u,0x3f800000u,0u,0u,0u,0u};
    CupAudioSourceAuthoredScalars audio_out;
    if (!cup_rt_read_payload_size(audio,CUP_NATIVE_AUDIO_SOURCE,&audio_bytes) ||
        audio_bytes!=sizes[8] || !cup_u_read_component_gameobject(audio,&audio_owner) ||
        audio_owner!=owner_row[1] || cup_u_read_audio_source_scalars(audio,&audio_out) ||
        !cup_u_publish_audio_source_scalars(audio,&audio_in) ||
        !cup_u_read_audio_source_scalars(audio,&audio_out) || audio_out.volume!=audio_in.volume ||
        audio_out.priority!=audio_in.priority || !cup_u_finalize_destroy(audio) ||
        cup_u_read_audio_source_scalars(audio,&audio_out))
        return 15;
    uint32_t gui_size,flare_size,flag=2;
    if (!cup_rt_read_payload_size(component_row[9],CUP_NATIVE_GUI_LAYER,&gui_size) ||
        !cup_rt_read_payload_size(component_row[10],CUP_NATIVE_FLARE_LAYER,&flare_size) ||
        gui_size!=sizes[9] || flare_size!=sizes[10] ||
        cup_u_read_legacy_view_layer(component_row[9],CUP_NATIVE_GUI_LAYER,&flag) || flag!=2u ||
        cup_u_publish_legacy_view_layer(component_row[9],CUP_NATIVE_FLARE_LAYER,1u) ||
        !cup_u_publish_legacy_view_layer(component_row[9],CUP_NATIVE_GUI_LAYER,1u) ||
        !cup_u_publish_legacy_view_layer(component_row[10],CUP_NATIVE_FLARE_LAYER,0u) ||
        !cup_u_read_legacy_view_layer(component_row[9],CUP_NATIVE_GUI_LAYER,&flag) || flag!=1u ||
        !cup_u_read_legacy_view_layer(component_row[10],CUP_NATIVE_FLARE_LAYER,&flag) || flag!=0u)
        return 16;
    uint32_t renderer_size,group_size;
    unsigned char *ui_owner=0;
    CupCanvasGroupAuthored group_in={1u,0x80000000u,1u,0u,1u},group_out={0};
    if (!cup_rt_read_payload_size(component_row[11],CUP_NATIVE_CANVAS_RENDERER,&renderer_size) ||
        !cup_rt_read_payload_size(component_row[12],CUP_NATIVE_CANVAS_GROUP,&group_size) ||
        !cup_u_read_component_gameobject(component_row[11],&ui_owner) || ui_owner!=owner_row[1] ||
        renderer_size!=sizes[11] || group_size!=sizes[12] ||
        cup_u_read_canvas_group(component_row[12],&group_out) ||
        cup_u_publish_canvas_group(component_row[11],&group_in) ||
        !cup_u_publish_canvas_group(component_row[12],&group_in) ||
        !cup_u_read_canvas_group(component_row[12],&group_out) || group_out.alpha!=0x80000000u ||
        group_out.enabled!=1u || group_out.interactable!=1u || group_out.blocks_raycasts ||
        group_out.ignore_parent_groups!=1u)
        return 17;
    group_in.alpha=0x7fc00000u;
    if (cup_u_publish_canvas_group(component_row[12],&group_in) ||
        !cup_u_read_canvas_group(component_row[12],&group_out) || group_out.alpha!=0x80000000u)
        return 18;
    if (!cup_u_finalize_destroy(animator) || cup_u_read_animator_settings(animator,&animator_out)
        || cup_u_publish_animator_settings(animator,&animator_in)
        || !cup_rt_bind_arena(arena,sizeof(arena)) || cup_u_read_animator_settings(animator,&animator_out)
        || cup_u_read_sprite_renderer_appearance(wrong_abi,&readback)
        || cup_u_read_audio_listener_enabled(listener,&listener_value)
        || cup_u_read_canvas(component_row[13],&canvas_words,&canvas_camera))
        return 12;
#ifdef CUP_PREFAB_ABI_HOST_REPORT
    printf("GameObject %08x %u\nTransform %08x %u\nRectTransform %08x %u\n"
           "BoxCollider2D %08x %u\nRigidbody2D %08x %u\nSpriteRenderer %08x %u\nAnimator %08x %u\nAudioListener %08x %u\nCamera %08x %u\nAudioSource %08x %u\n"
           "GUILayer %08x %u\nFlareLayer %08x %u\nCanvasRenderer %08x %u\nCanvasGroup %08x %u\nCanvas %08x %u\n",
           (unsigned)CUP_NATIVE_GAMEOBJECT,(unsigned)sizes[0],
           (unsigned)CUP_NATIVE_TRANSFORM,(unsigned)sizes[1],
           (unsigned)CUP_NATIVE_TRANSFORM,(unsigned)check,
           (unsigned)CUP_NATIVE_BOX_COLLIDER_2D,(unsigned)sizes[2],
           (unsigned)CUP_NATIVE_RIGIDBODY_2D,(unsigned)sizes[3],
           (unsigned)CUP_NATIVE_SPRITE_RENDERER,(unsigned)sprite_bytes,
           (unsigned)CUP_NATIVE_ANIMATOR,(unsigned)animator_bytes,
           (unsigned)CUP_NATIVE_AUDIO_LISTENER,(unsigned)listener_bytes,
           (unsigned)CUP_NATIVE_CAMERA,(unsigned)camera_bytes,
           (unsigned)CUP_NATIVE_AUDIO_SOURCE,(unsigned)audio_bytes,
           (unsigned)CUP_NATIVE_GUI_LAYER,(unsigned)gui_size,
           (unsigned)CUP_NATIVE_FLARE_LAYER,(unsigned)flare_size,
           (unsigned)CUP_NATIVE_CANVAS_RENDERER,(unsigned)renderer_size,
           (unsigned)CUP_NATIVE_CANVAS_GROUP,(unsigned)group_size,
           (unsigned)CUP_NATIVE_CANVAS,(unsigned)canvas_size);
#else
    /* Host witness is used to produce sizes. This ARM target guards parity. */
    if (sizes[0]!=4 || sizes[1]!=4 || sizes[2]!=28 || sizes[3]!=20 || sprite_bytes!=28 || animator_bytes!=12 || listener_bytes!=4 || camera_bytes!=28 || audio_bytes!=36 || gui_size!=4 || flare_size!=4 || renderer_size!=4 || group_size!=8 || canvas_size!=56)
        return 6;
#endif
    return 0;
}
