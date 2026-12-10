#include "cuphead_scene_order_receipt.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

#define CAPACITY 256u
#define MAX_QUERIES 128u

int cup_scene_order_from_observations(const CupSceneComponentRow *rows,uint32_t count,
    uint32_t *out,void *context)
{
    const CupObservedSceneQueries *p=context;
    if (!p || !p->generation || p->generation!=cup_rt_generation() ||
        !p->queries || !p->query_count || p->query_count>MAX_QUERIES ||
        (!rows && count) || (!out && count) || count>CAPACITY)
        return 0;
    uint8_t eligible[CAPACITY];
    uint32_t active=0;
    for (uint32_t i=0;i<count;++i) {
        const CupSceneComponentRow *r=&rows[i];
        unsigned char *owner=0,*other=0;
        if (r->loaded_scene_instance>1 || r->excluded_by_dontsave>1 ||
            !cup_u_read_component_gameobject(r->component,&owner) ||
            !cup_u_read_component_gameobject(r->transform,&other) || owner!=other ||
            cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM)!=r->transform)
            return 0;
        for (uint32_t j=0;j<i;++j)
            if (rows[j].component==r->component)
                return 0;
        uint32_t effective=0;
        if (r->loaded_scene_instance && !r->excluded_by_dontsave &&
            !cup_u_read_transform_owner_active_in_hierarchy(r->transform,CUP_NATIVE_TRANSFORM,&effective))
            return 0;
        eligible[i]=(uint8_t)effective;
        active+=effective;
    }
    uint32_t candidate[CAPACITY],matched[CAPACITY];
    int found=0;
    for (uint32_t q=0;q<p->query_count;++q) {
        const CupObservedSceneQuery *s=&p->queries[q];
        if (s->count>CAPACITY || (s->count && !s->ordered_active))
            return 0;
        if (s->count!=active)
            continue;
        uint32_t i=0;
        for (;i<active;++i) {
            uint32_t j=0;
            while (j<count && (!eligible[j] || rows[j].component!=s->ordered_active[i]))
                ++j;
            if (j==count)
                break;
            for (uint32_t prior=0;prior<i;++prior)
                if (candidate[prior]==j)
                    return 0; /* Duplicate observed handles cannot be a query result. */
            candidate[i]=j;
        }
        if (i!=active)
            continue;
        for (i=0;i<active;++i) {
            if (found && matched[i]!=candidate[i])
                return 0;
            matched[i]=candidate[i];
        }
        found=1;
    }
    if (!found || p->generation!=cup_rt_generation())
        return 0;
    for (uint32_t i=0;i<active;++i) out[i]=matched[i];
    for (uint32_t i=0,j=active;i<count;++i)
        if (!eligible[i]) out[j++]=i;
    return 1;
}
