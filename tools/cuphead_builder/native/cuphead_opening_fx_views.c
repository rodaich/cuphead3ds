#include "cuphead_opening_fx_views.h"
#include "cuphead_object_arena.h"

static int exact(const CupOpeningFxViews *v,const CupOpeningCpuTicket *t)
{
    return v && t && v->ticket_address==t && !v->busy &&
        v->ticket.generation==t->generation && v->ticket.frame==t->frame &&
        v->ticket.epoch==t->epoch && v->ticket.pass==t->pass &&
        v->ticket.source==t->source && v->ticket.destination==t->destination &&
        v->ticket.material==t->material;
}
static int wrap(uint8_t x)
{
    return x==CUP_OPENING_WRAP || x==CUP_OPENING_MIRROR || x==CUP_OPENING_CLAMP ||
           x==CUP_OPENING_MIRROR_ONCE;
}
static int filter(uint8_t x) { return x==CUP_OPENING_POINT || x==CUP_OPENING_LINEAR; }

static int resource_equal(const char *a,const char *b)
{
    if (!a || !b) return 0;
    for (uint32_t i=0;i<=128u;++i) {
        if (a[i]!=b[i]) return 0;
        if (!a[i]) return i!=0;
    }
    return 0;
}

static int known_site(const CupOpeningCpuTicket *t,const CupOpeningSampleRoute *route)
{
    if (!t || t->pass>=3u || !route) return 0;
    const CupOpeningSampleProgram *p=&cup_original_opening_sample_programs[t->pass];
    if (!p->sites || !p->count || p->count>CUP_OPENING_MAX_SITES) return 0;
    for (uint32_t i=0;i<p->count;++i)
        if (p->sites+i==route) return route->role==CUP_OPENING_MATERIAL && route->resource;
    return 0;
}

static const CupStartFxMipProof *select_mip(const CupOpeningFxMipRules *rules,
    const CupOpeningCpuTicket *t,const CupOpeningSampleRoute *route,const unsigned char shader_sha256[32],
    const uint32_t *row,uint32_t mip)
{
    if (!rules || !rules->rows || !rules->count || rules->count>CUP_OPENING_FX_MAX_MIP_RULES ||
        !known_site(t,route) || !shader_sha256 || !t->material || !t->generation ||
        !t->frame || !t->epoch || cup_rt_generation()!=t->generation) return 0;
    const CupOpeningFxMipRule *found=0;
    for (uint32_t i=0;i<rules->count;++i) {
        const CupOpeningFxMipRule *r=rules->rows+i;
        if (r->pass!=t->pass || r->texture_slot!=route->texture || r->sampler_slot!=route->sampler ||
            !resource_equal(r->resource,route->resource) ||
            (row && (r->mip.row!=*row || r->mip.mip!=mip))) continue;
        unsigned diff=0;
        for (uint32_t j=0;j<32u;++j) diff|=r->shader_sha256[j]^shader_sha256[j];
        if (diff) continue;
        if (found) return 0;
        found=r;
    }
    return found ? &found->mip : 0;
}

const CupStartFxMipProof *cup_opening_fx_select_mip(const CupOpeningFxMipRules *rules,
    const CupOpeningCpuTicket *t,const CupOpeningSampleRoute *route,const unsigned char shader_sha256[32])
{
    return select_mip(rules,t,route,shader_sha256,0,0);
}

int cup_opening_fx_views_attach(CupOpeningFxViews *v,CupOpeningSubmitCpu *submit)
{
    if (!v || !submit || submit->busy || submit->sample_context || submit->material_view ||
        submit->begin_samples || submit->end_samples || (!submit->view && !submit->source_view) || !submit->material_texture ||
        v->busy || v->ticket_address || v->submit || !v->describe || (!!v->payload==!!v->borrow_payload) ||
        (!!v->payload_context!=!!v->borrow_payload) || v->draw_payload ||
        (v->require_catalog && !v->rules) ||
        (v->rules && (!v->rules->rows || !v->rules->count || v->rules->count>CUP_OPENING_FX_MAX_MIP_RULES)) ||
        !v->encoded || !v->encoded_capacity || !v->rgba || !v->rgba_capacity) return 0;
    v->submit=submit;
    submit->sample_context=v;
    submit->begin_samples=cup_opening_fx_views_begin;
    submit->end_samples=cup_opening_fx_views_end;
    submit->material_view=cup_opening_fx_views_material;
    return 1;
}

