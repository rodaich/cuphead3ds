#ifndef CUPHEAD_UNITY_SCENE_VIEW_STATE_H
#define CUPHEAD_UNITY_SCENE_VIEW_STATE_H
#include <stdint.h>

#define CUP_NATIVE_AUDIO_LISTENER UINT32_C(0x02fffff0)
#define CUP_NATIVE_CAMERA UINT32_C(0x02fffff1)
#define CUP_CAMERA_PAYLOAD_BYTES 28u
#define CUP_NATIVE_CANVAS UINT32_C(0x02ffffe9)
#define CUP_NATIVE_CANVAS_RENDERER UINT32_C(0x02ffffea)
#define CUP_NATIVE_CANVAS_GROUP UINT32_C(0x02ffffeb)
#define CUP_NATIVE_GUI_LAYER UINT32_C(0x02ffffec)
#define CUP_NATIVE_FLARE_LAYER UINT32_C(0x02ffffed)

typedef struct {
    uint32_t enabled,orthographic;
    uint32_t orthographic_size,fov,near_clip,far_clip,depth,culling_mask;
} CupCameraAuthoredState;

/* Authored component state storage only. Camera rendering, projection matrix,
 * render texture links and AudioListener spatial mixing are separate services. */
uint32_t cup_u_audio_listener_payload_bytes(void);
uint32_t cup_u_camera_payload_bytes(void);
int cup_u_publish_audio_listener_enabled(unsigned char *,uint32_t);
int cup_u_read_audio_listener_enabled(const unsigned char *,uint32_t *);
int cup_u_publish_camera_state(unsigned char *,const CupCameraAuthoredState *);
int cup_u_read_camera_state(const unsigned char *,CupCameraAuthoredState *);
/* Unity 2017 scene components; stores the exact authored flag without
 * approximating either legacy GUI dispatch or lens-flare rendering. */
uint32_t cup_u_legacy_view_layer_payload_bytes(void);
int cup_u_publish_legacy_view_layer(unsigned char *,uint32_t,uint32_t);
int cup_u_read_legacy_view_layer(const unsigned char *,uint32_t,uint32_t *);
/* Unity 2017 CanvasRenderer has only an authored owner PPtr. CanvasGroup
 * retains exact fields; interaction, hierarchy and draw still belong to UI. */
typedef struct {
    uint32_t enabled,alpha,interactable,blocks_raycasts,ignore_parent_groups;
} CupCanvasGroupAuthored;
#define CUP_CANVAS_RENDERER_PAYLOAD_BYTES 4u
#define CUP_CANVAS_GROUP_PAYLOAD_BYTES 8u
static inline int cup_u_encode_canvas_group(const CupCanvasGroupAuthored *input,uint32_t words[2])
{
    if (!input || !words || input->enabled>1u || input->interactable>1u ||
        input->blocks_raycasts>1u || input->ignore_parent_groups>1u ||
        (input->alpha&0x7f800000u)==0x7f800000u)
        return 0;
    words[0]=1u | input->enabled<<1 | input->interactable<<2 |
                  input->blocks_raycasts<<3 | input->ignore_parent_groups<<4;
    words[1]=input->alpha;
    return 1;
}
uint32_t cup_u_canvas_renderer_payload_bytes(void);
uint32_t cup_u_canvas_group_payload_bytes(void);
int cup_u_publish_canvas_group(unsigned char *,const CupCanvasGroupAuthored *);
int cup_u_read_canvas_group(const unsigned char *,CupCanvasGroupAuthored *);
/* Native ARM32 storage begins with a presence word and managed Camera ref,
 * followed by twelve source-ordered words (the fields after camera_index in
 * CupBootCanvasViewRow). A null Camera is returned as null, not inferred. */
#define CUP_CANVAS_WORD_COUNT 12u
#define CUP_CANVAS_PAYLOAD_BYTES ((2u+CUP_CANVAS_WORD_COUNT)*4u)
#define CUP_CANVAS_AUTHORED_MARKER UINT32_C(1)
uint32_t cup_u_canvas_payload_bytes(void);
int cup_u_read_canvas(const unsigned char *,uint32_t (*)[CUP_CANVAS_WORD_COUNT],
                      const unsigned char **camera);
#endif
