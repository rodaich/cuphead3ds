#ifndef CUPHEAD_OPENING_FX_VIEWS_H
#define CUPHEAD_OPENING_FX_VIEWS_H
#include "cuphead_opening_submit_cpu.h"
#include "cuphead_start_fx_linear.h"

/* Aligned to the restricted CPU rasterizer: one original mip, linear
 * BC3_UNORM 2D view, decoded row orientation as sampled, and no anisotropy
 * or comparison sampling. Never infer any of these from serialized Unity
 * texture settings; the live renderer owner has to attest them. */
enum { CUP_OPENING_FX_BC3_UNORM_2D=1, CUP_OPENING_FX_NATIVE_ROWS=2,
       CUP_OPENING_FX_ORDINARY_FILTER=4, CUP_OPENING_FX_VIEW_PROOF=7 };
typedef struct {
    const CupOpeningSampleRoute *route;
    const unsigned char *texture;
    uint32_t first,count,width,height,proof;
    uint8_t wrap_u,wrap_v,min_filter,mag_filter,mip_filter;
    /* Optional exact stock/archive match for this live material route. */
    const CupStartFxMipProof *archive_mip;
} CupOpeningFxViewBinding;
typedef struct {
    void *context;
    int (*describe)(void *,const CupOpeningCpuTicket *,const CupOpeningSampleRoute *,
                    const unsigned char *,CupOpeningFxViewBinding *);
    CupStartFxPayload *payload;
    void *encoded,*rgba;
    uint32_t encoded_capacity,rgba_capacity;
    CupStartFxDrawPool pool;
    const CupOpeningCpuTicket *ticket_address;
    CupOpeningCpuTicket ticket;
    uint8_t busy,require_mip_proof;
} CupOpeningFxViews;

/* Use as the material half of the CPU view provider. Its owner must use the
 * camera source separately for CUP_OPENING_SOURCE. The entire adapter,
 * callbacks and buffers belong to a single owning render thread. */
/* Opt in before submitting any frames. Leaves the original camera/source,
 * numeric uniforms and actual material property resolver unchanged. */
int cup_opening_fx_views_attach(CupOpeningFxViews *,CupOpeningSubmitCpu *);
int cup_opening_fx_views_begin(void *,const CupOpeningCpuTicket *);
int cup_opening_fx_views_material(void *,const CupOpeningCpuTicket *,const CupOpeningSampleRoute *,
                                 const unsigned char *,CupOpeningSampler *);
int cup_opening_fx_views_end(void *,const CupOpeningCpuTicket *);
#endif
