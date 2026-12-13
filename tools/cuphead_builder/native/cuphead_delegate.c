#include "cuphead_delegate.h"
#include "cuphead_object_arena.h"
#include "cuphead_dialoguer_initialize.h"

/* Count followed by one closure, or by references to singleton delegates.
 * Copy the native representations through bytes: arena storage is byte
 * storage, not declared pointer/function-pointer storage. Volatile copies
 * also prevent a freestanding build from importing libc memory routines. */
typedef struct {
    unsigned char *target;
    CupDelegateCall call;
} Closure;

typedef struct {
    unsigned char *target;
    uint32_t method;
} MethodClosure;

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

static MethodClosure method_closure_of(const unsigned char *leaf)
{
    MethodClosure c;
    copy_out(&c, leaf + PREFIX_BYTES, sizeof c);
    return c;
}

static int is_dialoguer(uint32_t tag)
{
    return tag>=CUP_DIALOGUER_DELEGATE_FIRST &&
        tag-CUP_DIALOGUER_DELEGATE_FIRST<CUP_DIALOGUER_SUBSCRIPTIONS;
}

static int is_plm(uint32_t tag)
{
    return tag>=CUP_PLM_DELEGATE_FIRST && tag-CUP_PLM_DELEGATE_FIRST<4u;
}

static int method_target(uint32_t tag,unsigned char *target,uint32_t method)
{
    if (tag==CUP_LEVEL_STATS_ACTION_TAG) {
        uint32_t size;
        return (method==CUP_LEVEL_STATS_WIN || method==CUP_LEVEL_STATS_LOSE) &&
            cup_rt_read_payload_size(target,CUP_LEVEL_STATS_RECEIVER,&size);
    }
    if (is_plm(tag))
        return method==0x06004339u+(tag-CUP_PLM_DELEGATE_FIRST) &&
            cup_rt_matches_payload(target,CUP_PLM_MANAGER_TAG,4u);
    if (is_dialoguer(tag))
        return method==0x0600460du+3u*(tag-CUP_DIALOGUER_DELEGATE_FIRST) &&
            cup_rt_matches_payload(target,CUP_DIALOGUER_EVENTS_TAG,32u);
    return (method & 0xff000000u)==0x06000000u && (method & 0x00ffffffu) &&
        cup_rt_typeof(target)!=0;
}

static int valid_method_leaf(uint32_t tag,const unsigned char *leaf)
{
    uint32_t bytes;
    if (!cup_rt_read_payload_size(leaf,tag,&bytes) ||
        bytes != PREFIX_BYTES + sizeof(MethodClosure) || count_of(leaf)!=1)
        return 0;
    const MethodClosure c=method_closure_of(leaf);
    return method_target(tag,c.target,c.method);
}

static int method_backed(uint32_t tag)
{
    return tag==CUP_ON_PLAYER_DEATH_HANDLER_TAG || tag==CUP_ON_REVIVE_HANDLER_TAG ||
        tag==CUP_LEVEL_STATS_ACTION_TAG || is_dialoguer(tag) || is_plm(tag);
}

static int valid(uint32_t tag, unsigned char *handle)
{
    if (tag <= 0x02000000u || tag > 0x02ffffffu)
        return 0;
    if (!handle)
        return 1;
    if (!method_backed(tag))
        return cup_rt_typeof(handle)==tag && count_of(handle)!=0;
    uint32_t bytes;
    if (!cup_rt_read_payload_size(handle,tag,&bytes) || bytes<PREFIX_BYTES)
        return 0;
    const uint32_t n=count_of(handle);
    if(n==1)
        return valid_method_leaf(tag,handle);
    if(n<2 || (bytes-PREFIX_BYTES)%REF_BYTES || n!=(bytes-PREFIX_BYTES)/REF_BYTES)
        return 0;
    for(uint32_t i=0;i<n;++i)
        if(!valid_method_leaf(tag,leaf_at(handle,n,i)))
            return 0;
    return 1;
}

