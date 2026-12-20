#include "cuphead_unity_objects.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_managed_string.h"
#include "cuphead_unity_name_internal.h"

/* Boot + Root Pack scene + one original player already require >256
 * identities. Retain CLR tombstones across same-arena scene changes.
 * This is a bounded initial port registry, not a general managed GC. */
#define MAX_OBJECTS 4096u
#define INDEX_SLOTS (2u*MAX_OBJECTS)
#define MAX_BATCH_SCRATCH 256u
#define MAX_AUTHORED_RECTS 256u

typedef struct {
    unsigned char *object;
    const unsigned char *name, *tag_name;
    unsigned owner;
    uint32_t type;
    unsigned alive;
    unsigned has_world_rotation;
    unsigned has_parent, parent;
    unsigned transform_kind;
    unsigned has_world_position;
    unsigned has_layer, layer;
    unsigned has_active_self, active_self;
    uint32_t world_rotation[4], world_position[3], world_scale[3];
    unsigned has_complete_world_pose, has_verified_local_pose;
    unsigned verified_monobehaviour, has_use_gui_layout, use_gui_layout;
    CupTransformPoseWords local_pose;
    uint16_t authored_rect_slot;
    uint8_t authored_behaviour_enabled; /* 0 unknown, 1 disabled, 2 enabled. */
    uint8_t current_behaviour_enabled, behaviour_dispatching;
} Entry;

static Entry entries[MAX_OBJECTS];
/* One compact store for verified original Rect rows. No heap allocation at
 * startup or per-transform 40-byte storage for ordinary 3D objects. */
static CupRectAuthoredWords authored_rects[MAX_AUTHORED_RECTS];
static unsigned authored_rect_count;
/* 0 is vacant; all other values are the stable Entry index plus one. */
static uint16_t object_index[INDEX_SLOTS];
/* An untouched bucket from a retired arena is empty in the new one. This
 * avoids a table-wide clear on the first registered component after boot. */
static uint32_t index_generation[INDEX_SLOTS];
static unsigned count;
static uint32_t epoch;

static void sync(void)
{
    uint32_t current = cup_rt_generation();
    if (current != epoch) {
        count = authored_rect_count = 0;
        epoch = current;
    }
}

static uint16_t bucket_value(unsigned bucket)
{
    return index_generation[bucket]==epoch ? object_index[bucket] : 0;
}

static unsigned find_slot(const unsigned char *object)
{
    const uintptr_t base=(uintptr_t)object >> 3;
    unsigned at=(unsigned)((base ^ (base >> 11)) * UINT32_C(2654435761)) & (INDEX_SLOTS-1u);
    /* Load never exceeds one half. No deletion: destroyed references
     * remain distinguishable from never-registered addresses. */
    for (unsigned step=0;step<INDEX_SLOTS;++step) {
        const uint16_t value=bucket_value(at);
        if (!value || entries[value-1u].object==object)
            return at;
        at=(at+1u)&(INDEX_SLOTS-1u);
    }
    __builtin_trap();
}

static unsigned find(const unsigned char *object)
{
    const uint16_t value=bucket_value(find_slot(object));
    return value ? value-1u : count;
}

/* A newer ancestor snapshot can make every derived descendant world value
 * stale. Keep authored local values and unrelated branches intact. */
static void invalidate_descendant_world(unsigned ancestor)
{
    for (unsigned n=0; n<count; ++n) {
        Entry *candidate=&entries[n];
        if (n==ancestor || candidate->type!=entries[ancestor].type ||
            !(candidate->has_complete_world_pose || candidate->has_world_rotation || candidate->has_world_position))
            continue;
        unsigned cursor=n;
        for (unsigned steps=0; steps<count && cursor<count && entries[cursor].has_parent; ++steps) {
            cursor=entries[cursor].parent;
            if (cursor==ancestor) {
                candidate->has_complete_world_pose=0;
                candidate->has_world_rotation=0;
                candidate->has_world_position=0;
                break;
            }
        }
    }
}

int cup_u_register(unsigned char *object, unsigned char *game_object)
{
    sync();
    uint32_t type = cup_rt_typeof(object);
    if (!type || !game_object || count == MAX_OBJECTS || find(object) != count)
        return 0;
    unsigned owner = find(game_object);
    if (object != game_object && (owner == count || entries[owner].owner != owner || !entries[owner].alive))
        return 0;
    Entry *entry = &entries[count];
    entry->object = object;
    entry->name = 0;
    entry->tag_name = 0;
    entry->authored_rect_slot = 0;
    entry->authored_behaviour_enabled = 0;
    entry->current_behaviour_enabled = entry->behaviour_dispatching = 0;
    entry->owner = owner;
    entry->type = type;
    entry->alive = 1;
    entry->has_world_rotation = 0;
    entry->has_parent = 0;
    entry->transform_kind = 0;
    entry->has_world_position = 0;
    entry->has_layer = 0;
    entry->has_complete_world_pose = 0;
    entry->has_verified_local_pose = 0;
    entry->has_active_self = 0;
    entry->verified_monobehaviour = 0;
    entry->has_use_gui_layout = 0;
    entry->use_gui_layout = 0;
    unsigned bucket=find_slot(object);
    object_index[bucket]=(uint16_t)(count+1u);
    index_generation[bucket]=epoch;
    ++count;
    return 1;
}

int cup_u_finalize_destroy(unsigned char *object)
{
    sync();
    unsigned idx = find(object);
    if (idx == count || !entries[idx].alive)
        return 0;
    entries[idx].alive = 0;
    if (entries[idx].owner == idx)
        for (unsigned i = 0; i < count; ++i)
            if (entries[i].owner == idx)
                entries[i].alive = 0;
    return 1;
}

unsigned cup_u_equal(unsigned char *left, unsigned char *right)
{
    sync();
    unsigned l = find(left);
    unsigned r = find(right);
    if ((left && l == count) || (right && r == count))
        __builtin_trap();
    if (!left)
        return !right || !entries[r].alive;
    if (!right)
        return !entries[l].alive;
    return left == right;
}

