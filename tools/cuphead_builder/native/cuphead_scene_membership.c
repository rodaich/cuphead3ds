#include "cuphead_scene_membership.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

/* The persistent startup prefab (207) and Root Pack (153) coexist. */
enum { CAPACITY=512 };
typedef struct {
    CupSceneComponentRow row;
    const unsigned char *root, *owner;
} Member;
static Member members[CAPACITY];
static CupSceneComponentRow candidates[CAPACITY], ordered[CAPACITY];
static uint32_t used, scene_generation, observed_root_count, world_revision, world_epoch, persistent_count;
static const unsigned char *observed_roots[CAPACITY], *persistent_roots[CAPACITY];
static int complete, enumerating;
static CupSceneMembershipOrder ordering;
static void *order_context;

static int current(uint32_t generation)
{
    return generation && generation==scene_generation && generation==cup_rt_generation();
}

int cup_u_scene_membership_open(uint32_t generation, CupSceneMembershipOrder order, void *context)
{
    if (enumerating || !generation || generation!=cup_rt_generation()
        || generation==scene_generation || (!order && context))
        return 0;
    scene_generation=generation;
    ordering=order;
    order_context=context;
    used=0;
    observed_root_count=0;
    persistent_count=0;
    world_revision=0;
    world_epoch=0;
    complete=0;
    return 1;
}

int cup_u_scene_membership_set_complete(uint32_t generation, int state)
{
    if (enumerating || !current(generation) || (state!=0 && state!=1))
        return 0;
    complete=state;
    return 1;
}

static int component_matches(const CupSceneMembershipComponent *r)
{
    unsigned char *owner=0;
    const uint32_t tag=cup_rt_typeof(r->component);
    return r->excluded_by_dontsave<=1 && cup_u_is_registered_component(r->component,tag)
        && cup_u_read_component_gameobject(r->component,&owner)
        && cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM)==r->transform
        && cup_u_is_registered_component(r->transform,CUP_NATIVE_TRANSFORM);
}

static int in_table(const CupSceneMembershipComponent *rows, uint32_t count,
    const unsigned char *object)
{
    for (uint32_t i=0; i<count; ++i)
        if (rows[i].component==object)
            return 1;
    return 0;
}

static int ancestry_matches(const CupSceneMembershipComponent *rows, uint32_t count,
    const unsigned char *transform, const unsigned char *root)
{
    unsigned char *parent=0;
    for (uint32_t depth=0; depth<count; ++depth) {
        if (!in_table(rows,count,transform)
            || !cup_u_read_transform_parent(transform,CUP_NATIVE_TRANSFORM,&parent))
            return 0;
        if (transform==root)
            return parent==0;
        if (!parent)
            return 0;
        transform=parent;
    }
    return 0;
}

static int validate_root(const unsigned char *root,
    const CupSceneMembershipComponent *components,uint32_t count)
{
    if (!root || !components || !count || count>CAPACITY || !in_table(components,count,root))
        return 0;
    for (uint32_t i=0;i<count;++i) {
        const CupSceneMembershipComponent *r=&components[i];
        if (!component_matches(r) || !ancestry_matches(components,count,r->transform,root))
            return 0;
        for (uint32_t j=0;j<i;++j)
            if (r->component==components[j].component)
                return 0;
    }
    return 1;
}

static void write_members(Member *destination,const unsigned char *root,
    const CupSceneMembershipComponent *components,uint32_t count)
{
    for (uint32_t i=0;i<count;++i) {
        const CupSceneMembershipComponent *r=&components[i];
        Member *m=&destination[i];
        unsigned char *owner=0;
        (void)cup_u_read_component_gameobject(r->component,&owner);
        m->root=root;
        m->owner=owner;
        m->row.component=r->component;
        m->row.transform=r->transform;
        m->row.loaded_scene_instance=1;
        m->row.excluded_by_dontsave=r->excluded_by_dontsave;
    }
}

