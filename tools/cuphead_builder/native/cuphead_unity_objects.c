#include "cuphead_unity_objects.h"
#include "cuphead_object_arena.h"

#define MAX_OBJECTS 256u

typedef struct {
    unsigned char *object;
    unsigned owner;
    uint32_t type;
    unsigned alive;
} Entry;

static Entry entries[MAX_OBJECTS];
static unsigned count;
static uint32_t epoch;

static void sync(void)
{
    uint32_t current = cup_rt_generation();
    if (current != epoch) {
        count = 0;
        epoch = current;
    }
}

static unsigned find(const unsigned char *object)
{
    for (unsigned i = 0; i < count; ++i)
        if (entries[i].object == object)
            return i;
    return count;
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
    entries[count] = (Entry){object, owner, type, 1};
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
