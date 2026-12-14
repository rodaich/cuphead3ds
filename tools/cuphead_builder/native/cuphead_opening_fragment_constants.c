#include "cuphead_opening_fragment_constants.h"
#include "cuphead_object_arena.h"

int cup_opening_pack_fragment_constants(const CupOpeningFragmentPass *program,
    const CupOpeningFragmentConstants *routes,const CupOpeningMaterial *material,
    uint32_t pass,uint32_t epoch,CupOpeningVertexEpoch active,
    CupOpeningNamedWord external,void *owner,uint32_t *out,uint32_t count) {
    uint32_t draft[64];
    const uint32_t generation=cup_rt_generation();
    if (!program || !routes || !material || !material->material || !material->sealed || !epoch ||
        material->epoch!=epoch || !generation || material->generation!=generation ||
        !active || pass>=3 || count>64 || count!=routes->count || count!=program->constant_count ||
        (count && (!routes->words || !program->constants || !out)) ||
        active(owner)!=epoch || cup_rt_generation()!=generation)
        return 0;
    for (uint32_t i=0;i<count;++i) {
        const CupOpeningFragmentConstant *r=routes->words+i;
        const CupOpeningFragmentWord *w=program->constants+i;
        if (r->physical.slot!=w->slot || r->physical.vector!=w->vector ||
            r->physical.lane!=w->lane || !r->named.buffer || !r->named.variable ||
            (r->named.byte_offset&3u)) return 0;
        if (r->material_key==255u) {
            if (!external || external(owner,pass,r->named.buffer,r->named.variable,
                                       r->named.byte_offset,draft+i)!=1) return 0;
        } else {
            uint32_t key=r->material_key,lane=r->named.byte_offset/4u;
            if (key>=CUP_OPENING_MATERIAL_KEYS || lane>=4u ||
                !(material->written & (1u<<key)) || !material->keys[key] ||
                lane>=cup_original_opening_material_keys[key].words) return 0;
            draft[i]=material->values[key][lane];
        }
        if (active(owner)!=epoch || cup_rt_generation()!=generation) return 0;
    }
    for (uint32_t i=0;i<count;++i) out[i]=draft[i];
    return 1;
}
