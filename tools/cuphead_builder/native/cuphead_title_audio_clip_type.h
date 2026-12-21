#ifndef CUPHEAD_TITLE_AUDIO_CLIP_TYPE_H
#define CUPHEAD_TITLE_AUDIO_CLIP_TYPE_H
#include <stdint.h>
#define CUP_TITLE_AUDIO_CLIP_HANDLE UINT32_C(0x02ffffe6)
typedef struct {
    uint32_t game_element_ref,clip_definition,object_definition,serialized_class;
} CupTitleAudioClipType;
extern const CupTitleAudioClipType cup_original_title_audio_clip_type;
#endif
