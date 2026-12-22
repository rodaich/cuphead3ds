#include "cuphead_device_core_prefab.h"
#include "cuphead_boot_asset_loader.h"
#include "cuphead_boot_renderer_setup.h"
#include "cuphead_object_arena.h"

static int live(const CupDeviceCorePrefab *s,uint32_t g)
{
    return s && s->owner==s && !s->failed && g && g==s->generation && g==cup_rt_generation();
}

static int restore(void *context,uint32_t g,uint32_t checkpoint,unsigned char *prototype,unsigned char *const *owners,
    uint32_t owners_n,unsigned char *const *components,uint32_t n,uint8_t *excluded)
{
    CupDeviceCorePrefab *s=context;
    if (!live(s,g) || s->busy || s->prepared_components || !owners || !owners_n ||
        !components || !n || n!=cup_original_boot_asset_databases.component_count ||
        n>320u || !excluded || !prototype) return 0;
    s->busy=1;
    const CupBootPrefabResourceServices *upstream=&s->engine.source;
    int ok=upstream->restore(upstream->restore_context,g,checkpoint,prototype,owners,owners_n,components,n,excluded)==1 &&
        live(s,g);
    for (uint32_t i=0;ok && i<n;++i) ok=excluded[i]<=1u;
    ok=ok && cup_boot_asset_databases_restore(&s->databases,g,checkpoint,components,n);
    if (ok) {
        s->prepared_owners=owners;
        s->prepared_components=components;
        s->owner_count=owners_n;
        s->component_count=n;
    } else s->failed=1;
    s->busy=0;
    return ok;
}

static int awake(void *context,unsigned char *receiver,uint32_t slot,uint32_t tag)
{
    CupDeviceCorePrefab *s=context;
    if (!live(s,s->generation) || !s->busy || slot>=s->component_count ||
        s->prepared_components[slot]!=receiver) return 0;
    if (tag==CUP_BOOT_ATLAS_LOADER || tag==CUP_BOOT_MUSIC_LOADER || tag==CUP_BOOT_TEXTURE_LOADER)
        return cup_aot_boot_asset_loader_awake(s->generation,receiver)==CUP_BOOT_LOADER_PUBLISHED;
    return s->engine.ordered.invoke_component(s->engine.ordered.context,receiver,slot,tag)==1;
}

static int enable(void *context,unsigned char *receiver,uint32_t slot,uint32_t tag)
{
    CupDeviceCorePrefab *s=context;
    if (!live(s,s->generation) || !s->busy || slot>=s->component_count ||
        s->prepared_components[slot]!=receiver) return 0;
    return s->engine.on_enable(s->engine.ordered.context,receiver,slot,tag)==1;
}

static int dispatch(void *context,uint32_t g,unsigned char *cuphead,
    unsigned char *const *owners,uint32_t owners_n,unsigned char *const *components,uint32_t n,
    CupBootCloneInvokeCuphead invoke,void *ticket)
{
    CupDeviceCorePrefab *s=context;
    if (!live(s,g) || s->busy || !components || s->prepared_components!=components ||
        s->prepared_owners!=owners || s->owner_count!=owners_n || s->component_count!=n)
        return 0;
    unsigned char *renderer=0;
    for (uint32_t i=0;i<n;++i) {
        if (cup_rt_typeof(components[i])!=CUP_BOOT_RENDERER) continue;
        if (renderer) goto failed;
        renderer=components[i];
    }
    const CupBootActivationPlan *activation=s->engine.activation;
    const CupBootOrderedAwakePlan *plan=activation->receivers;
    if (!plan->rows || !plan->count || plan->count>256u) goto failed;
    uint32_t loaders=0;
    for (uint32_t i=0;i<plan->count;++i) {
        if (activation->events[i]!=CUP_BOOT_LIFECYCLE_AWAKE) continue;
        const CupBootOrderedAwakeRow row=plan->rows[i];
        for (uint32_t j=1u;j<CUP_BOOT_ASSET_LOADER_COUNT;++j) {
            const CupBootAssetDbFixup *f=cup_original_boot_asset_databases.loaders+j;
            if (row.tag!=f->tag) continue;
            if (row.slot!=f->index || row.slot>=n || (loaders&(1u<<j))) goto failed;
            loaders|=1u<<j;
        }
    }
    if (loaders!=0x0eu) goto failed;
    const CupBootOrderedAwakeServices services={s,awake};
    s->busy=1;
    const int ok=cup_boot_prefab_run_activation(g,cuphead,renderer,components,n,
        activation,&services,enable,invoke,ticket);
    s->busy=0;
    /* All vectors are borrowed from the resource provider. Leave failure
     * terminal; do not use those vectors to retry an already partial Awake. */
    if (!ok || !live(s,g)) goto failed;
    s->prepared_owners=0;
    s->prepared_components=0;
    return 1;
failed:
    s->prepared_owners=0;
    s->prepared_components=0;
    s->failed=1;
    return 0;
}

int cup_device_core_prefab_bind(CupDeviceCorePrefab *s,uint32_t g,const CupDeviceCorePrefabServices *v)
{
    if (!s || s->owner || s->attempted || !g || g!=cup_rt_generation() || !v ||
        !v->source.restore || v->source.awake.dispatch_lifecycle ||
        v->source.awake.lifecycle_context || !v->activation || !v->activation->receivers ||
        !v->activation->events || !v->ordered.invoke_component || !v->on_enable) return 0;
    s->attempted=1;
    s->engine=*v;
    s->generation=g;
    s->owner=s;
    CupBootPrefabResourceServices wrapped=v->source;
    wrapped.restore=restore;
    wrapped.restore_context=s;
    wrapped.awake.dispatch_lifecycle=dispatch;
    wrapped.awake.lifecycle_context=s;
    if (cup_boot_prefab_bind_source_resource(g,&wrapped)) return 1;
    s->owner=0;
    return 0;
}
