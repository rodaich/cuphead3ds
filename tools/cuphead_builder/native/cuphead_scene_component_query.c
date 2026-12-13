#include "cuphead_scene_component_query.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"

#define CANDIDATE_LIMIT 256u
static CupSceneEnumerator scene;
static void *scene_context;
static uint32_t scene_generation;
static unsigned searching;

int cup_u_materialize_active_components(const CupSceneComponentRow *rows, uint32_t row_count,
                                        uint32_t arena_generation, uint32_t reference_array_tag,
                                        int (*accept_type)(uint32_t), unsigned char **result)
{
    if (!result || !accept_type || (!rows && row_count) || row_count>CANDIDATE_LIMIT ||
        !arena_generation || arena_generation!=cup_rt_generation() ||
        (reference_array_tag & 0xfff00000u)!=0x02d00000u)
        return 0;
    unsigned char *chosen[CANDIDATE_LIMIT];
    uint32_t count=0;
    for (uint32_t i=0; i<row_count; ++i) {
        const CupSceneComponentRow *row=&rows[i];
        uint32_t tag=cup_rt_typeof(row->component), active;
        if (!tag || !accept_type(tag) || row->loaded_scene_instance>1 || row->excluded_by_dontsave>1)
            return 0;
        for (uint32_t j=0; j<i; ++j)
            if (row->component==rows[j].component)
                return 0;
        if (!row->loaded_scene_instance || row->excluded_by_dontsave)
            continue;
        unsigned char *owner, *anchor_owner;
        if (!cup_u_read_component_gameobject(row->component,&owner) ||
            !cup_u_read_component_gameobject(row->transform,&anchor_owner) || anchor_owner!=owner ||
            !cup_u_read_transform_owner_active_in_hierarchy(row->transform,CUP_NATIVE_TRANSFORM,&active))
            return 0;
        if (active)
            chosen[count++]=row->component;
    }
    if (arena_generation!=cup_rt_generation())
        return 0;
    unsigned char *array=cup_rt_new_mapped_array(reference_array_tag,count,4u,0u);
    if (!array)
        return 0;
    for (uint32_t i=0; i<count; ++i) {
        unsigned char *slot=cup_rt_array_reference_slot(array,reference_array_tag,i);
        if (!slot || !cup_rt_store_ref(slot,chosen[i],cup_rt_typeof(chosen[i])))
            __builtin_trap(); /* Pure, single-threaded preflight already proved all writes. */
    }
    *result=array;
    return 1;
}

int cup_u_bind_scene_enumerator(CupSceneEnumerator enumerate, void *context)
{
    uint32_t generation=cup_rt_generation();
    if (searching || (enumerate ? !generation : context!=0))
        return 0;
    scene=enumerate;
    scene_context=context;
    scene_generation=enumerate ? generation : 0;
    return 1;
}

int cup_u_find_active_components(int (*accept_type)(uint32_t), uint32_t reference_array_tag,
                                  unsigned char **result)
{
    uint32_t generation=cup_rt_generation();
    if (!scene || searching || !accept_type || !result || scene_generation!=generation ||
        (reference_array_tag & 0xfff00000u)!=0x02d00000u)
        return 0;
    const CupSceneComponentRow *rows=0;
    uint32_t count=UINT32_MAX;
    searching=1;
    int complete=scene(accept_type,&rows,&count,scene_context);
    int ok=complete==CUP_SCENE_QUERY_COMPLETE && cup_u_materialize_active_components(
        rows,count,generation,reference_array_tag,accept_type,result);
    if (complete==CUP_SCENE_QUERY_NULL && rows==0 && count==0 && generation==cup_rt_generation()) {
        *result=0;
        ok=1;
    }
    searching=0;
    return ok;
}

int cup_u_find_first_active_component(int (*accept_type)(uint32_t),
                                      uint32_t array_tag,unsigned char **result)
{
    unsigned char *array=0;
    uint32_t count=0;
    if (!result || !cup_u_find_active_components(accept_type,array_tag,&array) ||
        !cup_rt_read_mapped_array_count(array,array_tag,4,0,&count)) return 0;
    if (!count) {
        *result=0;
        return 1;
    }
    const unsigned char *slot=cup_rt_array_reference_slot(array,array_tag,0);
    if (!slot) return 0;
    const uint32_t address=(uint32_t)slot[0]|(uint32_t)slot[1]<<8|
        (uint32_t)slot[2]<<16|(uint32_t)slot[3]<<24;
    unsigned char *entry=(unsigned char *)(uintptr_t)address;
    if (!entry || !accept_type(cup_rt_typeof(entry))) return 0;
    *result=entry;
    return 1;
}