unsigned char *cup_u_get_component(unsigned char *self, int (*accept)(uint32_t type))
{
    sync();
    unsigned idx = find(self);
    if (idx == count || !entries[idx].alive || !accept)
        __builtin_trap();
    unsigned owner = entries[idx].owner;
    for (unsigned i = 0; i < count; ++i)
        if (i != owner && entries[i].owner == owner && entries[i].alive && accept(entries[i].type))
            return entries[i].object;
    return 0;
}

unsigned char *cup_u_get_unique_exact_component(const unsigned char *self,uint32_t type)
{
    sync();
    unsigned idx=find(self);
    if (idx==count || !entries[idx].alive || !type || type==CUP_NATIVE_GAMEOBJECT)
        return 0;
    unsigned owner=entries[idx].owner;
    unsigned char *result=0;
    for (unsigned i=0;i<count;++i)
        if (i!=owner && entries[i].owner==owner && entries[i].alive && entries[i].type==type) {
            if (result) return 0;
            result=entries[i].object;
        }
    return result;
}

int cup_u_match_registered_forest(uint32_t generation,unsigned char *const *owners,uint32_t owner_count,
    unsigned char *const *components,uint32_t component_count)
{
    sync();
    if (!generation || generation!=epoch || !owners || !components ||
        !owner_count || !component_count || owner_count>count)
        return 0;
    unsigned first=find(owners[0]);
    if (owner_count>count-first || component_count>count-first-owner_count)
        return 0;
    for (uint32_t i=0;i<owner_count;++i) {
        const Entry *e=&entries[first+i];
        if (e->object!=owners[i] || e->owner!=first+i || !e->alive || e->type!=CUP_NATIVE_GAMEOBJECT)
            return 0;
    }
    for (uint32_t i=0;i<component_count;++i) {
        const Entry *e=&entries[first+owner_count+i];
        if (e->object!=components[i] || !e->alive || e->owner<first || e->owner>=first+owner_count)
            return 0;
    }
    return 1;
}

int cup_u_read_component_gameobject(const unsigned char *component, unsigned char **out)
{
    sync();
    unsigned i = find(component);
    if (!out || i == count || !entries[i].alive || cup_rt_typeof(component) != entries[i].type)
        return 0;
    unsigned owner = entries[i].owner;
    if (owner >= count || owner == i || entries[owner].owner != owner ||
        !entries[owner].alive || entries[owner].type != CUP_NATIVE_GAMEOBJECT ||
        cup_rt_typeof(entries[owner].object) != CUP_NATIVE_GAMEOBJECT)
        return 0;
    *out = entries[owner].object;
    return 1;
}

static Entry *managed_behaviour_entry(const unsigned char *receiver)
{
    unsigned char *owner;
    if (!cup_u_read_component_gameobject(receiver,&owner))
        return 0;
    unsigned i=find(receiver);
    /* Native wrapper tags are reserved, even if the caller mislabels them. */
    if (i==count || entries[i].type<=0x02000000u || entries[i].type>=0x02f00000u)
        return 0;
    return &entries[i];
}

int cup_u_publish_monobehaviour_provenance(const unsigned char *receiver)
{
    Entry *e=managed_behaviour_entry(receiver);
    if (!e)
        return 0;
    e->verified_monobehaviour=1;
    return 1;
}

int cup_u_restore_authored_behaviour_batch(uint32_t generation,
    const CupAuthoredBehaviour *rows,uint32_t count_rows)
{
    if (!generation || cup_rt_generation()!=generation || !rows || !count_rows ||
        count_rows>MAX_BATCH_SCRATCH)
        return 0;
    Entry *proved[count_rows];
    for (uint32_t i=0;i<count_rows;++i) {
        Entry *e=managed_behaviour_entry(rows[i].component);
        if (!e || e->type!=rows[i].native_tag || rows[i].enabled>1u || e->authored_behaviour_enabled)
            return 0;
        for (uint32_t j=0;j<i;++j)
            if (e==proved[j]) return 0;
        proved[i]=e;
    }
    for (uint32_t i=0;i<count_rows;++i) {
        proved[i]->verified_monobehaviour=1;
        proved[i]->authored_behaviour_enabled=(uint8_t)(rows[i].enabled+1u);
        proved[i]->current_behaviour_enabled=proved[i]->authored_behaviour_enabled;
    }
    return 1;
}

int cup_u_read_authored_behaviour_enabled(const unsigned char *receiver,uint32_t *out)
{
    Entry *e=managed_behaviour_entry(receiver);
    if (!out || !e || !e->authored_behaviour_enabled)
        return 0;
    *out=e->authored_behaviour_enabled-1u;
    return 1;
}

int cup_u_read_current_behaviour_enabled(const unsigned char *receiver,uint32_t *out)
{
    Entry *e=managed_behaviour_entry(receiver);
    if (!out || !e || !e->current_behaviour_enabled) return 0;
    *out=e->current_behaviour_enabled-1u;
    return 1;
}

int cup_u_set_behaviour_enabled_scoped(unsigned char *receiver,uint32_t type,uint32_t enabled,
                                      CupBehaviourLifecycle invoke,void *context)
{
    Entry *e=managed_behaviour_entry(receiver);
    if (!e || e->type!=type || !e->verified_monobehaviour || !e->current_behaviour_enabled ||
        e->behaviour_dispatching || enabled>1u || !invoke) return 0;
    if (e->current_behaviour_enabled==enabled+1u) return 1;
    unsigned char *transform=cup_u_get_unique_exact_component(receiver,CUP_NATIVE_TRANSFORM);
    uint32_t active=0;
    if (!cup_u_read_transform_owner_active_in_hierarchy(transform,CUP_NATIVE_TRANSFORM,&active))
        return 0;
    e->current_behaviour_enabled=(uint8_t)(enabled+1u);
    if (!active) return 1;
    const uint32_t g=cup_rt_generation();
    e->behaviour_dispatching=1;
    const int ok=invoke(context,receiver,enabled);
    if (g!=cup_rt_generation()) return 0;
    e->behaviour_dispatching=0;
    return ok==1 && managed_behaviour_entry(receiver)==e;
}

