#include "cuphead_opening_fx_material_owner.h"
int cup_original_opening_blur_material_owner_bind(CupOpeningFxMaterialOwner *owner,uint32_t g,
    const CupOpeningBlurMaterialBackend *backend)
{
    return cup_opening_blur_material_owner_bind(owner,g,&cup_original_opening_blur_shader_identity,
        &cup_original_opening_blur_source,cup_original_opening_blur_cpu_vertices,
        cup_original_opening_blur_fragments,backend);
}
