#ifndef CUPHEAD_OPENING_SAMPLE_ROUTES_H
#define CUPHEAD_OPENING_SAMPLE_ROUTES_H
#include "cuphead_opening_sampler.h"

enum { CUP_OPENING_SOURCE=1, CUP_OPENING_MATERIAL=2, CUP_OPENING_MAX_SITES=32 };
typedef struct {
    const char *resource;
    uint16_t texture,sampler;
    uint8_t role;
} CupOpeningSampleRoute;
typedef struct {
    const CupOpeningSampleRoute *sites;
    uint32_t count;
} CupOpeningSampleProgram;
extern const CupOpeningSampleProgram cup_original_opening_sample_programs[3];

typedef struct {
    void *context;
    uint32_t (*epoch)(void *);
    /* Exact property lookup on the active material, including the stock value
     * retained from an earlier frame when original SetTexture is not called. */
    int (*material_texture)(void *,const unsigned char *material,const char *property,
                            const unsigned char **texture);
    /* Return the resolved immutable color view and actual bound sampler; owner
     * must keep the views alive for this draw. Unknown view/filter must fail. */
    int (*view)(void *,uint32_t pass,const CupOpeningSampleRoute *,
                const unsigned char *texture,CupOpeningSampler *view);
} CupOpeningSampleOwner;
typedef struct {
    CupOpeningSampleSite sites[CUP_OPENING_MAX_SITES];
    uint32_t count,epoch;
} CupOpeningPreparedSamples;

int cup_opening_prepare_samples(const CupOpeningSampleOwner *,uint32_t pass,uint32_t epoch,
    const unsigned char *source,const unsigned char *material,CupOpeningPreparedSamples *out);
#endif