int cup_u_set_monobehaviour_use_gui_layout(const unsigned char *receiver, uint32_t enabled)
{
    Entry *e=managed_behaviour_entry(receiver);
    if (!e || !e->verified_monobehaviour || enabled>1)
        return 0;
    e->use_gui_layout=enabled;
    e->has_use_gui_layout=1;
    return 1;
}

int cup_u_read_monobehaviour_use_gui_layout(const unsigned char *receiver, uint32_t *out)
{
    Entry *e=managed_behaviour_entry(receiver);
    if (!out || !e || !e->verified_monobehaviour || !e->has_use_gui_layout)
        return 0;
    *out=e->use_gui_layout;
    return 1;
}

/* Transform identity is supplied by scene bootstrap via the registered
 * component's actual managed type. No synthetic transform is allocated. */
unsigned char *cup_u_get_transform(unsigned char *self, uint32_t transform_type)
{
    sync();
    unsigned idx = find(self);
    if (idx == count || !entries[idx].alive || !transform_type)
        __builtin_trap();
    unsigned owner = entries[idx].owner;
    unsigned char *result = 0;
    for (unsigned i = 0; i < count; ++i) {
        if (i == owner || entries[i].owner != owner || !entries[i].alive ||
            entries[i].type != transform_type)
            continue;
        if (result)
            __builtin_trap(); /* ambiguous scene registration */
        result = entries[i].object;
    }
    if (!result)
        __builtin_trap(); /* incomplete scene, not a successful null result */
    return result;
}

static Entry *world_rotation_entry(const unsigned char *transform, uint32_t transform_type)
{
    sync();
    unsigned idx = find(transform);
    if (idx == count || entries[idx].owner == idx || !entries[idx].alive ||
        !transform_type || entries[idx].type != transform_type)
        return 0;
    return &entries[idx];
}

int cup_u_publish_transform_rotation(const unsigned char *transform, uint32_t transform_type,
                                     const uint32_t world_xyzw[4])
{
    Entry *entry = world_rotation_entry(transform, transform_type);
    if (!entry || !world_xyzw)
        return 0;
    unsigned nonzero = 0;
    for (unsigned i = 0; i < 4; ++i) {
        uint32_t magnitude = world_xyzw[i] & 0x7fffffffu;
        if (magnitude >= 0x7f800000u)
            return 0;
        nonzero |= magnitude != 0;
    }
    if (!nonzero)
        return 0;
    unsigned changed=!entry->has_world_rotation;
    for (unsigned i=0; i<4; ++i)
        changed |= entry->world_rotation[i]!=world_xyzw[i];
    if (changed)
        invalidate_descendant_world((unsigned)(entry-entries));
    for (unsigned i = 0; i < 4; ++i)
        entry->world_rotation[i] = world_xyzw[i];
    entry->has_world_rotation = 1;
    entry->has_complete_world_pose = 0;
    entry->has_verified_local_pose = 0;
    return 1;
}

int cup_u_read_transform_rotation(const unsigned char *transform, uint32_t transform_type,
                                  uint32_t world_xyzw[4])
{
    Entry *entry = world_rotation_entry(transform, transform_type);
    if (!entry || !entry->has_world_rotation || !world_xyzw)
        return 0;
    for (unsigned i = 0; i < 4; ++i)
        world_xyzw[i] = entry->world_rotation[i];
    return 1;
}

static unsigned live_component(const unsigned char *obj, uint32_t transform_type)
{
    unsigned i = find(obj);
    if (i == count || !transform_type || entries[i].type != transform_type || !entries[i].alive
        || entries[i].owner >= count || entries[i].owner == i || !entries[entries[i].owner].alive
        || entries[entries[i].owner].owner != entries[i].owner || cup_rt_typeof(obj) != transform_type)
        return count;
    return i;
}

int cup_u_publish_transform_kind(const unsigned char *transform, uint32_t kind)
{
    sync();
    unsigned i = live_component(transform, CUP_NATIVE_TRANSFORM);
    if (i == count || (kind != CUP_U_TRANSFORM_PLAIN && kind != CUP_U_TRANSFORM_RECT) ||
        (entries[i].transform_kind && entries[i].transform_kind != kind))
        return 0;
    entries[i].transform_kind = kind;
    return 1;
}

int cup_u_transform_is_plain(const unsigned char *transform)
{
    sync();
    unsigned i = live_component(transform, CUP_NATIVE_TRANSFORM);
    return i != count && entries[i].transform_kind == CUP_U_TRANSFORM_PLAIN;
}

static int parent_path_valid(unsigned i, unsigned forbidden, uint32_t transform_type)
{
    for (unsigned steps = 0; i != MAX_OBJECTS; ++steps) {
        if (steps >= count || i >= count || i == forbidden
            || live_component(entries[i].object, transform_type) != i || !entries[i].has_parent)
            return 0;
        i = entries[i].parent;
    }
    return 1;
}

static void invalidate_world_snapshots(void)
{
    // A changed parent relation alone cannot prove new world-space values.
    for (unsigned i = 0; i < count; ++i) {
        entries[i].has_world_rotation = 0;
        entries[i].has_world_position = 0;
        entries[i].has_complete_world_pose = 0;
        entries[i].has_verified_local_pose = 0;
    }
}

