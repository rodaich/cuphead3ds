#include "cuphead_boundary_sweep.h"

int cup_boundary_sweep_classify_domain(const CupBoxCastQuery *query,
                                       const CupOwnedBoundaryBox *boxes, uint32_t count,
                                       uint32_t completely_enumerated_layers,
                                       uint32_t queries_hit_triggers,
                                       CupBoundarySweepDomain *out)
{
    static const CupBoundaryInterval2D unit = { {-1,-1}, {1,1} };
    CupBoundarySweepDomain next = { 0,0,0,0 };
    CupBoundarySweepWitness witness;
    /* Validate the exact query envelope even if all candidates are excluded. */
    if (!query || !out || count > 256u || (count && !boxes) ||
        queries_hit_triggers > 1 || (query->layer_mask & ~completely_enumerated_layers) ||
        !cup_boundary_sweep_classify(query,&unit,&witness))
        return 0;
    for (uint32_t i = 0; i < count; ++i) {
        uint32_t eligible;
        for (uint32_t j = 0; j < i; ++j)
            if (boxes[j].box == boxes[i].box)
                return 0;
        const CupOwnedBoundaryBox *b = boxes + i;
        if (!cup_u_filter_owned_boundary_box(b->box,b->body,b->transform,
                    query->layer_mask,queries_hit_triggers,&eligible))
            return 0;
        if (!eligible)
            continue;
        CupBoundaryInterval2D interval;
        if (!cup_u_read_aligned_boundary_interval(b->box,b->transform,&interval) ||
            !cup_boundary_sweep_classify(query,&interval,&witness))
            return 0;
        ++next.eligible;
        switch (witness.kind) {
            case CUP_BOUNDARY_SWEEP_SEPARATED: ++next.separated; break;
            case CUP_BOUNDARY_SWEEP_FACE: ++next.face; break;
            case CUP_BOUNDARY_SWEEP_AMBIGUOUS: ++next.ambiguous; break;
            default: return 0;
        }
    }
    *out = next;
    return 1;
}