static int persistent_slot(const unsigned char *root)
{
    for (uint32_t i=0;i<persistent_count;++i)
        if (persistent_roots[i]==root)
            return (int)i;
    return -1;
}

static int observed_slot(const unsigned char *root)
{
    for (uint32_t i=0;i<observed_root_count;++i)
        if (observed_roots[i]==root)
            return (int)i;
    return -1;
}

static void forget_observed_root(const unsigned char *root)
{
    const int slot=observed_slot(root);
    if (slot<0)
        return;
    for (uint32_t i=(uint32_t)slot+1u;i<observed_root_count;++i)
        observed_roots[i-1u]=observed_roots[i];
    --observed_root_count;
}

int cup_u_scene_membership_is_persistent(uint32_t generation,unsigned char *game_object)
{
    if (enumerating || !current(generation) ||
        !cup_u_is_registered_gameobject(game_object,CUP_NATIVE_GAMEOBJECT))
        return 0;
    unsigned char *root=cup_u_get_transform(game_object,CUP_NATIVE_TRANSFORM),*parent=0;
    return root && persistent_slot(root)>=0 &&
           cup_u_read_transform_parent(root,CUP_NATIVE_TRANSFORM,&parent) && parent==0;
}

uint32_t cup_u_scene_membership_world_revision(uint32_t generation)
{
    return !enumerating && current(generation) ? world_revision : 0;
}

uint32_t cup_u_scene_membership_world_epoch(uint32_t generation)
{
    return !enumerating && current(generation) ? world_epoch : 0;
}

int cup_u_scene_membership_mark_persistent(uint32_t generation,const unsigned char *game_object)
{
    if (enumerating || !current(generation) || world_revision==UINT32_MAX ||
        !cup_u_is_registered_gameobject(game_object,CUP_NATIVE_GAMEOBJECT))
        return 0;
    const unsigned char *root=cup_u_get_transform((unsigned char *)game_object,CUP_NATIVE_TRANSFORM);
    unsigned char *parent=0;
    if (!root || !cup_u_read_transform_parent(root,CUP_NATIVE_TRANSFORM,&parent) || parent)
        return 0;
    for (uint32_t i=0;i<used;++i)
        if (members[i].root==root && members[i].row.component==root) {
            if (persistent_slot(root)>=0)
                return 1;
            if (persistent_count>=CAPACITY)
                return 0;
            persistent_roots[persistent_count++]=root;
            forget_observed_root(root);
            if (world_revision)
                ++world_revision;
            return 1;
        }
    return 0;
}

int cup_u_scene_membership_admit(uint32_t generation, const unsigned char *root,
    const CupSceneMembershipComponent *components, uint32_t count)
{
    if (enumerating || !current(generation) || world_revision==UINT32_MAX || count>CAPACITY-used
        || !validate_root(root,components,count))
        return 0;
    for (uint32_t i=0;i<used;++i)
        if (root==members[i].root || in_table(components,count,members[i].row.component))
            return 0;
    write_members(members+used,root,components,count);
    used+=count;
    if (world_revision)
        ++world_revision;
    /* The new root has no observed slot. Keep the existing receipt but
       withhold root enumeration until it leaves the active scene again. */
    return 1;
}

static int check_new_world(const CupSceneWorldRoot *roots,uint32_t count,uint32_t available)
{
    if (!roots || !count || count>CAPACITY)
        return 0;
    /* Never expose part of a replacement if any row fails. */
    for (uint32_t i=0;i<count;++i) {
        const CupSceneWorldRoot *r=&roots[i];
        if (r->count>available || !validate_root(r->root,r->components,r->count))
            return 0;
        for (uint32_t j=0;j<i;++j) {
            if (r->root==roots[j].root)
                return 0;
            for (uint32_t k=0;k<r->count;++k)
                if (in_table(roots[j].components,roots[j].count,r->components[k].component))
                    return 0;
        }
        available-=r->count;
    }
    return 1;
}