int cup_u_publish_transform_parent(const unsigned char *child, const unsigned char *parent,
                                   uint32_t transform_type)
{
    sync();
    unsigned c = live_component(child, transform_type);
    unsigned p = parent ? live_component(parent, transform_type) : MAX_OBJECTS;
    if (c == count || (parent && p == count) || !parent_path_valid(p, c, transform_type))
        return 0;
    if (!entries[c].has_parent || entries[c].parent != p)
        invalidate_world_snapshots();
    entries[c].parent = p;
    entries[c].has_parent = 1;
    return 1;
}

int cup_u_read_transform_parent(const unsigned char *child, uint32_t transform_type, unsigned char **out)
{
    sync();
    unsigned c = live_component(child, transform_type);
    if (!out || c == count || !parent_path_valid(c, MAX_OBJECTS, transform_type))
        return 0;
    unsigned p = entries[c].parent;
    *out = p == MAX_OBJECTS ? 0 : entries[p].object;
    return 1;
}

int cup_u_publish_gameobject_active_self(const unsigned char *owner, uint32_t active)
{
    sync();
    unsigned i = find(owner);
    if (i == count || entries[i].owner != i || !entries[i].alive || active > 1)
        return 0;
    entries[i].active_self = active;
    entries[i].has_active_self = 1;
    return 1;
}

int cup_u_read_gameobject_active_self(const unsigned char *owner, uint32_t *active)
{
    sync();
    unsigned i = find(owner);
    if (!active || i == count || entries[i].owner != i || !entries[i].alive ||
        !entries[i].has_active_self)
        return 0;
    *active = entries[i].active_self;
    return 1;
}

int cup_u_read_transform_owner_active_in_hierarchy(const unsigned char *transform,
                                                    uint32_t transform_type, uint32_t *active)
{
    sync();
    if (!active)
        return 0;
    unsigned node = live_component(transform, transform_type);
    uint32_t value = 1;
    for (unsigned steps = 0; steps < count; ++steps) {
        if (node >= count || live_component(entries[node].object, transform_type) != node ||
            !entries[node].has_parent)
            return 0;
        const Entry *owner = &entries[entries[node].owner];
        if (!owner->has_active_self)
            return 0;
        value &= owner->active_self;
        node = entries[node].parent;
        if (node == MAX_OBJECTS) {
            *active = value;
            return 1;
        }
    }
    return 0;
}

int cup_u_plan_active_self(const unsigned char *owner, uint32_t transform_type, uint32_t next_self,
                           CupActiveChange *changes, uint32_t capacity, uint32_t *change_count)
{
    sync();
    const unsigned target = find(owner);
    if (!transform_type || next_self > 1 || !change_count || (capacity && !changes) ||
        target == count || entries[target].owner != target || !entries[target].alive)
        return 0;
    CupActiveChange verified[MAX_BATCH_SCRATCH];
    unsigned n = 0;
    for (unsigned i = 0; i < count; ++i) {
        if (entries[i].owner != i || !entries[i].alive)
            continue;

        unsigned node = count;
        for (unsigned j = 0; j < count; ++j) {
            if (j == i || entries[j].owner != i || entries[j].type != transform_type ||
                !entries[j].alive)
                continue;
            if (node != count)
                return 0;
            node = j;
        }
        if (node == count)
            return 0;

        uint32_t before = 1, after = 1;
        unsigned steps = 0;
        while (node != MAX_OBJECTS) {
            if (steps++ >= count || node >= count ||
                live_component(entries[node].object, transform_type) != node ||
                !entries[node].has_parent)
                return 0;
            const unsigned game_object = entries[node].owner;
            const Entry *entry = &entries[game_object];
            if (!entry->has_active_self)
                return 0;
            before &= entry->active_self;
            after &= game_object == target ? next_self : entry->active_self;
            node = entries[node].parent;
        }
        if (before != after) {
            if (n >= capacity || n >= MAX_BATCH_SCRATCH)
                return 0;
            verified[n].owner = entries[i].object;
            verified[n].was_active_in_hierarchy = before;
            verified[n].next_active_in_hierarchy = after;
            ++n;
        }
    }
    for (unsigned i = 0; i < n; ++i)
        changes[i] = verified[i];
    *change_count = n;
    return 1;
}

unsigned char *cup_u_get_transform_parent(const unsigned char *child, uint32_t transform_type)
{
    unsigned char *out;
    if (!cup_u_read_transform_parent(child, transform_type, &out))
        __builtin_trap();
    return out;
}

int cup_u_publish_transform_hierarchy(const CupTransformBoot *rows, uint32_t count_rows,
                                      uint32_t transform_type)
{
    sync();
    if (!rows || !count_rows || count_rows > MAX_BATCH_SCRATCH)
        return 0;
    unsigned verified[MAX_BATCH_SCRATCH];
    for (uint32_t i = 0; i < count_rows; ++i) {
        unsigned found = live_component(rows[i].transform, transform_type);
        uint32_t parent = rows[i].parent_index;
        if (found == count || (parent != UINT32_MAX && parent >= i))
            return 0;
        for (uint32_t j = 0; j < i; ++j)
            if (verified[j] == found || entries[verified[j]].owner == entries[found].owner)
                return 0;
        verified[i] = found;
    }
    unsigned changed = 0;
    for (uint32_t i = 0; i < count_rows; ++i) {
        uint32_t parent = rows[i].parent_index;
        unsigned next = parent == UINT32_MAX ? MAX_OBJECTS : verified[parent];
        changed |= !entries[verified[i]].has_parent || entries[verified[i]].parent != next;
        entries[verified[i]].parent = next;
        entries[verified[i]].has_parent = 1;
    }
    if (changed)
        invalidate_world_snapshots();
    return 1;
}

