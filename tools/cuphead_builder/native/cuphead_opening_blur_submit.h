#ifndef CUPHEAD_OPENING_BLUR_SUBMIT_H
#define CUPHEAD_OPENING_BLUR_SUBMIT_H
#include "cuphead_opening_blur_kernels.h"
#include "cuphead_opening_submit_cpu.h"

enum { CUP_OPENING_BLUR_TAPS=7, CUP_OPENING_BLUR_EXTERNAL=255 };
typedef struct {
    CupOpeningFragmentWord location;
    const char *buffer,*variable;
    uint32_t byte_offset;
    uint8_t parameter_lane; /* 0..3: original material vector; 255: builtin */
} CupOpeningBlurLane;
typedef struct {
    const uint8_t *vertex_sha256,*fragment_sha256;
    const CupOpeningBlurLane *vertex,*fragment;
    uint16_t vertex_count,fragment_count;
    CupOpeningSampleRoute source;
} CupOpeningBlurDrawBinding;
extern const CupOpeningBlurDrawBinding cup_original_opening_blur_draw_bindings[4];

typedef struct {
    uint32_t generation,epoch,frame,pass,temporary_lease;
    const unsigned char *camera_source,*temporary,*final_target,*material;
} CupOpeningBlurTicket;
typedef struct {
    CupOpeningCpuDraw draw;
    uint32_t parameter[4]; /* exact material vector at this original Blit */
} CupOpeningBlurDraw;

typedef struct {
    void *context;
    /* Attest the complete ticket and exact live target/temporary ownership.
     * Capture provides original IA, material state and private scratch.
     * Views remain immutable until this synchronous submission returns. */
    int (*active)(void *,const CupOpeningBlurTicket *);
    int (*capture)(void *,const CupOpeningBlurTicket *,CupOpeningBlurDraw *);
    int (*builtin)(void *,const CupOpeningBlurTicket *,uint32_t,const char *,const char *,uint32_t,uint32_t *);
    int (*source)(void *,const CupOpeningBlurTicket *,const CupOpeningSampleRoute *,const unsigned char *,CupOpeningSampler *);
    int (*admit)(void *,const CupOpeningBlurTicket *,const CupOpeningRasterSurface *);
    /* Stage scratch into the exact leased temporary (0) or destination
     * (1..3). This callback does not present, release, or advance the frame. */
    int (*stage)(void *,const CupOpeningBlurTicket *,const CupOpeningRasterSurface *);
    uint8_t busy;
    /* Optional exact pooled target ownership, independent of IA/Unity data. */
    void *target_context;
    int (*admit_source)(void *,const CupOpeningBlurTicket *,const CupOpeningSampler *);
    uint8_t complete_first_pass;
    /* The original managed sequence owns _Parameter. Valid only within
       its synchronous SetVector -> two Blits region. */
    const uint32_t *managed_parameter;
    /* SDK-owned same-wrapper sampling properties for the camera-source
       pass. GetTemporary has a distinct descriptor, never inherited. */
    const uint8_t *camera_filter;
    uint8_t camera_wrap_u,camera_wrap_v;
} CupOpeningBlurSubmit;

int cup_opening_blur_submit(CupOpeningBlurSubmit *,const CupOpeningBlurTicket *);
#endif
