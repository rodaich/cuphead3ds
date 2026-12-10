#include "cuphead_component_cast.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

int cup_u_checked_component_cast(unsigned char *source, int (*accept)(uint32_t), unsigned char **out)
{
    if (!accept || !out)
        return 0;
    if (source) {
        uint32_t tag = cup_rt_typeof(source);
        if (!tag || !cup_u_is_known_component(source, tag) || !accept(tag))
            return 0;
    }
    *out = source;
    return 1;
}