int cup_u_publish_transform_world_position(const unsigned char *transform, uint32_t transform_type,
                                           const uint32_t world_xyz[3])
{
    sync();
    unsigned i = live_component(transform, transform_type);
    if (i == count || !world_xyz)
        return 0;
    for (unsigned d = 0; d < 3; ++d)
        if ((world_xyz[d] & 0x7f800000u) == 0x7f800000u)
            return 0;
    unsigned changed=!entries[i].has_world_position;
    for (unsigned d=0; d<3; ++d)
        changed |= entries[i].world_position[d]!=world_xyz[d];
    if (changed)
        invalidate_descendant_world(i);
    for (unsigned d = 0; d < 3; ++d)
        entries[i].world_position[d] = world_xyz[d];
    entries[i].has_world_position = 1;
    entries[i].has_complete_world_pose = 0;
    entries[i].has_verified_local_pose = 0;
    return 1;
}

int cup_u_read_transform_world_position(const unsigned char *transform, uint32_t transform_type,
                                        uint32_t world_xyz[3])
{
    sync();
    unsigned i = live_component(transform, transform_type);
    if (i == count || !entries[i].has_world_position || !world_xyz)
        return 0;
    for (unsigned d = 0; d < 3; ++d)
        world_xyz[d] = entries[i].world_position[d];
    return 1;
}

static int pose_vector_finite(const uint32_t *v, unsigned count_words)
{
    for (unsigned n = 0; n < count_words; ++n)
        if ((v[n] & 0x7f800000u) == 0x7f800000u)
            return 0;
    return 1;
}

static void read_world_pose(const Entry *e, CupTransformPoseWords *pose)
{
    for (unsigned n = 0; n < 3; ++n) {
        pose->position[n] = e->world_position[n];
        pose->scale[n] = e->world_scale[n];
    }
    for (unsigned n = 0; n < 4; ++n)
        pose->rotation[n] = e->world_rotation[n];
}

int cup_u_publish_complete_world_pose(const unsigned char *transform, const CupTransformPoseWords *pose)
{
    sync();
    unsigned i = live_component(transform, CUP_NATIVE_TRANSFORM);
    if (i == count || !pose || !parent_path_valid(i, MAX_OBJECTS, CUP_NATIVE_TRANSFORM) ||
        !pose_vector_finite(pose->position,3) ||
        !pose_vector_finite(pose->rotation,4) || !pose_vector_finite(pose->scale,3) ||
        !((pose->rotation[0] | pose->rotation[1] | pose->rotation[2] | pose->rotation[3]) & 0x7fffffffu))
        return 0;
    Entry *e = &entries[i];
    unsigned changed=!e->has_complete_world_pose;
    for (unsigned n=0; n<3; ++n)
        changed |= e->world_position[n]!=pose->position[n] || e->world_scale[n]!=pose->scale[n];
    for (unsigned n=0; n<4; ++n)
        changed |= e->world_rotation[n]!=pose->rotation[n];
    if (changed)
        invalidate_descendant_world(i);
    for (unsigned n = 0; n < 3; ++n) {
        e->world_position[n] = pose->position[n];
        e->world_scale[n] = pose->scale[n];
    }
    for (unsigned n = 0; n < 4; ++n)
        e->world_rotation[n] = pose->rotation[n];
    e->has_world_position = e->has_world_rotation = e->has_complete_world_pose = 1;
    e->has_verified_local_pose = e->has_parent && e->parent == MAX_OBJECTS;
    if (e->has_verified_local_pose)
        read_world_pose(e, &e->local_pose);
    return 1;
}

int cup_u_read_complete_world_pose(const unsigned char *transform, CupTransformPoseWords *pose)
{
    sync();
    unsigned i = live_component(transform, CUP_NATIVE_TRANSFORM);
    if (!pose || i == count || !entries[i].has_complete_world_pose ||
        !parent_path_valid(i, MAX_OBJECTS, CUP_NATIVE_TRANSFORM))
        return 0;
    read_world_pose(&entries[i], pose);
    return 1;
}

int cup_u_read_verified_local_pose(const unsigned char *transform, CupTransformPoseWords *pose)
{
    sync();
    unsigned i = live_component(transform, CUP_NATIVE_TRANSFORM);
    if (!pose || i == count || !entries[i].has_verified_local_pose ||
        !parent_path_valid(i, MAX_OBJECTS, CUP_NATIVE_TRANSFORM))
        return 0;
    const CupTransformPoseWords *stored = &entries[i].local_pose;
    for (unsigned n = 0; n < 3; ++n) {
        pose->position[n] = stored->position[n];
        pose->scale[n] = stored->scale[n];
    }
    for (unsigned n = 0; n < 4; ++n)
        pose->rotation[n] = stored->rotation[n];
    return 1;
}

static Entry *verified_plain_local(const unsigned char *transform)
{
    sync();
    unsigned i=live_component(transform,CUP_NATIVE_TRANSFORM);
    if (i==count || entries[i].transform_kind!=CUP_U_TRANSFORM_PLAIN ||
        !entries[i].has_verified_local_pose || !parent_path_valid(i,MAX_OBJECTS,CUP_NATIVE_TRANSFORM))
        return 0;
    return &entries[i];
}

int cup_u_read_transform_local_scale(const unsigned char *transform, uint32_t out_xyz[3])
{
    Entry *e=verified_plain_local(transform);
    if (!e || !out_xyz)
        return 0;
    for (unsigned d=0; d<3; ++d)
        out_xyz[d]=e->local_pose.scale[d];
    return 1;
}

int cup_u_apply_known_transform_local_scale(const unsigned char *transform, const uint32_t xyz[3])
{
    Entry *e=verified_plain_local(transform);
    if (!e || !xyz || !pose_vector_finite(xyz,3))
        return 0;
    unsigned changed=0;
    for (unsigned d=0; d<3; ++d)
        changed |= xyz[d]!=e->local_pose.scale[d];
    if (!changed)
        return 1;
    for (unsigned d=0; d<3; ++d)
        e->local_pose.scale[d]=xyz[d];
    e->has_complete_world_pose=0;
    invalidate_descendant_world((unsigned)(e-entries));
    return 1;
}

