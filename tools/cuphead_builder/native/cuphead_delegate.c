#include "cuphead_delegate.h"
#include "cuphead_object_arena.h"

/* Count followed by one closure, or by references to singleton delegates.
 * Copy the native representations through bytes: arena storage is byte
 * storage, not declared pointer/function-pointer storage. Volatile copies
 * also prevent a freestanding build from importing libc memory routines. */
typedef struct {
    unsigned char *target;
    CupDelegateCall call;
} Closure;

#define PREFIX_BYTES ((uint32_t)sizeof(uint32_t))
#define REF_BYTES ((uint32_t)sizeof(unsigned char *))

static void copy_in(unsigned char *dest, const void *value, uint32_t count)
{
    const unsigned char *src = value;
    for (uint32_t i = 0; i < count; ++i)
        ((volatile unsigned char *)dest)[i] = src[i];
}

static void copy_out(void *value, const unsigned char *src, uint32_t count)
{
    unsigned char *dest = value;
    for (uint32_t i = 0; i < count; ++i)
        dest[i] = ((const volatile unsigned char *)src)[i];
}

static uint32_t count_of(const unsigned char *handle)
{
    uint32_t n = 0;
    if (handle)
        copy_out(&n, handle, sizeof n);
    return n;
}

static unsigned char *leaf_at(unsigned char *handle, uint32_t count, uint32_t index)
{
    unsigned char *leaf;
    if (count == 1)
        return handle;
    copy_out(&leaf, handle + PREFIX_BYTES + index * REF_BYTES, REF_BYTES);
    return leaf;
}

static Closure closure_of(const unsigned char *leaf)
{
    Closure c;
    copy_out(&c, leaf + PREFIX_BYTES, sizeof c);
    return c;
}

static int valid(uint32_t tag, const unsigned char *handle)
{
    return tag > 0x02000000u && tag <= 0x02ffffffu &&
        (!handle || (cup_rt_typeof(handle) == tag && count_of(handle) != 0));
}

static unsigned char *vector(uint32_t tag, uint32_t count)
{
    if (count < 2 || count > (UINT32_MAX - PREFIX_BYTES) / REF_BYTES)
        return 0;
    unsigned char *result = cup_rt_new(tag, PREFIX_BYTES + REF_BYTES * count);
    if (result)
        copy_in(result, &count, sizeof count);
    return result;
}

static void save_leaf(unsigned char *v, uint32_t index, unsigned char *leaf)
{
    copy_in(v + PREFIX_BYTES + REF_BYTES * index, &leaf, REF_BYTES);
}

unsigned char *cup_delegate_bind(uint32_t tag, unsigned char *target, CupDelegateCall call)
{
    if (!call || !cup_rt_typeof(target))
        return 0;
    unsigned char *result = cup_rt_new(tag, PREFIX_BYTES + (uint32_t)sizeof(Closure));
    if (result) {
        uint32_t one = 1;
        Closure c = {target, call};
        copy_in(result, &one, sizeof one);
        copy_in(result + PREFIX_BYTES, &c, sizeof c);
    }
    return result;
}

int cup_delegate_combine(uint32_t tag, unsigned char *left, unsigned char *right, unsigned char **out)
{
    if (!out || !valid(tag, left) || !valid(tag, right))
        return 0;
    uint32_t lhs = count_of(left), rhs = count_of(right);
    if (!lhs || !rhs) {
        *out = lhs ? left : right;
        return 1;
    }
    if (UINT32_MAX - lhs < rhs)
        return 0;
    unsigned char *v = vector(tag, lhs + rhs);
    if (!v)
        return 0;
    for (uint32_t i = 0; i < lhs; ++i)
        save_leaf(v, i, leaf_at(left, lhs, i));
    for (uint32_t i = 0; i < rhs; ++i)
        save_leaf(v, lhs + i, leaf_at(right, rhs, i));
    *out = v;
    return 1;
}

int cup_delegate_remove(uint32_t tag, unsigned char *source, unsigned char *value, unsigned char **out)
{
    if (!out || !valid(tag, source) || !valid(tag, value))
        return 0;
    uint32_t n = count_of(source), m = count_of(value);
    if (!m || m > n) {
        *out = source;
        return 1;
    }

    uint32_t start = n - m;
    for (;;) {
        uint32_t i = 0;
        while (i < m) {
            Closure from = closure_of(leaf_at(source, n, start + i));
            Closure want = closure_of(leaf_at(value, m, i));
            if (from.target != want.target || from.call != want.call)
                break;
            ++i;
        }
        if (i == m)
            break;
        if (start == 0) {
            *out = source;
            return 1;
        }
        --start;
    }

    uint32_t remaining = n - m;
    if (remaining == 0)
        *out = 0;
    else if (remaining == 1)
        *out = leaf_at(source, n, start == 0 ? m : 0);
    else {
        unsigned char *v = vector(tag, remaining);
        if (!v)
            return 0;
        for (uint32_t i = 0; i < remaining; ++i)
            save_leaf(v, i, leaf_at(source, n, i < start ? i : i + m));
        *out = v;
    }
    return 1;
}

int cup_delegate_invoke(uint32_t tag, unsigned char *snapshot, unsigned char *argument)
{
    if (!snapshot || !valid(tag, snapshot))
        return 0;
    uint32_t n = count_of(snapshot);
    for (uint32_t i = 0; i < n; ++i) {
        Closure c = closure_of(leaf_at(snapshot, n, i));
        c.call(c.target, argument);
    }
    return 1;
}