static void commit_world(uint32_t generation,const CupSceneWorldRoot *roots,
    uint32_t count,uint32_t offset,CupSceneMembershipOrder order,void *context)
{
    for (uint32_t i=0;i<count;++i) {
        write_members(members+offset,roots[i].root,roots[i].components,roots[i].count);
        observed_roots[i]=roots[i].root;
        offset+=roots[i].count;
    }
    used=offset;
    observed_root_count=count;
    ordering=order;
    order_context=context;
    scene_generation=generation;
    complete=1;
}

int cup_u_scene_membership_publish_world(uint32_t generation,const CupSceneWorldRoot *roots,
    uint32_t root_count,CupSceneMembershipOrder order,void *context)
{
    if (enumerating || !generation || generation!=cup_rt_generation() ||
        generation==scene_generation || !order || !check_new_world(roots,root_count,CAPACITY))
        return 0;
    persistent_count=0;
    world_revision=1;
    world_epoch=1;
    commit_world(generation,roots,root_count,0,order,context);
    return 1;
}

static int retained_ancestry(const Member *member)
{
    const unsigned char *current_transform=member->row.transform;
    for (uint32_t depth=0;depth<used;++depth) {
        unsigned char *parent=0;
        int same_tree=0;
        for (uint32_t k=0;k<used;++k)
            if (members[k].row.component==current_transform && members[k].root==member->root) {
                same_tree=1;
                break;
            }
        if (!same_tree || !cup_u_read_transform_parent(current_transform,CUP_NATIVE_TRANSFORM,&parent))
            return 0;
        if (current_transform==member->root)
            return parent==0;
        if (!parent)
            return 0;
        current_transform=parent;
    }
    return 0;
}

int cup_u_scene_membership_replace_world(uint32_t generation,uint32_t revision,
    const CupSceneWorldRoot *roots,uint32_t root_count,CupSceneMembershipOrder order,void *context)
{
    if (enumerating || !current(generation) || !revision || revision!=world_revision ||
        revision==UINT32_MAX || !order || !roots || !root_count || root_count>CAPACITY)
        return 0;
    uint32_t retained=0;
    for (uint32_t i=0;i<used;++i) {
        const Member *m=&members[i];
        if (persistent_slot(m->root)>=0) {
            const CupSceneMembershipComponent row={m->row.component,m->row.transform,m->row.excluded_by_dontsave};
            if (!component_matches(&row) || !retained_ancestry(m))
                return 0;
            ++retained;
        } else {
            uint32_t tag=cup_rt_typeof(m->row.component);
            if (!cup_u_is_known_component(m->row.component,tag) ||
                cup_u_is_registered_component(m->row.component,tag) ||
                cup_rt_typeof(m->owner)!=CUP_NATIVE_GAMEOBJECT ||
                cup_u_is_registered_gameobject(m->owner,CUP_NATIVE_GAMEOBJECT))
                return 0;
        }
    }
    if (!check_new_world(roots,root_count,CAPACITY-retained))
        return 0;
    for (uint32_t i=0;i<root_count;++i)
        for (uint32_t j=0;j<used;++j)
            if (in_table(roots[i].components,roots[i].count,members[j].row.component))
                return 0;
    uint32_t offset=0;
    for (uint32_t i=0;i<used;++i)
        if (persistent_slot(members[i].root)>=0)
            members[offset++]=members[i];
    ++world_revision;
    ++world_epoch; /* Never wraps: epoch <= revision, checked above. */
    commit_world(generation,roots,root_count,offset,order,context);
    return 1;
}

