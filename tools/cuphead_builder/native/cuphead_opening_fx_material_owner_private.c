#include "cuphead_opening_fx_material_owner.h"
#include "cuphead_opening_quad_vertices.h"

int cup_original_opening_fx_material_owner_bind(CupOpeningFxMaterialOwner *owner,
    uint32_t generation,const CupOpeningFxMaterialBackend *backend)
{
    return cup_opening_fx_material_owner_bind(owner,generation,&cup_original_opening_shader_identity,
        &cup_original_opening_grain_source,cup_original_opening_cpu_vertices,cup_original_opening_fragments,backend);
}
