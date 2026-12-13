#ifndef CUPHEAD_TITLE_AUDIO_CLONE_H
#define CUPHEAD_TITLE_AUDIO_CLONE_H
#include "cuphead_scene_membership.h"
#include "cuphead_title_awake.h"

#define CUP_TITLE_AUDIO_MAX_COMPONENTS 48u

typedef struct {
    unsigned char *root_transform;
    CupSceneMembershipComponent rows[CUP_TITLE_AUDIO_MAX_COMPONENTS];
    uint32_t count;
} CupTitleAudioClone;

typedef struct {
    void *context;
    /* Exact original non-generic Resources.Load(string): return the actual
     * detached component, not a GameObject selected by a similar name. */
    int (*load)(void *,const unsigned char *key,unsigned char **);
    /* Restore the authenticated prefab's full hierarchy and state without
     * scene admission or lifecycle dispatch. The bridge does both below. */
    int (*instantiate)(void *,unsigned char *prototype,CupTitleAudioClone *);
} CupTitleAudioCloneServices;

typedef struct CupTitleAudioStart {
    const struct CupTitleAudioStart *owner;
    uint8_t finished;
} CupTitleAudioStart;

/* Private generated isolated StartScreen.Start resource branch. Execute after
 * OpticalSound and before the second settings call, not as an entire Start. */
int cup_aot_title_start_audio(CupTitleAudioStart *,const CupTitleAwake *,
                              const CupTitleAudioCloneServices *);

int cup_aot_title_audio_awake(unsigned char *self);
int cup_aot_title_audio_read_current(unsigned char **out);
#endif