int cup_u_scene_membership_copy_roots(uint32_t generation,unsigned char **output,
    uint32_t capacity,uint32_t *count)
{
    if (enumerating || !current(generation) || !complete || !output || !count
        || !observed_root_count || capacity<observed_root_count)
        return 0;
    for (uint32_t i=0;i<used;++i) {
        const Member *m=&members[i];
        if (m->row.component==m->root && persistent_slot(m->root)<0 && observed_slot(m->root)<0)
            return 0;
    }
    unsigned char *games[observed_root_count];
    for (uint32_t i=0;i<observed_root_count;++i) {
        const unsigned char *root=observed_roots[i];
        unsigned char *parent=0;
        if (!cup_u_read_transform_parent(root,CUP_NATIVE_TRANSFORM,&parent) || parent
            || !cup_u_read_component_gameobject(root,&games[i])
            || cup_u_get_transform(games[i],CUP_NATIVE_TRANSFORM)!=root)
            return 0;
    }
    for (uint32_t i=0;i<observed_root_count;++i)
        output[i]=games[i];
    *count=observed_root_count;
    return 1;
}

int cup_u_scene_membership_remove(uint32_t generation, const unsigned char *root)
{
    if (enumerating || !current(generation) || !root || world_revision==UINT32_MAX)
        return 0;
    const int slot=persistent_slot(root);
    if (slot>=0 && cup_u_is_registered_component(root,CUP_NATIVE_TRANSFORM))
        return 0;
    uint32_t keep=0;
    for (uint32_t i=0; i<used; ++i)
        if (members[i].root!=root)
            members[keep++]=members[i];
    if (keep==used)
        return 0;
    used=keep;
    if (slot>=0)
        persistent_roots[slot]=persistent_roots[--persistent_count];
    if (world_revision)
        ++world_revision;
    forget_observed_root(root);
    return 1;
}

static int fill_order(int (*accept)(uint32_t), uint32_t *count)
{
    uint32_t n=0, permutation[CAPACITY];
    /* The bare ARM11 link has no libc. GCC may turn a stack aggregate
     * initializer into a call to memset even in freestanding mode. */
    uint32_t seen[CAPACITY/32];
    volatile uint32_t *clear=seen;
    for (uint32_t i=0; i<CAPACITY/32; ++i)
        clear[i]=0;
    for (uint32_t i=0; i<used; ++i) {
        CupSceneComponentRow *row=&members[i].row;
        CupSceneMembershipComponent c={row->component,row->transform,row->excluded_by_dontsave};
        /* A dead/stale member means the authoritative loader hasn't applied
         * its unload transaction yet, regardless of requested type. */
        if (!component_matches(&c))
            return 0;
        if (accept(cup_rt_typeof(row->component))) {
            candidates[n]=*row;
            permutation[n]=UINT32_MAX;
            ++n;
        }
    }
    if (ordering(candidates,n,permutation,order_context)!=1
        || !current(scene_generation))
        return 0;
    for (uint32_t i=0; i<n; ++i) {
        const uint32_t j=permutation[i];
        if (j>=n || (seen[j/32]&(1u<<(j%32))))
            return 0;
        seen[j/32]|=1u<<(j%32);
        ordered[i]=candidates[j];
    }
    *count=n;
    return 1;
}

int cup_u_scene_membership_enumerate(int (*accept_type)(uint32_t),
    const CupSceneComponentRow **rows, uint32_t *count, void *context)
{
    if (enumerating || !complete || !ordering || !current(scene_generation)
        || !accept_type || !rows || !count || context)
        return 0;
    uint32_t n;
    enumerating=1;
    const int ok=fill_order(accept_type,&n);
    enumerating=0;
    if (!ok)
        return 0;
    *rows=n ? ordered : 0;
    *count=n;
    return CUP_SCENE_QUERY_COMPLETE;
}


static const Member *scene_member(const unsigned char *component)
{
    for (uint32_t n=0;n<used;++n)
        if (members[n].row.component==component)
            return &members[n];
    return 0;
}

