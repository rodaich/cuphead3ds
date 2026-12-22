#include "cuphead_title_preload_names.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"

static int valid(const CupTitlePreloadNames *s,const CupTitlePreloadCatalog *table,uint32_t g)
{
    if (!s || s->owner || s->attempted || s->generation || !g || !table ||
        !table->scene.units || !table->scene.length || table->scene.length>768u ||
        table->rows[0].loader_tag!=UINT32_C(0x020003b2) ||
        table->rows[1].loader_tag!=UINT32_C(0x020003af)) return 0;
    for (uint32_t i=0;i<2u;++i) {
        const CupTitlePreloadRow *r=table->rows+i;
        if (r->present>1u || (!r->present && r->count) || r->count>2048u || (r->count && !r->names)) return 0;
        for (uint32_t n=0;n<r->count;++n)
            if (r->names[n].length>768u || (r->names[n].length && !r->names[n].units)) return 0;
    }
    return 1;
}

static unsigned char *reference(const unsigned char *slot)
{
    const uint32_t word=(uint32_t)slot[0]|(uint32_t)slot[1]<<8|
        (uint32_t)slot[2]<<16|(uint32_t)slot[3]<<24;
    return (unsigned char *)(uintptr_t)word;
}

static int matches(const unsigned char *value,const CupAuthoredPreloadString *source)
{
    uint32_t n;
    if (!cup_rt_string_length(value,&n) || n!=source->length) return 0;
    for (uint32_t i=0;i<n;++i) {
        uint16_t unit;
        if (!cup_rt_string_char_at(value,i,&unit) || unit!=source->units[i]) return 0;
    }
    return 1;
}

int cup_title_preload_names_adopt(CupTitlePreloadNames *s,const CupTitlePreloadCatalog *table,
    unsigned char *atlas,unsigned char *music)
{
    const uint32_t g=cup_rt_generation();
    if (!valid(s,table,g)) return 0;
    unsigned char *arrays[2]={atlas,music},*identity[2]={0,0};
    for (uint32_t i=0;i<2u;++i) {
        const CupTitlePreloadRow *r=table->rows+i;
        if (!!arrays[i]!=r->present) return 0;
        if (!arrays[i]) continue;
        uint32_t count;
        if (!cup_rt_read_mapped_array_count(arrays[i],CUP_START_PRELOAD_NAMES,4u,0u,&count) ||
            count!=r->count) return 0;
        for (uint32_t n=0;n<count;++n) {
            const unsigned char *slot=cup_rt_array_reference_slot(arrays[i],CUP_START_PRELOAD_NAMES,n);
            if (!slot || !matches(reference(slot),r->names+n)) return 0;
        }
    }
    s->attempted=1;
    for (uint32_t i=0;i<2u;++i) {
        if (!arrays[i]) continue;
        const uint32_t count=table->rows[i].count;
        identity[i]=cup_rt_new_mapped_array(CUP_START_PRELOAD_NAMES,count,4u,0u);
        if (!identity[i]) return 0;
        for (uint32_t n=0;n<count;++n) {
            const unsigned char *slot=cup_rt_array_reference_slot(arrays[i],CUP_START_PRELOAD_NAMES,n);
            unsigned char *dst=cup_rt_array_reference_slot(identity[i],CUP_START_PRELOAD_NAMES,n);
            if (!slot || !dst || !cup_rt_store_ref(dst,reference(slot),CUP_MANAGED_STRING_TAG)) return 0;
        }
    }
    for (uint32_t i=0;i<2u;++i) {
        s->arrays[i]=arrays[i];
        s->identity[i]=identity[i];
    }
    s->catalog=table;
    s->generation=g;
    s->ready_mask=3u;
    s->owner=s;
    return 1;
}

int cup_title_preload_names_open(CupTitlePreloadNames *s,const CupTitlePreloadCatalog *table)
{
    const uint32_t g=cup_rt_generation();
    if (!valid(s,table,g)) return 0;
    s->attempted=1;
    unsigned char *ready[2]={0,0},*ids[2]={0,0};
    for (uint32_t i=0;i<2u;++i) {
        const CupTitlePreloadRow *r=table->rows+i;
        if (!r->present) continue;
        unsigned char *a=cup_rt_new_mapped_array(CUP_START_PRELOAD_NAMES,r->count,4u,0u);
        if (!a) return 0;
        unsigned char *identity=cup_rt_new_mapped_array(CUP_START_PRELOAD_NAMES,r->count,4u,0u);
        if (!identity) return 0;
        for (uint32_t n=0;n<r->count;++n) {
            unsigned char *name=cup_rt_new_serialized_string(r->names[n].units,r->names[n].length);
            if (!name || !cup_rt_store_ref(cup_rt_array_reference_slot(a,CUP_START_PRELOAD_NAMES,n),
                                          name,CUP_MANAGED_STRING_TAG) ||
                !cup_rt_store_ref(cup_rt_array_reference_slot(identity,CUP_START_PRELOAD_NAMES,n),
                                  name,CUP_MANAGED_STRING_TAG)) return 0;
        }
        ready[i]=a;
        ids[i]=identity;
    }
    s->arrays[0]=ready[0];
    s->arrays[1]=ready[1];
    s->identity[0]=ids[0];
    s->identity[1]=ids[1];
    s->generation=g;
    s->catalog=table;
    s->ready_mask=3u;
    s->owner=s;
    return 1;
}