int cup_u_apply_known_transform_local_position(const unsigned char *transform, const uint32_t xyz[3])
{
    Entry *e=verified_plain_local(transform);
    if (!e || !xyz || !pose_vector_finite(xyz,3))
        return 0;
    unsigned changed=0;
    for (unsigned d=0; d<3; ++d)
        changed |= xyz[d]!=e->local_pose.position[d];
    if (!changed)
        return 1;
    for (unsigned d=0; d<3; ++d)
        e->local_pose.position[d]=xyz[d];
    e->has_world_position=e->has_complete_world_pose=0;
    invalidate_descendant_world((unsigned)(e-entries));
    return 1;
}

static int exact_identity(const CupTransformPoseWords *pose)
{
    for (unsigned n = 0; n < 3; ++n)
        if (pose->position[n] != 0 || pose->rotation[n] != 0 || pose->scale[n] != 0x3f800000u)
            return 0;
    return pose->rotation[3] == 0x3f800000u;
}

static int prepare_identity_reparent(const unsigned char *child,const unsigned char *parent,
    unsigned *child_index,unsigned *parent_index)
{
    const uint32_t type=CUP_NATIVE_TRANSFORM;
    const unsigned c=live_component(child,type),p=live_component(parent,type);
    if (c==count || p==count || !parent_path_valid(p,c,type) ||
        !entries[c].has_parent || entries[c].parent!=MAX_OBJECTS || !entries[c].has_complete_world_pose ||
        entries[c].transform_kind!=CUP_U_TRANSFORM_PLAIN ||
        entries[p].transform_kind!=CUP_U_TRANSFORM_PLAIN)
        return 0;
    for (unsigned ancestor=p;ancestor!=MAX_OBJECTS;ancestor=entries[ancestor].parent) {
        const Entry *e=&entries[ancestor];
        CupTransformPoseWords current;
        if (e->transform_kind!=CUP_U_TRANSFORM_PLAIN || !e->has_complete_world_pose ||
            !e->has_verified_local_pose || !exact_identity(&e->local_pose))
            return 0;
        read_world_pose(e,&current);
        if (!exact_identity(&current))
            return 0;
    }
    *child_index=c;
    *parent_index=p;
    return 1;
}

int cup_u_reparent_leaf_into_identity(const unsigned char *child,const unsigned char *parent)
{
    sync();
    unsigned c,p;
    if (!prepare_identity_reparent(child,parent,&c,&p)) return 0;
    for (unsigned i=0;i<count;++i) {
        if (!entries[i].alive || entries[i].owner==i || entries[i].type!=CUP_NATIVE_TRANSFORM)
            continue;
        if (!entries[i].has_parent || entries[i].parent==c)
            return 0;
    }
    Entry *e=&entries[c];
    read_world_pose(e,&e->local_pose);
    e->has_verified_local_pose=1;
    e->parent=p;
    return 1;
}

/* Prove the live registry and exact component vector form the same closure.
 * Root local already equals world; identity insertion therefore needs no pose
 * rewrite or derivation, including for descendants without world snapshots. */
int cup_u_reparent_subtree_into_identity(const unsigned char *child,const unsigned char *parent,
    const unsigned char *const *components,uint32_t component_count)
{
    sync();
    unsigned c,p,verified=0;
    if (!components || !component_count || component_count>CUP_U_IDENTITY_SUBTREE_MAX_COMPONENTS ||
        !prepare_identity_reparent(child,parent,&c,&p))
        return 0;
    const Entry *root=&entries[c];
    if (!root->has_verified_local_pose) return 0;
    CupTransformPoseWords world;
    read_world_pose(root,&world);
    for (unsigned k=0;k<3;++k)
        if (world.position[k]!=root->local_pose.position[k] || world.scale[k]!=root->local_pose.scale[k])
            return 0;
    for (unsigned k=0;k<4;++k)
        if (world.rotation[k]!=root->local_pose.rotation[k]) return 0;

    for (unsigned i=0;i<count;++i) {
        const Entry *e=&entries[i];
        if (!e->alive || e->owner==i || e->type!=CUP_NATIVE_TRANSFORM) continue;
        unsigned ancestor=i;
        for (unsigned depth=0;ancestor!=c && ancestor!=MAX_OBJECTS;++depth) {
            if (depth>=count || ancestor>=count || !entries[ancestor].has_parent ||
                !entries[ancestor].alive || entries[ancestor].type!=CUP_NATIVE_TRANSFORM)
                return 0;
            ancestor=entries[ancestor].parent;
        }
        if (ancestor!=c) continue;
        if (e->transform_kind!=CUP_U_TRANSFORM_PLAIN || !e->has_verified_local_pose ||
            e->owner>=count || !entries[e->owner].alive || !entries[e->owner].has_active_self)
            return 0;
        for (unsigned j=0;j<count;++j) {
            const Entry *member=&entries[j];
            if (!member->alive || member->owner!=e->owner || j==e->owner) continue;
            unsigned matches=0;
            for (unsigned k=0;k<component_count;++k)
                matches+=components[k]==member->object;
            if (matches!=1 || ++verified>component_count) return 0;
        }
    }
    if (verified!=component_count) return 0;
    entries[c].parent=p;
    return 1;
}

