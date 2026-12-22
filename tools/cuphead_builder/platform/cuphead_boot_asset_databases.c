#include "cuphead_boot_asset_databases.h"
#include "cuphead_boot_asset_loader.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

enum { LOCATION_BYTES=8u, SCENE_DB_BYTES=24u, SCENE_MAPPING_BYTES=8u };

static int text(const CupAuthoredPreloadString *s)
{
    return s->length<=768u && (!s->length || s->units);
}

static int strings(const CupBootDatabaseStrings *s)
{
    if (s->count>2048u || (s->count && !s->strings)) return 0;
    for (uint32_t i=0;i<s->count;++i)
        if (!text(s->strings+i)) return 0;
    return 1;
}

static uint32_t bytes(uint32_t tag)
{
    if (tag==CUP_BOOT_SCENE_DATABASE) return SCENE_DB_BYTES;
    if (tag==CUP_BOOT_LOCATION_DATABASE) return LOCATION_BYTES;
    return 0;
}

static int valid(const CupBootDatabaseSource *s,uint32_t *budget)
{
    if (!bytes(s->tag) || !strings(&s->first) || !strings(&s->second)) return 0;
    const uint32_t start=s->first.count+s->second.count;
    if (start>*budget) return 0;
    *budget-=start;
    if (s->tag==CUP_BOOT_LOCATION_DATABASE)
        return !s->second.count && !s->second.strings && !s->scene_count && !s->scenes;
    if (s->scene_count>1024u || (s->scene_count && !s->scenes)) return 0;
    for (uint32_t i=0;i<s->scene_count;++i) {
        const CupBootDatabaseScene *scene=s->scenes+i;
        if (!text(&scene->scene) || !strings(&scene->assets) || scene->assets.count+1u>*budget) return 0;
        *budget-=scene->assets.count+1u;
    }
    return 1;
}

static unsigned char *new_strings(const CupBootDatabaseStrings *s)
{
    unsigned char *array=cup_rt_new_mapped_array(CUP_START_PRELOAD_NAMES,s->count,4u,0u);
    if (!array) return 0;
    for (uint32_t i=0;i<s->count;++i) {
        const CupAuthoredPreloadString *name=s->strings+i;
        unsigned char *str=cup_rt_new_serialized_string(name->units,name->length);
        if (!str || !cup_rt_store_ref(cup_rt_array_reference_slot(array,CUP_START_PRELOAD_NAMES,i),
                                      str,CUP_MANAGED_STRING_TAG)) return 0;
    }
    return array;
}

static unsigned char *new_mapping(const CupBootDatabaseScene *s)
{
    unsigned char *m=cup_rt_new(CUP_BOOT_SCENE_MAPPING,SCENE_MAPPING_BYTES);
    unsigned char *key=cup_rt_new_serialized_string(s->scene.units,s->scene.length);
    unsigned char *assets=new_strings(&s->assets);
    if (!m || !key || !assets || !cup_rt_store_ref(m,key,CUP_MANAGED_STRING_TAG) ||
        !cup_rt_store_ref(m+4,assets,CUP_START_PRELOAD_NAMES)) return 0;
    return m;
}

static unsigned char *new_db(const CupBootDatabaseSource *s)
{
    const int scene=s->tag==CUP_BOOT_SCENE_DATABASE;
    unsigned char *db=cup_rt_new(s->tag,bytes(s->tag));
    unsigned char *first=new_strings(&s->first);
    if (!db || !first || !cup_rt_store_ref(db,first,CUP_START_PRELOAD_NAMES)) return 0;
    if (scene) {
        unsigned char *second=new_strings(&s->second);
        unsigned char *maps=cup_rt_new_mapped_array(CUP_BOOT_SCENE_MAPPING_ARRAY,s->scene_count,4u,0u);
        if (!second || !maps || !cup_rt_store_ref(db+4,second,CUP_START_PRELOAD_NAMES) ||
            !cup_rt_store_ref(db+8,maps,CUP_BOOT_SCENE_MAPPING_ARRAY)) return 0;
        for (uint32_t i=0;i<s->scene_count;++i) {
            unsigned char *m=new_mapping(s->scenes+i);
            if (!m || !cup_rt_store_ref(cup_rt_array_reference_slot(maps,CUP_BOOT_SCENE_MAPPING_ARRAY,i),
                                       m,CUP_BOOT_SCENE_MAPPING)) return 0;
        }
    }
    return db;
}

static int zero_refs(const unsigned char *p)
{
    for (unsigned i=0;i<8u;++i) if (p[i]) return 0;
    return 1;
}

