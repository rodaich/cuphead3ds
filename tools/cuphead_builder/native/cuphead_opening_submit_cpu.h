#ifndef CUPHEAD_OPENING_SUBMIT_CPU_H
#define CUPHEAD_OPENING_SUBMIT_CPU_H
#include "cuphead_opening_quad_vertices.h"
#include "cuphead_opening_render_draw.h"

enum {
    CUP_OPENING_CPU_FULLSCREEN=1u,
    CUP_OPENING_CPU_LINEAR_RGBA8=2u,
    CUP_OPENING_CPU_NO_OUTPUT_TESTS=4u, /* no blend/depth/stencil/culling/MSAA/discard */
    CUP_OPENING_CPU_CENTER_INTERPOLATION=8u,
    CUP_OPENING_CPU_STATE=15u
};
typedef struct {
    uint32_t generation,epoch,frame,pass;
    const unsigned char *source,*destination,*material;
} CupOpeningCpuTicket;
typedef struct {
    CupOpeningBlitVertexInputs vertices;
    const uint32_t *fragment_constants;
    CupOpeningRasterSurface scratch;
    uint32_t fragment_count,proof;
    uint8_t diagonal;
} CupOpeningCpuDraw;
typedef struct {
    void *context;
    uint32_t frame;
    /* These services are synchronous and belong to the same owning render
       thread. Capture must return exact packed original IA/same-draw constants
       and prove target state. No synthesized matrix, pixels or material values. */
    int (*active)(void *,const CupOpeningCpuTicket *);
    int (*capture)(void *,const CupOpeningCpuTicket *,const CupOpeningMaterial *,
                   CupOpeningCpuDraw *);
    int (*material_texture)(void *,const CupOpeningCpuTicket *,const char *,
                            const unsigned char **);
    int (*view)(void *,const CupOpeningCpuTicket *,const CupOpeningSampleRoute *,
                const unsigned char *,CupOpeningSampler *);
    /* Scratch is initially invisible and retained by caller. Publish copies or
       transfers only the completed result; refusal must leave target untouched. */
    int (*publish)(void *,const CupOpeningCpuTicket *,const CupOpeningRasterSurface *);
    uint8_t busy;
} CupOpeningSubmitCpu;

/* Synchronous CupOpeningRenderBlit adapter for a restricted stock CPU Blit.
   Does not handle the separate original plain Blit (no material) branch. */
int cup_opening_submit_cpu(void *,uint32_t,uint32_t,unsigned char *,unsigned char *,
                           unsigned char *,uint32_t,const CupOpeningMaterial *);
#endif