static int reparent_into_persistent_identity(uint32_t generation,
    const unsigned char *child,const unsigned char *parent,int subtree)
{
    if (enumerating || !complete || !current(generation) || world_revision==UINT32_MAX ||
        !child || !parent || child==parent || persistent_slot(parent)<0)
        return 0;
    const int child_persistent=persistent_slot(child);
    const Member *c=scene_member(child),*p=scene_member(parent);
    uint32_t active_child=0,active_parent=0;
    unsigned char *prior=0;
    if (!c || !p || c->root!=child || p->root!=parent ||
        !cup_u_read_transform_parent(child,CUP_NATIVE_TRANSFORM,&prior) || prior ||
        !cup_u_read_transform_parent(parent,CUP_NATIVE_TRANSFORM,&prior) || prior ||
        !cup_u_read_transform_owner_active_in_hierarchy(child,CUP_NATIVE_TRANSFORM,&active_child) ||
        !cup_u_read_transform_owner_active_in_hierarchy(parent,CUP_NATIVE_TRANSFORM,&active_parent) ||
        active_child!=1u || active_parent!=1u)
        return 0;
    const unsigned char *closure[CUP_U_IDENTITY_SUBTREE_MAX_COMPONENTS];
    uint32_t n=0;
    for (uint32_t i=0;i<used;++i)
        if (members[i].root==child) {
            const CupSceneComponentRow *r=&members[i].row;
            const CupSceneMembershipComponent part={r->component,r->transform,r->excluded_by_dontsave};
            if (!component_matches(&part) || (!subtree && r->transform!=child))
                return 0;
            if (subtree) {
                if (n==CUP_U_IDENTITY_SUBTREE_MAX_COMPONENTS) return 0;
                closure[n++]=r->component;
            }
        }
    /* No callback or intermediate membership state is exposed. */
    if (subtree ? !cup_u_reparent_subtree_into_identity(child,parent,closure,n) :
                  !cup_u_reparent_leaf_into_identity(child,parent))
        return 0;
    for (uint32_t i=0;i<used;++i)
        if (members[i].root==child)
            members[i].root=parent;
    /* AudioNoiseHandler.Awake already called DontDestroyOnLoad synchronously
       during Instantiate. Once parented in the same persistent scene it is
       no longer a separate persistent root. Do not leave a stale root slot. */
    if (child_persistent>=0)
        persistent_roots[child_persistent]=persistent_roots[--persistent_count];
    forget_observed_root(child);
    if (world_revision)
        ++world_revision;
    return 1;
}

int cup_u_scene_reparent_leaf_to_persistent_identity(uint32_t generation,
    const unsigned char *child,const unsigned char *parent)
{
    return reparent_into_persistent_identity(generation,child,parent,0);
}

int cup_u_scene_reparent_subtree_to_persistent_identity(uint32_t generation,
    const unsigned char *child,const unsigned char *parent)
{
    return reparent_into_persistent_identity(generation,child,parent,1);
}

int cup_u_scene_contains_live(uint32_t generation,const unsigned char *component,uint32_t type,
                              const unsigned char *transform)
{
    if (enumerating || !complete || !current(generation) || !component || !transform ||
        cup_rt_typeof(component)!=type)
        return 0;
    const Member *m=scene_member(component);
    unsigned char *owner=0,*pose_owner=0;
    if (!m || m->row.transform!=transform || !cup_u_read_component_gameobject(component,&owner) ||
        !cup_u_is_registered_component(transform,CUP_NATIVE_TRANSFORM) ||
        !cup_u_read_component_gameobject(transform,&pose_owner) || pose_owner!=owner)
        return 0;
    const unsigned char *root=m->root;
    for (uint32_t depth=0;depth<used;++depth) {
        const Member *part=scene_member(transform);
        unsigned char *parent=0;
        if (!part || part->root!=root ||
            !cup_u_read_transform_parent(transform,CUP_NATIVE_TRANSFORM,&parent))
            return 0;
        if (transform==root) return parent==0;
        if (!parent) return 0;
        transform=parent;
    }
    return 0;
}
