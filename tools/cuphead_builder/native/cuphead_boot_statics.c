#include "cuphead_boot_statics.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

#define CUPHEAD UINT32_C(0x020003ed)
static uint32_t generation;
static unsigned char *current;
static uint8_t light,full;

static int sync(void)
{
    uint32_t live=cup_rt_generation();
    if (!live) return 0;
    if (live!=generation) {
        /* Proven .cctor is empty; these are the CLR's initial field values. */
        generation=live;
        current=0;
        light=0;
        full=0;
    }
    return 1;
}

int cup_u_boot_read_current(unsigned char **value)
{
    if (!value || !sync() || (current && !cup_u_is_known_component(current,CUPHEAD))) return 0;
    *value=current;
    return 1;
}

int cup_u_boot_store_current(unsigned char *value)
{
    if (!sync() || (value && !cup_u_is_known_component(value,CUPHEAD))) return 0;
    current=value;
    return 1;
}

int cup_u_boot_read_flag(uint32_t field,uint32_t *value)
{
    if (!value || !sync()) return 0;
    switch (field) {
    case 0x04001708u: *value=light; return 1;
    case 0x04001709u: *value=full; return 1;
    default: return 0;
    }
}

int cup_u_boot_store_flag(uint32_t site,uint32_t value)
{
    if (!sync()) return 0;
    if ((site==0x8c898u && value==0u) || (site==0x8c8aau && value==1u)) {
        light=(uint8_t)value;
        return 1;
    }
    if (site==0x8c91cu && value==1u) {
        full=1;
        return 1;
    }
    return 0;
}
