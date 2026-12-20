#ifndef CUPHEAD_OPENING_BLUR_KERNELS_H
#define CUPHEAD_OPENING_BLUR_KERNELS_H

#include "cuphead_opening_fragment.h"
#define CUP_OPENING_BLUR_PASS_COUNT 4u

/* Private generated VS/PS kernels, indexed by the original Shader pass.
 * [0] writes the intermediate target, [1..3] select the final filter. */
extern const CupOpeningFragmentPass cup_original_opening_blur_cpu_vertices[CUP_OPENING_BLUR_PASS_COUNT];
extern const CupOpeningFragmentPass cup_original_opening_blur_fragments[CUP_OPENING_BLUR_PASS_COUNT];
#endif