static int equal_leaf(uint32_t tag,const unsigned char *left,const unsigned char *right)
{
    if(method_backed(tag)) {
        const MethodClosure a=method_closure_of(left), b=method_closure_of(right);
        return a.target==b.target && a.method==b.method;
    }
    const Closure a=closure_of(left), b=closure_of(right);
    return a.target==b.target && a.call==b.call;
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
    if (method_backed(tag) || !call || !cup_rt_typeof(target))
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

static unsigned char *bind_method(uint32_t tag,unsigned char *target,uint32_t method)
{
    if (!method_target(tag,target,method))
        return 0;
    unsigned char *result=cup_rt_new(tag,PREFIX_BYTES+(uint32_t)sizeof(MethodClosure));
    if(result) {
        uint32_t one=1;
        MethodClosure c={target,method};
        copy_in(result,&one,sizeof one);
        copy_in(result+PREFIX_BYTES,&c,sizeof c);
    }
    return result;
}

unsigned char *cup_delegate_bind_death_i4(unsigned char *target,uint32_t method)
{
    return bind_method(CUP_ON_PLAYER_DEATH_HANDLER_TAG,target,method);
}

unsigned char *cup_delegate_bind_revive_vec3(unsigned char *target,uint32_t method)
{
    return bind_method(CUP_ON_REVIVE_HANDLER_TAG,target,method);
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
            if (!equal_leaf(tag,leaf_at(source,n,start+i),leaf_at(value,m,i)))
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
    if (method_backed(tag) || !snapshot || !valid(tag,snapshot))
        return 0;
    uint32_t n = count_of(snapshot);
    for (uint32_t i = 0; i < n; ++i) {
        Closure c = closure_of(leaf_at(snapshot, n, i));
        c.call(c.target, argument);
    }
    return 1;
}


int cup_delegate_check_death_i4(unsigned char *snapshot,CupDelegateI4Dispatch dispatch)
{
    if (!dispatch || !snapshot || !valid(CUP_ON_PLAYER_DEATH_HANDLER_TAG,snapshot))
        return 0;
    const uint32_t generation=cup_rt_generation(), n=count_of(snapshot);
    for(uint32_t i=0;i<n;++i) {
        const MethodClosure c=method_closure_of(leaf_at(snapshot,n,i));
        if(dispatch(c.target,c.method,0,0)!=1 || generation!=cup_rt_generation())
            return 0;
    }
    return 1;
}

int cup_delegate_invoke_death_i4(unsigned char *snapshot,uint32_t argument,CupDelegateI4Dispatch dispatch)
{
    /* First prove every leaf before calling any managed method. The second
       pass invokes exactly that immutable snapshot, stopping on failure. */
    if(!cup_delegate_check_death_i4(snapshot,dispatch))
        return 0;
    const uint32_t generation=cup_rt_generation(), n=count_of(snapshot);
    for(uint32_t i=0;i<n;++i) {
        const MethodClosure c=method_closure_of(leaf_at(snapshot,n,i));
        if(dispatch(c.target,c.method,argument,1)!=1 || generation!=cup_rt_generation())
            return 0;
    }
    return 1;
}

int cup_delegate_visit_revive_vec3(unsigned char *snapshot,CupDelegateMethodVisit visit,void *context,int invoke)
{
    if (!visit || !snapshot || !valid(CUP_ON_REVIVE_HANDLER_TAG,snapshot))
        return 0;
    const uint32_t generation=cup_rt_generation(), n=count_of(snapshot);
    for (uint32_t i=0;i<n;++i) {
        const MethodClosure c=method_closure_of(leaf_at(snapshot,n,i));
        if (visit(c.target,c.method,context,0)!=1 || generation!=cup_rt_generation())
            return 0;
    }
    if (invoke)
        for (uint32_t i=0;i<n;++i) {
            const MethodClosure c=method_closure_of(leaf_at(snapshot,n,i));
            if (visit(c.target,c.method,context,1)!=1 || generation!=cup_rt_generation())
                return 0;
        }
    return 1;
}


unsigned char *cup_delegate_bind_level_stats_action(unsigned char *target,uint32_t method)
{
    return bind_method(CUP_LEVEL_STATS_ACTION_TAG,target,method);
}

int cup_delegate_visit_level_stats_action(unsigned char *snapshot,CupLevelStatsActionVisit visit,
                                         void *context,int invoke)
{
    if ((invoke!=0 && invoke!=1) || !visit || !snapshot || !valid(CUP_LEVEL_STATS_ACTION_TAG,snapshot))
        return 0;
    const uint32_t generation=cup_rt_generation(), n=count_of(snapshot);
    for (uint32_t i=0;i<n;++i) {
        const MethodClosure c=method_closure_of(leaf_at(snapshot,n,i));
        if (visit(c.target,c.method,context,0)!=1 || generation!=cup_rt_generation())
            return 0;
    }
    if (invoke)
        for (uint32_t i=0;i<n;++i) {
            const MethodClosure c=method_closure_of(leaf_at(snapshot,n,i));
            if (visit(c.target,c.method,context,1)!=1 || generation!=cup_rt_generation())
                return 0;
        }
    return 1;
}

unsigned char *cup_delegate_bind_dialoguer(uint32_t tag,unsigned char *target,uint32_t method)
{
    return is_dialoguer(tag)?bind_method(tag,target,method):0;
}

int cup_delegate_inspect_dialoguer(uint32_t tag,unsigned char *snapshot,CupDelegateMethodVisit inspect,void *context)
{
    if (!is_dialoguer(tag) || !inspect || !snapshot || !valid(tag,snapshot))
        return 0;
    const uint32_t generation=cup_rt_generation(), n=count_of(snapshot);
    for (uint32_t i=0;i<n;++i) {
        const MethodClosure leaf=method_closure_of(leaf_at(snapshot,n,i));
        if (inspect(leaf.target,leaf.method,context,0)!=1 || generation!=cup_rt_generation())
            return 0;
    }
    return 1;
}

unsigned char *cup_delegate_bind_plm(uint32_t tag,unsigned char *target,uint32_t method)
{
    return is_plm(tag)?bind_method(tag,target,method):0;
}

int cup_delegate_inspect_plm(uint32_t tag,unsigned char *snapshot,CupDelegateMethodVisit inspect,void *context)
{
    if (!is_plm(tag) || !inspect || !snapshot || !valid(tag,snapshot))
        return 0;
    const uint32_t generation=cup_rt_generation(), n=count_of(snapshot);
    for (uint32_t i=0;i<n;++i) {
        const MethodClosure leaf=method_closure_of(leaf_at(snapshot,n,i));
        if (inspect(leaf.target,leaf.method,context,0)!=1 || generation!=cup_rt_generation())
            return 0;
    }
    return 1;
}