int cup_u_register_scene_forest_with_rects(const CupPrefabOwnerBoot *owners, uint32_t owner_count,
    const CupPrefabComponentBoot *components, uint32_t component_count, uint32_t expected_roots,
    const unsigned char *const *owner_names,const CupRectAuthoredWords *const *rects)
{
    sync();
    if (!owners || !components || !expected_roots || expected_roots > owner_count ||
        owner_count > MAX_OBJECTS-count || component_count < owner_count ||
        component_count > MAX_OBJECTS-count-owner_count)
        return 0;
    uint32_t roots=0,rect_count=0;
    for (uint32_t i = 0; i < owner_count; ++i) {
        const CupPrefabOwnerBoot *row = &owners[i];
        const CupTransformPoseWords *pose = row->authored_local_pose;
        if (cup_rt_typeof(row->owner) != CUP_NATIVE_GAMEOBJECT || find(row->owner) != count ||
            cup_rt_typeof(row->transform) != CUP_NATIVE_TRANSFORM || find(row->transform) != count ||
            (owner_names && cup_rt_typeof(owner_names[i]) != CUP_MANAGED_STRING_TAG) ||
            row->active_self > 1 || row->layer >= 32 ||
            (row->parent_owner_index != UINT32_MAX && row->parent_owner_index >= i) ||
            (row->transform_kind != CUP_U_TRANSFORM_PLAIN && row->transform_kind != CUP_U_TRANSFORM_RECT) ||
            !pose || !pose_vector_finite(pose->position,3) || !pose_vector_finite(pose->rotation,4) ||
            !pose_vector_finite(pose->scale,3) ||
            !((pose->rotation[0] | pose->rotation[1] | pose->rotation[2] | pose->rotation[3]) & 0x7fffffffu))
            return 0;
        if (rects) {
            const CupRectAuthoredWords *rect=rects[i];
            if ((rect!=0)!=(row->transform_kind==CUP_U_TRANSFORM_RECT)) return 0;
            if (rect) {
                if (++rect_count>MAX_AUTHORED_RECTS-authored_rect_count) return 0;
                for (unsigned pair=0;pair<5u;++pair)
                    if (!pose_vector_finite((*rect)[pair],2u)) return 0;
            }
        }
        if (row->parent_owner_index == UINT32_MAX)
            ++roots;
        for (uint32_t j = 0; j < i; ++j)
            if (row->owner == owners[j].owner || row->transform == owners[j].transform)
                return 0;
    }
    if (roots != expected_roots)
        return 0;
    uint32_t transforms = 0;
    for (uint32_t i = 0; i < component_count; ++i) {
        const CupPrefabComponentBoot *row = &components[i];
        uint32_t type = cup_rt_typeof(row->component);
        if (row->owner_index >= owner_count || (i > 0 && components[i-1].owner_index > row->owner_index) ||
            !type || type == CUP_NATIVE_GAMEOBJECT || find(row->component) != count)
            return 0;
        for (uint32_t j = 0; j < i; ++j)
            if (row->component == components[j].component)
                return 0;
        if (type == CUP_NATIVE_TRANSFORM) {
            if (row->component != owners[row->owner_index].transform)
                return 0;
            ++transforms;
        }
    }
    if (transforms != owner_count)
        return 0;

    // No allocation or external callbacks after this preflight; the live
    // arena and registry stay in one generation during structural commit.
    unsigned first = count;
    for (uint32_t i = 0; i < owner_count; ++i) {
        if (!cup_u_register(owners[i].owner,owners[i].owner))
            __builtin_trap();
        entries[first+i].active_self = owners[i].active_self;
        entries[first+i].has_active_self = 1;
        entries[first+i].layer = owners[i].layer;
        entries[first+i].has_layer = 1;
        if (owner_names)
            entries[first+i].name = owner_names[i];
    }
    for (uint32_t i = 0; i < component_count; ++i)
        if (!cup_u_register(components[i].component,owners[components[i].owner_index].owner))
            __builtin_trap();
    for (uint32_t i = 0; i < owner_count; ++i) {
        const CupPrefabOwnerBoot *row = &owners[i];
        Entry *transform = &entries[find(row->transform)];
        transform->transform_kind = row->transform_kind;
        transform->parent = row->parent_owner_index == UINT32_MAX ? MAX_OBJECTS
                          : find(owners[row->parent_owner_index].transform);
        transform->has_parent = 1;
        const CupTransformPoseWords *src = row->authored_local_pose;
        for (unsigned n = 0; n < 3; ++n) {
            transform->local_pose.position[n] = src->position[n];
            transform->local_pose.scale[n] = src->scale[n];
        }
        for (unsigned n = 0; n < 4; ++n)
            transform->local_pose.rotation[n] = src->rotation[n];
        transform->has_verified_local_pose = 1;
        if (rects && rects[i]) {
            for (unsigned pair=0;pair<5u;++pair)
                for (unsigned axis=0;axis<2u;++axis)
                    authored_rects[authored_rect_count][pair][axis]=(*rects[i])[pair][axis];
            transform->authored_rect_slot=(uint16_t)++authored_rect_count;
        }
    }
    return 1;
}

int cup_u_read_authored_rect(const unsigned char *transform,CupRectAuthoredWords *out)
{
    sync();
    unsigned i=live_component(transform,CUP_NATIVE_TRANSFORM);
    if (!out || i==count || entries[i].transform_kind!=CUP_U_TRANSFORM_RECT ||
        !entries[i].authored_rect_slot || entries[i].authored_rect_slot>authored_rect_count ||
        !parent_path_valid(i,MAX_OBJECTS,CUP_NATIVE_TRANSFORM))
        return 0;
    const uint32_t (*words)[2]=authored_rects[entries[i].authored_rect_slot-1u];
    for (unsigned pair=0;pair<5u;++pair)
        for (unsigned axis=0;axis<2u;++axis)
            (*out)[pair][axis]=words[pair][axis];
    return 1;
}

int cup_u_register_scene_forest_with_names(const CupPrefabOwnerBoot *owners,uint32_t owner_count,
    const CupPrefabComponentBoot *components,uint32_t component_count,uint32_t expected_roots,
    const unsigned char *const *owner_names)
{
    return cup_u_register_scene_forest_with_rects(owners,owner_count,components,component_count,
        expected_roots,owner_names,0);
}

int cup_u_register_scene_forest(const CupPrefabOwnerBoot *owners, uint32_t owner_count,
    const CupPrefabComponentBoot *components, uint32_t component_count, uint32_t expected_roots)
{
    return cup_u_register_scene_forest_with_names(owners,owner_count,components,component_count,expected_roots,0);
}

