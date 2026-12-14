#include "cuphead_opening_sample_routes.h"

int cup_opening_prepare_samples(const CupOpeningSampleOwner *owner,uint32_t pass,uint32_t epoch,
    const unsigned char *source,const unsigned char *material,CupOpeningPreparedSamples *out) {
    if (!owner || !owner->epoch || !owner->view || !source || !material || !out ||
        pass>=3 || !epoch || owner->epoch(owner->context)!=epoch) return 0;
    const CupOpeningSampleProgram *prog=&cup_original_opening_sample_programs[pass];
    if (!prog->sites || !prog->count || prog->count>CUP_OPENING_MAX_SITES) return 0;
    CupOpeningPreparedSamples draft={.count=prog->count,.epoch=epoch};
    for (uint32_t i=0;i<prog->count;i++) {
        const CupOpeningSampleRoute *r=&prog->sites[i];
        const unsigned char *texture=0;
        if (!r->resource) return 0;
        if (r->role==CUP_OPENING_SOURCE)
            texture=source;
        else if (r->role==CUP_OPENING_MATERIAL) {
            if (!owner->material_texture ||
                owner->material_texture(owner->context,material,r->resource,&texture)!=1 ||
                owner->epoch(owner->context)!=epoch) return 0;
        } else return 0;
        CupOpeningSampleSite *bound=&draft.sites[i];
        if (!texture ||
            owner->view(owner->context,pass,r,texture,&bound->view)!=1 ||
            owner->epoch(owner->context)!=epoch ||
            !bound->view.mips || !bound->view.count || bound->view.count>15) return 0;
        bound->texture=r->texture;
        bound->sampler=r->sampler;
    }
    *out=draft;
    return 1;
}
