#ifndef CUPHEAD_BOUNDARY_SWEEP_H
#define CUPHEAD_BOUNDARY_SWEEP_H

#include "cuphead_boxcast_replay.h"
#include "cuphead_unity_physics_state.h"

/* Planar mathematical witness, not a RaycastHit2D. The caller still must
 * supply source-authenticated shape eligibility and a complete domain.
 * Candidate distance is in world units; normal is an integer axis vector.
 * Touching, starting inside, and precision-sensitive comparisons produce
 * AMBIGUOUS, never a synthesized default hit/miss or contact fields. */
enum {
    CUP_BOUNDARY_SWEEP_AMBIGUOUS,
    CUP_BOUNDARY_SWEEP_SEPARATED,
    CUP_BOUNDARY_SWEEP_FACE
};

typedef struct {
    double distance;
    int normal_xy[2];
    unsigned kind;
} CupBoundarySweepWitness;

/* Accept positive binary32 sizes, zero angle, cardinal unit direction and
 * nonnegative distance (including +infinity). Surface must be a sharp,
 * nondegenerate, axis-aligned interval as returned by the boundary reader.
 * Unsupported/malformed input returns zero and leaves *out unchanged. */
int cup_boundary_sweep_classify(const CupBoxCastQuery *query,
                               const CupBoundaryInterval2D *surface,
                               CupBoundarySweepWitness *out);

/* Combine eligibility with geometric witnesses over one current authoritative
 * boundary-only enumeration. Refuse duplicates, uncovered layers, unknown
 * activation, and eligible shapes without verified planar geometry. The
 * result counts candidates, not Unity hits: shape skin/contact tolerances
 * and exact BoxCast return fields remain a separate service contract. */
typedef struct {
    uint32_t eligible, separated, face, ambiguous;
} CupBoundarySweepDomain;

int cup_boundary_sweep_classify_domain(const CupBoxCastQuery *query,
                                       const CupOwnedBoundaryBox *boxes, uint32_t count,
                                       uint32_t completely_enumerated_layers,
                                       uint32_t queries_hit_triggers,
                                       CupBoundarySweepDomain *out);

#endif
