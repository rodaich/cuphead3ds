#ifndef CUPHEAD_OPENING_SUBMIT_CPU_H
#define CUPHEAD_OPENING_SUBMIT_CPU_H
#include "cuphead_opening_quad_vertices.h"
#include "cuphead_opening_render_draw.h"

enum {
    CUP_OPENING_CPU_FULLSCREEN=1u,
    CUP_OPENING_CPU_LINEAR_RGBA8=2u,
    CUP_OPENING_CPU_NO_OUTPUT_TESTS=4u, /* no blend/depth/stencil/culling/MSAA/discard */
    CUP_OPENING_CPU_CENTER_INTERPOLATION=8u,
    CUP_OPENING_CPU_STATE=15u,
    CUP_OPENING_CPU_MASKED_COLOR=16u
};
typedef struct {
    uint32_t generation,epoch,frame,pass;
    const unsigned char *source,*destination,*material;
} CupOpeningCpuTicket;
typedef struct {
    CupOpeningBlitTopology ia;
    CupOpeningRasterSurface scratch;
    uint32_t proof;
    /* Required only with MASKED_COLOR. Capture proves this prior is the same
       destination at this ticket, before the current original draw. */
    uint32_t write_mask;
    CupOpeningRasterPrior prior;
} CupOpeningCpuDraw;
typedef struct {
    void *context;
    uint32_t frame;
    /* These services are synchronous and belong to the same owning render
       thread. Capture must return exact packed original IA
       and prove target state. No synthesized matrix, pixels or material values. */
    int (*active)(void *,const CupOpeningCpuTicket *);
    int (*capture)(void *,const CupOpeningCpuTicket *,const CupOpeningMaterial *,
                   CupOpeningCpuDraw *);
    /* Read real same-draw built-ins in the requested shader stage; no
       substitute values for live words. Vertex and pixel scopes differ. */
    int (*builtin)(void *,const CupOpeningCpuTicket *,unsigned pixel_stage,
                   const char *buffer,const char *variable,uint32_t offset,uint32_t *);
    int (*material_texture)(void *,const CupOpeningCpuTicket *,const char *,
                            const unsigned char **);
    int (*view)(void *,const CupOpeningCpuTicket *,const CupOpeningSampleRoute *,
                const unsigned char *,CupOpeningSampler *);
    /* Scratch is initially invisible and retained by caller. Publish copies or
       transfers only the completed result; refusal must leave target untouched. */
    int (*publish)(void *,const CupOpeningCpuTicket *,const CupOpeningRasterSurface *);
    uint8_t busy;
    /* Optional paired, synchronous sample-buffer scope. Begin is called
       after the draw state is verified; return 1 only when the scope is open.
       End runs once after every successful begin, even after draw invalidation
       or failure, and must release sample buffers without touching the output.
       A refused end prevents publication. The capture's destination scratch
       and any prior color storage must outlive this separate scope. */
    int (*begin_samples)(void *,const CupOpeningCpuTicket *);
    int (*end_samples)(void *,const CupOpeningCpuTicket *);
    /* A dedicated material adapter may own the optional sample scope.
       The original source uses its dedicated source_view if configured,
       otherwise view(context,...). A refused dedicated view never falls
       back to the generic callback. */
    void *sample_context;
    int (*material_view)(void *,const CupOpeningCpuTicket *,const CupOpeningSampleRoute *,
                         const unsigned char *,CupOpeningSampler *);
    void *source_context;
    int (*source_view)(void *,const CupOpeningCpuTicket *,const CupOpeningSampleRoute *,
                       const unsigned char *,CupOpeningSampler *);
    const CupOpeningCpuTicket *current; /* owned by the synchronous submit */
    void *publish_context; /* optional dedicated destination owner */
    /* Optional exact storage policy. Runs before any raster write and again
       before publication. Does not publish or modify the surface. */
    int (*admit_output)(void *,const CupOpeningCpuTicket *,const CupOpeningRasterSurface *);
    void *output_context;
} CupOpeningSubmitCpu;

/* Valid only for the exact outstanding ticket in this owner and generation.
   Returned bytes describe the compiled fragment program, never a mip rule. */
const uint8_t *cup_opening_submit_cpu_fragment_sha256(const CupOpeningSubmitCpu *,const CupOpeningCpuTicket *);

/* Synchronous CupOpeningRenderBlit adapter for a restricted stock CPU Blit.
   Does not handle the separate original plain Blit (no material) branch. */
int cup_opening_submit_cpu(void *,uint32_t,uint32_t,unsigned char *,unsigned char *,
                           unsigned char *,uint32_t,const CupOpeningMaterial *);
#endif
