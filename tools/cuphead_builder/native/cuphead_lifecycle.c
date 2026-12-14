#include "cuphead_lifecycle.h"

static int live(const CupLcWorld *w)
{
    return w && w->records && w->generation && w->generation == cup_rt_generation()
           && w->count <= w->capacity && w->capacity <= CUP_LC_MAX_RECORDS;
}

int cup_lc_init(CupLcWorld *w, CupLcRecord *records, uint32_t capacity)
{
    uint32_t gen = cup_rt_generation();
    if (!w || w->depth || !gen || !records || !capacity || capacity > CUP_LC_MAX_RECORDS
        || (w->generation == gen && w->count))
        return 0;
    w->records = records;
    w->capacity = capacity;
    w->count = w->depth = w->plan_count = 0;
    w->generation = gen;
    w->entries = 0;
    w->plans = 0;
    return 1;
}

static uint32_t find_record(const CupLcWorld *w, const unsigned char *object)
{
    if (!live(w) || !object)
        return CUP_LC_ROOT;
    for (uint32_t i = 0; i < w->count; ++i)
        if (w->records[i].object == object)
            return i;
    return CUP_LC_ROOT;
}

/* The phase flag is set before invoking the corresponding callback. This
 * prevents duplicate Awake/Start when callbacks synchronously instantiate
 * another graph or alter activity. Only per-object Awake-before-OnEnable
 * is relied on; the row order is a deterministic engine policy, not a
 * claim about arbitrary cross-object Unity ordering. */
static int reconcile(CupLcWorld *w)
{
    if (!live(w) || w->depth >= CUP_LC_MAX_DEPTH)
        return 0;
    ++w->depth;
    uint32_t limit = w->count;
    for (uint32_t i = 0; i < limit; ++i) {
        CupLcRecord *r = &w->records[i];
        r->effective = r->active_self &&
            (r->parent == CUP_LC_ROOT || w->records[r->parent].effective);
    }
    for (uint32_t i = 0; i < limit; ++i) {
        CupLcRecord *r = &w->records[i];
        if (!r->effective || r->awake)
            continue;
        r->awake = r->awake_running = 1;
        if (r->callbacks && r->callbacks->awake)
            r->callbacks->awake(r->object);
        if (!live(w))
            goto invalid;
        r->awake_running = 0;
    }
    for (uint32_t i = 0; i < limit; ++i) {
        CupLcRecord *r = &w->records[i];
        int want = r->effective && r->enabled && r->awake && !r->awake_running;
        if (want == r->on_enabled)
            continue;
        r->on_enabled = (uint8_t)want;
        if (r->callbacks) {
            CupLcCallback cb = want ? r->callbacks->on_enable : r->callbacks->on_disable;
            if (cb)
                cb(r->object);
        }
        if (!live(w))
            goto invalid;
    }
    --w->depth;
    return 1;
invalid:
    --w->depth;
    return 0;
}

static int valid_plan(const CupRtPrototype *entry, const CupLcPlan *plan)
{
    if (!entry->graph || !entry->graph->nodes || !plan->nodes || !plan->count
        || plan->count != entry->graph->node_count || plan->count > CUP_RT_GRAPH_NODES)
        return 0;
    for (uint32_t i = 0; i < plan->count; ++i) {
        const CupLcNode *n = &plan->nodes[i];
        if (n->type != entry->graph->nodes[i].type ||
            (n->parent != CUP_LC_ROOT && n->parent >= i) ||
            n->active_self > 1 || n->enabled > 1)
            return 0;
    }
    return 1;
}