static int live_db(const unsigned char *db,uint32_t tag)
{
    uint32_t size;
    return cup_rt_read_payload_size(db,tag,&size) && size==bytes(tag) &&
        cup_u_is_known_object(db,tag) && !cup_u_equal((unsigned char *)db,0);
}

int cup_boot_asset_databases_restore(CupBootAssetDatabaseBank *bank,uint32_t g,
    unsigned char *const *components,uint32_t count)
{
    const CupBootAssetDatabaseCatalog *cat=&cup_original_boot_asset_databases;
    static const uint32_t tags[CUP_BOOT_ASSET_LOADER_COUNT]={
        CUP_BOOT_BUNDLE_LOADER,CUP_BOOT_ATLAS_LOADER,CUP_BOOT_MUSIC_LOADER,CUP_BOOT_TEXTURE_LOADER
    };
    unsigned char *loaders[CUP_BOOT_ASSET_LOADER_COUNT];
    uint32_t used=0;
    if (!bank || !g || g!=cup_rt_generation() || !components || count!=cat->component_count ||
        !count || count>320u || !cat->count || cat->count>CUP_BOOT_ASSET_DATABASE_LIMIT || !cat->databases ||
        (bank->owner ? bank->owner!=bank || !bank->attempted || bank->generation!=g :
                       bank->attempted || bank->generation)) return 0;

    for (uint32_t i=0;i<CUP_BOOT_ASSET_LOADER_COUNT;++i) {
        const CupBootAssetDbFixup *f=cat->loaders+i;
        if (f->index>=count || f->tag!=tags[i] || f->payload_bytes<8u || (f->payload_bytes&3u) ||
            (i && f->index<=cat->loaders[i-1u].index)) return 0;
        unsigned char *loader=components[f->index];
        uint32_t actual;
        if (!cup_rt_read_payload_size(loader,f->tag,&actual) || actual!=f->payload_bytes ||
            cup_u_is_known_object(loader,f->tag) || !zero_refs(loader)) return 0;
        for (uint32_t j=0;j<count;++j)
            if (j!=f->index && cup_rt_typeof(components[j])==f->tag) return 0;
        const uint32_t indices[]={f->first,f->second};
        for (uint32_t field=0;field<2u;++field) {
            const uint32_t index=indices[field];
            const uint32_t tag=i && !field ? CUP_BOOT_SCENE_DATABASE : CUP_BOOT_LOCATION_DATABASE;
            if (index==CUP_BOOT_DATABASE_NULL) continue;
            if (index>=cat->count || cat->databases[index].tag!=tag) return 0;
            used|=1u<<index;
        }
        loaders[i]=loader;
    }
    if (used!=(1u<<cat->count)-1u) return 0;

    if (!bank->owner) {
        for (uint32_t i=0;i<CUP_BOOT_ASSET_DATABASE_LIMIT;++i) if (bank->objects[i]) return 0;
        uint32_t budget=cup_rt_serialized_string_slots();
        for (uint32_t i=0;i<cat->count;++i) if (!valid(cat->databases+i,&budget)) return 0;
        bank->attempted=1;
        unsigned char *next[CUP_BOOT_ASSET_DATABASE_LIMIT];
        for (uint32_t i=0;i<cat->count;++i)
            if (!(next[i]=new_db(cat->databases+i))) return 0;
        /* The only publication of these external, ownerless Unity objects.
         * On terminal registry exhaustion no prefab references are written. */
        for (uint32_t i=0;i<cat->count;++i)
            if (!cup_u_register(next[i],next[i])) return 0;
        for (uint32_t i=0;i<cat->count;++i) bank->objects[i]=next[i];
        bank->generation=g;
        bank->owner=bank;
    }
    for (uint32_t i=0;i<cat->count;++i)
        if (!live_db(bank->objects[i],cat->databases[i].tag)) return 0;

    /* No callbacks, allocation or generation changes from here on. Each
     * destination is the verified, untouched, two-word loader prefix. */
    for (uint32_t i=0;i<CUP_BOOT_ASSET_LOADER_COUNT;++i) {
        const CupBootAssetDbFixup *f=cat->loaders+i;
        unsigned char *a=f->first==CUP_BOOT_DATABASE_NULL?0:bank->objects[f->first];
        unsigned char *b=f->second==CUP_BOOT_DATABASE_NULL?0:bank->objects[f->second];
        if (!cup_rt_store_ref(loaders[i],a,i?CUP_BOOT_SCENE_DATABASE:CUP_BOOT_LOCATION_DATABASE) ||
            !cup_rt_store_ref(loaders[i]+4,b,CUP_BOOT_LOCATION_DATABASE))
            __builtin_trap();
    }
    return 1;
}
