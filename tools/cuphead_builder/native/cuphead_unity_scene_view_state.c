#include "cuphead_unity_scene_view_state.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

typedef struct { uint32_t flags; } AudioListenerStorage;
typedef struct { uint32_t flags,settings[6]; } CameraStorage;
_Static_assert(sizeof(AudioListenerStorage)==4u,"AudioListener wrapper width");
_Static_assert(sizeof(CameraStorage)==CUP_CAMERA_PAYLOAD_BYTES,"Camera wrapper width");

uint32_t cup_u_audio_listener_payload_bytes(void) { return sizeof(AudioListenerStorage); }
uint32_t cup_u_camera_payload_bytes(void) { return sizeof(CameraStorage); }

static int verified(const unsigned char *p,uint32_t tag,uint32_t width)
{
    return cup_rt_matches_payload(p,tag,width) && cup_u_is_registered_component(p,tag);
}

static uint32_t read_word(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}

static void write_word(unsigned char *p,uint32_t v)
{
    for (unsigned i=0;i<4;i++) p[i]=(unsigned char)(v>>(i*8));
}

int cup_u_publish_audio_listener_enabled(unsigned char *listener,uint32_t enabled)
{
    if (enabled>1u || !verified(listener,CUP_NATIVE_AUDIO_LISTENER,sizeof(AudioListenerStorage)))
        return 0;
    write_word(listener,1u|(enabled<<1));
    return 1;
}

int cup_u_read_audio_listener_enabled(const unsigned char *listener,uint32_t *enabled)
{
    if (!enabled || !verified(listener,CUP_NATIVE_AUDIO_LISTENER,sizeof(AudioListenerStorage)))
        return 0;
    const uint32_t flags=read_word(listener);
    if (flags!=1u && flags!=3u)
        return 0;
    *enabled=flags>>1;
    return 1;
}

static int finite_word(uint32_t word) { return (word&0x7f800000u)!=0x7f800000u; }

int cup_u_publish_camera_state(unsigned char *camera,const CupCameraAuthoredState *state)
{
    if (!state || !verified(camera,CUP_NATIVE_CAMERA,sizeof(CameraStorage)) ||
        state->enabled>1u || state->orthographic>1u || !finite_word(state->orthographic_size) ||
        !finite_word(state->fov) || !finite_word(state->near_clip) || !finite_word(state->far_clip) ||
        !finite_word(state->depth))
        return 0;
    write_word(camera+4,state->orthographic_size);
    write_word(camera+8,state->fov);
    write_word(camera+12,state->near_clip);
    write_word(camera+16,state->far_clip);
    write_word(camera+20,state->depth);
    write_word(camera+24,state->culling_mask);
    write_word(camera,1u|(state->enabled<<1)|(state->orthographic<<2));
    return 1;
}

int cup_u_read_camera_state(const unsigned char *camera,CupCameraAuthoredState *state)
{
    if (!state || !verified(camera,CUP_NATIVE_CAMERA,sizeof(CameraStorage)))
        return 0;
    const uint32_t flags=read_word(camera);
    if (!(flags&1u) || (flags&~7u))
        return 0;
    const uint32_t size=read_word(camera+4), fov=read_word(camera+8), near_clip=read_word(camera+12),
        far_clip=read_word(camera+16), depth=read_word(camera+20);
    if (!finite_word(size)||!finite_word(fov)||!finite_word(near_clip)||!finite_word(far_clip)||!finite_word(depth))
        return 0;
    *state=(CupCameraAuthoredState){(flags>>1)&1u,(flags>>2)&1u,size,fov,near_clip,far_clip,depth,read_word(camera+24)};
    return 1;
}

uint32_t cup_u_legacy_view_layer_payload_bytes(void) { return 4u; }

static int legacy_view(const unsigned char *layer,uint32_t kind)
{
    return (kind==CUP_NATIVE_GUI_LAYER || kind==CUP_NATIVE_FLARE_LAYER) &&
           verified(layer,kind,cup_u_legacy_view_layer_payload_bytes());
}

int cup_u_publish_legacy_view_layer(unsigned char *layer,uint32_t kind,uint32_t enabled)
{
    if (!legacy_view(layer,kind) || enabled>1u) return 0;
    write_word(layer,1u|(enabled<<1));
    return 1;
}

int cup_u_read_legacy_view_layer(const unsigned char *layer,uint32_t kind,uint32_t *enabled)
{
    if (!enabled || !legacy_view(layer,kind)) return 0;
    const uint32_t flags=read_word(layer);
    if (flags!=1u && flags!=3u) return 0;
    *enabled=flags>>1;
    return 1;
}

uint32_t cup_u_canvas_renderer_payload_bytes(void) { return 4u; }
uint32_t cup_u_canvas_group_payload_bytes(void) { return 8u; }

int cup_u_publish_canvas_group(unsigned char *obj,const CupCanvasGroupAuthored *input)
{
    if (!input || !verified(obj,CUP_NATIVE_CANVAS_GROUP,cup_u_canvas_group_payload_bytes()) ||
        input->enabled>1u || !finite_word(input->alpha) || input->interactable>1u ||
        input->blocks_raycasts>1u || input->ignore_parent_groups>1u) return 0;
    write_word(obj,1u | input->enabled<<1 | input->interactable<<2 |
                    input->blocks_raycasts<<3 | input->ignore_parent_groups<<4);
    write_word(obj+4,input->alpha);
    return 1;
}

int cup_u_read_canvas_group(const unsigned char *obj,CupCanvasGroupAuthored *out)
{
    if (!out || !verified(obj,CUP_NATIVE_CANVAS_GROUP,cup_u_canvas_group_payload_bytes())) return 0;
    const uint32_t flags=read_word(obj),alpha=read_word(obj+4);
    if (!(flags&1u) || (flags>>5)!=0 || !finite_word(alpha)) return 0;
    *out=(CupCanvasGroupAuthored){(flags>>1)&1u,alpha,(flags>>2)&1u,(flags>>3)&1u,(flags>>4)&1u};
    return 1;
}

uint32_t cup_u_canvas_payload_bytes(void) { return CUP_CANVAS_PAYLOAD_BYTES; }

int cup_u_read_canvas(const unsigned char *obj,uint32_t (*out)[CUP_CANVAS_WORD_COUNT],
                      const unsigned char **camera)
{
    if (!out || !camera || !verified(obj,CUP_NATIVE_CANVAS,CUP_CANVAS_PAYLOAD_BYTES) ||
        read_word(obj)!=CUP_CANVAS_AUTHORED_MARKER)
        return 0;
    const unsigned char *resolved=(const unsigned char *)(uintptr_t)read_word(obj+4u);
    if (resolved && !verified(resolved,CUP_NATIVE_CAMERA,sizeof(CameraStorage)))
        return 0;
    for (unsigned i=0;i<CUP_CANVAS_WORD_COUNT;++i)
        (*out)[i]=read_word(obj+8u+4u*i);
    *camera=resolved;
    return 1;
}