static unsigned char *factory(void *ctx, const CupRtPrototype *entry)
{
    CupLcWorld *w = ctx;
    if (!live(w) || w->depth >= CUP_LC_MAX_DEPTH)
        return 0;
    uint32_t p = 0;
    while (p < w->plan_count && &w->entries[p] != entry)
        ++p;
    if (p == w->plan_count)
        return 0;
    const CupLcPlan *plan = &w->plans[p];
    if (plan->count > w->capacity - w->count || !valid_plan(entry, plan))
        return 0;
    unsigned char *objects[CUP_RT_GRAPH_NODES];
    unsigned char *result = cup_rt_clone_graph_into(entry->graph, objects, CUP_RT_GRAPH_NODES);
    if (!result)
        return 0;
    uint32_t first = w->count;
    for (uint32_t i = 0; i < plan->count; ++i) {
        const CupLcNode *n = &plan->nodes[i];
        CupLcRecord *r = &w->records[first + i];
        r->object = objects[i];
        r->callbacks = n->callbacks;
        r->parent = n->parent == CUP_LC_ROOT ? CUP_LC_ROOT : first + n->parent;
        r->active_self = n->active_self;
        r->enabled = n->enabled;
        r->effective = r->awake = r->awake_running = r->on_enabled = r->started = 0;
    }
    /* Commit every node and its fixed-up references before the first Awake.
     * Once callbacks run their effects are observable; do not promise rollback
     * of an arbitrary script. A generation change during a callback fails closed. */
    w->count += plan->count;
    return reconcile(w) ? result : 0;
}

int cup_lc_bind_prototypes(CupLcWorld *w, const CupRtPrototype *entries,
                           const CupLcPlan *plans, uint32_t count)
{
    if (!live(w) || w->depth || w->count || !count || count > CUP_RT_GRAPH_NODES
        || !entries || !plans)
        return 0;
    for (uint32_t i = 0; i < count; ++i)
        if (!valid_plan(&entries[i], &plans[i]))
            return 0;
    if (!cup_rt_bind_prototypes_with_factory(entries, count, factory, w))
        return 0;
    w->entries = entries;
    w->plans = plans;
    w->plan_count = count;
    return 1;
}

static int set_flag(CupLcWorld *w, unsigned char *object, int value, int enabled)
{
    uint32_t i = find_record(w, object);
    if (i == CUP_LC_ROOT || (value != 0 && value != 1))
        return 0;
    uint8_t *flag = enabled ? &w->records[i].enabled : &w->records[i].active_self;
    if (*flag == value)
        return 1;
    if (w->depth >= CUP_LC_MAX_DEPTH)
        return 0;
    *flag = (uint8_t)value;
    return reconcile(w);
}

int cup_lc_set_active(CupLcWorld *w, unsigned char *object, int active)
{
    return set_flag(w, object, active, 0);
}
int cup_lc_set_enabled(CupLcWorld *w, unsigned char *object, int enabled)
{
    return set_flag(w, object, enabled, 1);
}
int cup_lc_is_active(const CupLcWorld *w, const unsigned char *object)
{
    uint32_t i = find_record(w, object);
    return i != CUP_LC_ROOT && w->records[i].effective;
}

int cup_lc_step(CupLcWorld *w, uint32_t fixed_steps)
{
    if (!live(w) || w->depth || fixed_steps > CUP_LC_MAX_FIXED_STEPS)
        return 0;
    /* Snapshot the admission frontier. Callbacks may instantiate new graphs,
     * but those nodes cannot receive Start or frame ticks until the next frame. */
    ++w->depth;
    uint32_t limit = w->count;
    for (uint32_t i = 0; i < limit; ++i) {
        CupLcRecord *r = &w->records[i];
        if (!r->on_enabled || r->started || !r->effective)
            continue;
        r->started = 1;
        if (r->callbacks && r->callbacks->start)
            r->callbacks->start(r->object);
        if (!live(w))
            goto invalid;
    }
    for (uint32_t tick = 0; tick <= fixed_steps; ++tick) {
        for (uint32_t i = 0; i < limit; ++i) {
            CupLcRecord *r = &w->records[i];
            if (!r->on_enabled || !r->started || !r->effective || !r->callbacks)
                continue;
            CupLcCallback cb = tick < fixed_steps ? r->callbacks->fixed_update : r->callbacks->update;
            if (cb)
                cb(r->object);
            if (!live(w))
                goto invalid;
        }
    }
    --w->depth;
    return 1;
invalid:
    --w->depth;
    return 0;
}