int cup_title_preload_names_bind_row(CupTitlePreloadNames *s,const CupTitlePreloadCatalog *table,
    uint32_t loader,const unsigned char *scene,unsigned char *result)
{
    const uint32_t g=cup_rt_generation();
    if (!s || !table || !g ||
        (s->owner ? (s->owner!=s || s->generation!=g || s->catalog!=table || !s->attempted) :
                   !valid(s,table,g)) || !matches(scene,&table->scene)) return 0;
    const uint32_t i=loader==UINT32_C(0x020003af),bit=1u<<i;
    const CupTitlePreloadRow *r=table->rows+i;
    uint32_t count;
    if (loader!=r->loader_tag ||
        !cup_rt_read_mapped_array_count(result,CUP_START_PRELOAD_NAMES,4u,0u,&count) ||
        count!=r->count) return 0;
    const int bound=(s->ready_mask&bit)!=0;
    if (bound && r->present && s->arrays[i]!=result) return 0;
    for (uint32_t n=0;n<count;++n) {
        const unsigned char *slot=cup_rt_array_reference_slot(result,CUP_START_PRELOAD_NAMES,n);
        if (!slot || !matches(reference(slot),r->names+n)) return 0;
        if (bound) {
            const unsigned char *auth=cup_rt_array_reference_slot(s->identity[i],CUP_START_PRELOAD_NAMES,n);
            if (!auth || reference(slot)!=reference(auth)) return 0;
        }
    }
    if (bound) return 1;
    unsigned char *identity=0;
    if (r->present) {
        identity=cup_rt_new_mapped_array(CUP_START_PRELOAD_NAMES,count,4u,0u);
        if (!identity) return 0;
        for (uint32_t n=0;n<count;++n) {
            const unsigned char *slot=cup_rt_array_reference_slot(result,CUP_START_PRELOAD_NAMES,n);
            unsigned char *dest=cup_rt_array_reference_slot(identity,CUP_START_PRELOAD_NAMES,n);
            if (!slot || !dest || !cup_rt_store_ref(dest,reference(slot),CUP_MANAGED_STRING_TAG))
                return 0;
        }
    }
    s->arrays[i]=r->present?result:0;
    s->identity[i]=identity;
    s->generation=g;
    s->catalog=table;
    s->ready_mask=(uint8_t)(s->ready_mask|bit);
    s->attempted=1;
    s->owner=s;
    return 1;
}

int cup_title_preload_names_lookup(void *opaque,uint32_t loader,const unsigned char *scene,unsigned char **out)
{
    const CupTitlePreloadNames *s=opaque;
    uint32_t n;
    if (!s || s->owner!=s || !s->generation || s->generation!=cup_rt_generation() || !out ||
        !cup_rt_string_length(scene,&n) || n!=s->catalog->scene.length) return 0;
    for (uint32_t i=0;i<n;++i) {
        uint16_t unit;
        if (!cup_rt_string_char_at(scene,i,&unit) || unit!=s->catalog->scene.units[i]) return 0;
    }
    for (uint32_t i=0;i<2u;++i) {
        if (loader!=s->catalog->rows[i].loader_tag || !(s->ready_mask&(1u<<i))) continue;
        /* Original miss allocates a new empty array each time. A present empty
         * row instead returns the same authored empty array from the map. */
        unsigned char *a=s->arrays[i];
        if (!a) a=cup_rt_new_mapped_array(CUP_START_PRELOAD_NAMES,0u,4u,0u);
        if (!a) return 0;
        *out=a;
        return 1;
    }
    return 0;
}


int cup_title_preload_names_ordinal(const CupTitlePreloadNames *s,uint32_t loader,
    const unsigned char *key,uint32_t *ordinal)
{
    if (!s || s->owner!=s || !s->generation || s->generation!=cup_rt_generation() ||
        !s->catalog || !key || !ordinal) return 0;
    const uint32_t i=(loader==UINT32_C(0x020003af));
    const CupTitlePreloadRow *r=s->catalog->rows+i;
    uint32_t count=0,length=0;
    if (!(s->ready_mask&(1u<<i)) || loader!=r->loader_tag || !r->present || !r->count || r->count>2048u || !r->names ||
        !cup_rt_read_mapped_array_count(s->arrays[i],CUP_START_PRELOAD_NAMES,4u,0u,&count) ||
        count!=r->count || !cup_rt_string_length(key,&length)) return 0;
    uint32_t found=UINT32_MAX;
    for (uint32_t n=0;n<count;++n) {
        const unsigned char *slot=cup_rt_array_reference_slot(s->arrays[i],CUP_START_PRELOAD_NAMES,n);
        const unsigned char *auth=cup_rt_array_reference_slot(s->identity[i],CUP_START_PRELOAD_NAMES,n);
        if (!slot || !auth || slot[0]!=auth[0] || slot[1]!=auth[1] || slot[2]!=auth[2] || slot[3]!=auth[3])
            return 0;
        if (reference(slot)!=key) continue;
        if (found!=UINT32_MAX || length!=r->names[n].length) return 0;
        for (uint32_t j=0;j<length;++j) {
            uint16_t unit;
            if (!cup_rt_string_char_at(key,j,&unit) || unit!=r->names[n].units[j]) return 0;
        }
        found=n;
    }
    if (found==UINT32_MAX) return 0;
    *ordinal=found;
    return 1;
}
