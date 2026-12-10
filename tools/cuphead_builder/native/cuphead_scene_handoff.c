#include "cuphead_scene_handoff.h"
#include "cuphead_managed_string.h"

int cup_u_resolve_original_scene_destination(const CupVerifiedSceneHandoff *authored,
    uint32_t site, uint32_t level, uint32_t scene, const unsigned char *runtime_name, uint32_t *out)
{
    uint32_t n;
    if (!authored || !out || site!=UINT32_C(0x240222)
        || level!=authored->level_enum || scene!=authored->scene_enum
        || !authored->scene_name || !authored->name_units || authored->name_units>255
        || !cup_rt_string_length(runtime_name,&n) || n!=authored->name_units)
        return 0;
    for (uint32_t i=0;i<n;++i) {
        uint16_t unit;
        if (!cup_rt_string_char_at(runtime_name,i,&unit) || unit!=authored->scene_name[i])
            return 0;
    }
    *out=authored->build_index;
    return 1;
}