int cup_u_register_prefab_structure(const CupPrefabOwnerBoot *owners, uint32_t owner_count,
    const CupPrefabComponentBoot *components, uint32_t component_count)
{
    return cup_u_register_scene_forest(owners,owner_count,components,component_count,1);
}

int cup_u_set_gameobject_layer(const unsigned char *object, uint32_t layer)
{
    sync();
    unsigned i = find(object);
    if (i == count || !entries[i].alive || entries[i].owner != i || layer >= 32)
        return 0;
    entries[i].layer = layer;
    entries[i].has_layer = 1;
    return 1;
}

int cup_u_read_gameobject_layer(const unsigned char *object, uint32_t *layer)
{
    sync();
    unsigned i = find(object);
    if (i == count || !entries[i].alive || entries[i].owner != i || !layer || !entries[i].has_layer)
        return 0;
    *layer = entries[i].layer;
    return 1;
}

int cup_u_register_named_gameobject(unsigned char *owner, unsigned char *transform,
                                    const unsigned char *name)
{
    sync();
    if (count > MAX_OBJECTS - 2 || cup_rt_typeof(owner) != CUP_NATIVE_GAMEOBJECT
        || cup_rt_typeof(transform) != CUP_NATIVE_TRANSFORM
        || cup_rt_typeof(name) != CUP_MANAGED_STRING_TAG
        || find(owner) != count || find(transform) != count)
        return 0;
    unsigned i = count;
    if (!cup_u_register(owner, owner) || !cup_u_register(transform, owner))
        __builtin_trap(); /* Single-threaded preflight proved both inserts. */
    entries[i].name = name;
    entries[i + 1].transform_kind = CUP_U_TRANSFORM_PLAIN;
    entries[i + 1].parent = MAX_OBJECTS;
    entries[i + 1].has_parent = 1;
    return 1;
}

/* Component.name and GameObject.name share the actual live owner name,
 * not a second per-component string (Unity 2017 Object.name API). This
 * narrow native bridge is used only at the authenticated LevelInit call.
 * A source-enrolled controller is already attached before LevelInit.
 * https://docs.unity3d.com/2017.4/Documentation/ScriptReference/Object-name.html */
static int commit_component_object_name(const unsigned char *receiver, const unsigned char *name)
{
    unsigned char *owner;
    if (cup_rt_typeof(name)!=CUP_MANAGED_STRING_TAG || !cup_u_read_component_gameobject(receiver,&owner))
        return 0;
    const unsigned i=find(owner);
    if (i==count)
        return 0;
    entries[i].name=name;
    return 1;
}

int cup_u_commit_player_controller_object_name(const unsigned char *receiver, const unsigned char *name)
{
    const uint32_t type=cup_rt_typeof(receiver);
    return (type==0x02000a1du || type==0x02000a99u || type==0x020009ddu) &&
        commit_component_object_name(receiver,name);
}

int cup_u_commit_death_effect_object_name(const unsigned char *receiver,const unsigned char *name)
{
    return cup_rt_typeof(receiver)==0x02000a09u && commit_component_object_name(receiver,name);
}

int cup_u_commit_boot_gameobject_name(const unsigned char *owner,const unsigned char *name)
{
    sync();
    const unsigned i=find(owner);
    if (cup_rt_typeof(name)!=CUP_MANAGED_STRING_TAG || i==count || !entries[i].alive ||
        entries[i].owner!=i || entries[i].type!=CUP_NATIVE_GAMEOBJECT)
        return 0;
    entries[i].name=name;
    return 1;
}

int cup_u_read_named_gameobject(const unsigned char *owner, const unsigned char **name)
{
    sync();
    unsigned i = find(owner);
    if (!name || i == count || !entries[i].alive || entries[i].owner != i
        || entries[i].type != CUP_NATIVE_GAMEOBJECT
        || cup_rt_typeof(entries[i].name) != CUP_MANAGED_STRING_TAG)
        return 0;
    *name = entries[i].name;
    return 1;
}

int cup_u_store_verified_owner_tag(const unsigned char *owner, const unsigned char *name)
{
    sync();
    unsigned i = find(owner);
    if (i == count || !entries[i].alive || entries[i].owner != i
        || cup_rt_typeof(name) != CUP_MANAGED_STRING_TAG)
        return 0;
    entries[i].tag_name = name;
    return 1;
}

int cup_u_read_gameobject_tag(const unsigned char *owner, const unsigned char **name)
{
    sync();
    unsigned i = find(owner);
    if (!name || i == count || !entries[i].alive || entries[i].owner != i
        || cup_rt_typeof(entries[i].tag_name) != CUP_MANAGED_STRING_TAG)
        return 0;
    *name = entries[i].tag_name;
    return 1;
}

int cup_u_is_registered_gameobject(const unsigned char *object, uint32_t type)
{
    sync();
    unsigned i = find(object);
    return i != count && entries[i].alive && entries[i].owner == i && entries[i].type == type
        && cup_rt_typeof(object) == type;
}

int cup_u_is_registered_component(const unsigned char *object, uint32_t type)
{
    sync();
    return live_component(object, type) != count;
}

int cup_u_is_known_object(const unsigned char *object,uint32_t type)
{
    sync();
    unsigned i=find(object);
    return i<count && entries[i].type==type && cup_rt_typeof(object)==type;
}

int cup_u_is_known_component(const unsigned char *object, uint32_t type)
{
    sync();
    unsigned i = find(object);
    uint32_t payload;
    if (i == count || entries[i].type != type || entries[i].owner == i
        || entries[i].owner >= count || !cup_rt_read_payload_size(object, type, &payload))
        return 0;
    unsigned owner = entries[i].owner;
    return entries[owner].owner == owner && entries[owner].type == CUP_NATIVE_GAMEOBJECT
        && cup_rt_read_payload_size(entries[owner].object, CUP_NATIVE_GAMEOBJECT, &payload);
}
