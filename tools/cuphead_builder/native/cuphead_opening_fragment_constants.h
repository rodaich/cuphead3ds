#ifndef CUPHEAD_OPENING_FRAGMENT_CONSTANTS_H
#define CUPHEAD_OPENING_FRAGMENT_CONSTANTS_H
#include "cuphead_opening_fragment.h"
#include "cuphead_opening_material.h"
#include "cuphead_opening_uniform_source.h"

typedef struct {
    CupOpeningFragmentWord physical;
    CupOpeningNamedLane named;
    uint8_t material_key; /* 255: require an exact owner-supplied pixel built-in */
} CupOpeningFragmentConstant;
typedef struct {
    const CupOpeningFragmentConstant *words;
    uint32_t count;
} CupOpeningFragmentConstants;
extern const CupOpeningFragmentConstants cup_original_opening_fragment_constants[3];

/* Material values must be sealed for this draw; output changes only when every
 * pixel-stage word has been verified. External is NOT the vertex provider. */
int cup_opening_pack_fragment_constants(const CupOpeningFragmentPass *,
    const CupOpeningFragmentConstants *,const CupOpeningMaterial *,
    uint32_t pass,uint32_t epoch,CupOpeningVertexEpoch active,
    CupOpeningNamedWord external,void *owner,uint32_t *out,uint32_t count);
#endif