int cup_opening_fx_views_begin(void *ctx,const CupOpeningCpuTicket *t)
{
    CupOpeningFxViews *v=ctx;
    if (!v || !t || v->ticket_address || v->busy || !v->describe ||
        t->pass>=3 || !t->source || !t->destination || !t->material || t->source==t->destination)
        return 0;
    if ((v->require_catalog && !v->rules) ||
        (v->rules && !cup_opening_submit_cpu_fragment_sha256(v->submit,t))) return 0;
    const CupOpeningFxMipRules *rules=v->rules;
    const uint32_t last=v->pool.key.generation==t->generation ? v->pool.key.draw : 0;
    const CupStartFxDrawKey key={t->generation,t->epoch,t->frame,last+1u};
    v->busy=1;
    CupStartFxPayload *payload=v->borrow_payload ?
        v->borrow_payload(v->payload_context,t->generation) : v->payload;
    v->busy=0;
    if (last==UINT32_MAX || !cup_start_fx_draw_begin(&v->pool,key,payload,
        v->encoded,v->encoded_capacity,v->rgba,v->rgba_capacity)) return 0;
    v->draw_payload=payload;
    v->draw_rules=rules;
    v->ticket=*t;
    v->ticket_address=t;
    return 1;
}

int cup_opening_fx_views_material(void *ctx,const CupOpeningCpuTicket *t,
    const CupOpeningSampleRoute *route,const unsigned char *texture,CupOpeningSampler *out)
{
    CupOpeningFxViews *v=ctx;
    if (!exact(v,t) || !out || !route || !texture || texture==t->source ||
        texture==t->destination || texture==t->material || cup_rt_generation()!=t->generation)
        return 0;
    if (!known_site(t,route)) return 0;
    CupStartFxEncodedInfo info;
    if (!cup_start_fx_payload_info(v->draw_payload,texture,&info) ||
        info.format!=12u || !info.mips || info.mips>CUP_START_FX_LINEAR_MIPS) return 0;
    CupOpeningFxViewBinding b={0};
    v->busy=1;
    const int described=v->describe(v->context,t,route,texture,&b);
    v->busy=0;
    if (described!=1 || !exact(v,t) || cup_rt_generation()!=t->generation ||
        b.proof!=CUP_OPENING_FX_VIEW_PROOF || b.route!=route || b.texture!=texture ||
        b.first>=info.mips || b.count!=1u || !wrap(b.wrap_u) || !wrap(b.wrap_v) ||
        b.min_filter!=b.mag_filter || !filter(b.min_filter) || !filter(b.mip_filter))
        return 0;
    const uint32_t width=info.width>>b.first,height=info.height>>b.first;
    if (b.width!=(width ? width : 1u) || b.height!=(height ? height : 1u)) return 0;
    const CupStartFxMipProof *proof=b.archive_mip;
    if (v->require_catalog && !v->draw_rules) return 0;
    if (v->draw_rules) {
        if (proof) return 0;
        const uint8_t *digest=cup_opening_submit_cpu_fragment_sha256(v->submit,t);
        uint32_t row=0;
        /* The active material wrapper selects its own archive row, never
         * whichever entry happened to be first for this shader and sampler. */
        if (!cup_start_fx_payload_texture_index(v->draw_payload,texture,&row)) return 0;
        proof=select_mip(v->draw_rules,t,route,digest,&row,b.first);
        if (!proof) return 0;
    }
    if ((v->require_mip_proof && !proof) ||
        (proof && (proof->mip!=b.first || proof->width!=b.width || proof->height!=b.height))) return 0;
    const CupStartFxLinearTexture *chain=0;
    v->busy=1;
    const int loaded=proof ?
        cup_start_fx_draw_get_proven(&v->pool,v->pool.key,texture,proof,&chain) :
        cup_start_fx_draw_get(&v->pool,v->pool.key,texture,b.first,b.count,&chain);
    v->busy=0;
    if (!loaded || !chain || !exact(v,t) || chain->count!=1u) return 0;
    *out=(CupOpeningSampler){chain->mips,1,b.wrap_u,b.wrap_v,b.min_filter,b.mag_filter,b.mip_filter};
    return 1;
}

int cup_opening_fx_views_end(void *ctx,const CupOpeningCpuTicket *t)
{
    CupOpeningFxViews *v=ctx;
    if (!exact(v,t) || !cup_start_fx_draw_end(&v->pool,v->pool.key)) return 0;
    v->ticket_address=0;
    v->draw_rules=0;
    v->draw_payload=0;
    return 1;
}
