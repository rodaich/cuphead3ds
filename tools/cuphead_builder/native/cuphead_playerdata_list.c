#include "cuphead_playerdata_list.h"
#include "cuphead_object_arena.h"

typedef struct {
    uint32_t list_tag, array_tag;
    uint32_t generation;
    unsigned char *empty;
} ClosedList;

static ClosedList zone = {CUP_PLAYERDATA_ZONE_LIST_TAG, CUP_PLAYERDATA_ZONE_ARRAY_TAG, 0, 0};
static ClosedList int32_list = {CUP_PLAYERDATA_INT32_LIST_TAG, CUP_PLAYERDATA_INT32_ARRAY_TAG, 0, 0};
static ClosedList weapon = {CUP_PLAYERDATA_WEAPON_LIST_TAG, CUP_PLAYERDATA_WEAPON_ARRAY_TAG, 0, 0};
static ClosedList super = {CUP_PLAYERDATA_SUPER_LIST_TAG, CUP_PLAYERDATA_SUPER_ARRAY_TAG, 0, 0};
static ClosedList charm = {CUP_PLAYERDATA_CHARM_LIST_TAG, CUP_PLAYERDATA_CHARM_ARRAY_TAG, 0, 0};

static ClosedList *closed_type(enum CupPlayerDataListType type)
{
    switch (type) {
    case CUP_PLAYERDATA_LIST_ZONE: return &zone;
    case CUP_PLAYERDATA_LIST_INT32: return &int32_list;
    case CUP_PLAYERDATA_LIST_WEAPON: return &weapon;
    case CUP_PLAYERDATA_LIST_SUPER: return &super;
    case CUP_PLAYERDATA_LIST_CHARM: return &charm;
    default: return 0;
    }
}

static uint32_t read_word(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static int payload_matches(const unsigned char *object, uint32_t tag, uint32_t bytes)
{
    uint32_t payload;
    return cup_rt_read_payload_size(object, tag, &payload) && payload == bytes;
}

static int valid_empty(const ClosedList *type)
{
    return type->generation && type->generation == cup_rt_generation() && type->empty &&
        (uintptr_t)type->empty <= UINT32_MAX &&
        payload_matches(type->empty, type->array_tag, 8) &&
        read_word(type->empty) == 0 && read_word(type->empty + 4) == 4;
}

int cup_u_init_playerdata_list_class(enum CupPlayerDataListType kind)
{
    ClosedList *type = closed_type(kind);
    uint32_t generation = cup_rt_generation();
    if (!type || !generation)
        return 0;
    if (type->generation == generation)
        return valid_empty(type); /* Never replace a corrupt published static. */
    unsigned char *empty = cup_rt_new_array(type->array_tag, 0, 4);
    if (!empty || (uintptr_t)empty > UINT32_MAX)
        return 0;
    type->empty = empty;
    type->generation = generation;
    return 1;
}

int cup_u_construct_playerdata_list(enum CupPlayerDataListType kind, unsigned char *list)
{
    const ClosedList *type = closed_type(kind);
    if (!type || !valid_empty(type) || !payload_matches(list, type->list_tag, CUP_PLAYERDATA_LIST_BYTES) ||
        read_word(list + CUP_PLAYERDATA_LIST_ITEMS) || read_word(list + CUP_PLAYERDATA_LIST_SIZE) ||
        read_word(list + CUP_PLAYERDATA_LIST_VERSION))
        return 0;

    /* Signed Mono Object::.ctor is empty in the proven path. The actual
     * List<T> constructor writes only _items, not _size or _version. */
    return cup_rt_store_ref(list + CUP_PLAYERDATA_LIST_ITEMS, type->empty, type->array_tag);
}

unsigned char *cup_u_new_playerdata_list(enum CupPlayerDataListType kind)
{
    const ClosedList *type = closed_type(kind);
    if (!type || !cup_u_init_playerdata_list_class(kind))
        return 0;
    unsigned char *list = cup_rt_new(type->list_tag, CUP_PLAYERDATA_LIST_BYTES);
    return list && cup_u_construct_playerdata_list(kind, list) ? list : 0;
}

int cup_u_read_initial_playerdata_list(enum CupPlayerDataListType kind,
    const unsigned char *list, CupPlayerDataListInitialState *out)
{
    const ClosedList *type = closed_type(kind);
    if (!out || !type || !valid_empty(type) || !payload_matches(list, type->list_tag, CUP_PLAYERDATA_LIST_BYTES) ||
        read_word(list + CUP_PLAYERDATA_LIST_ITEMS) != (uintptr_t)type->empty ||
        read_word(list + CUP_PLAYERDATA_LIST_SIZE) || read_word(list + CUP_PLAYERDATA_LIST_VERSION))
        return 0;
    out->items = type->empty;
    out->size = 0;
    out->version = 0;
    return 1;
}

unsigned char *cup_u_new_playerdata_zone_list(void)
{
    return cup_u_new_playerdata_list(CUP_PLAYERDATA_LIST_ZONE);
}

unsigned char *cup_u_new_playerdata_int32_list(void)
{
    return cup_u_new_playerdata_list(CUP_PLAYERDATA_LIST_INT32);
}


unsigned char *cup_u_new_playerdata_weapon_list(void)
{
    return cup_u_new_playerdata_list(CUP_PLAYERDATA_LIST_WEAPON);
}

unsigned char *cup_u_new_playerdata_super_list(void)
{
    return cup_u_new_playerdata_list(CUP_PLAYERDATA_LIST_SUPER);
}

unsigned char *cup_u_new_playerdata_charm_list(void)
{
    return cup_u_new_playerdata_list(CUP_PLAYERDATA_LIST_CHARM);
}

static void write_word(unsigned char *p, uint32_t bits)
{
    for (unsigned i=0; i<4; ++i)
        p[i]=(unsigned char)(bits >> (8u*i));
}

int cup_u_playerdata_weapon_list_add(unsigned char *list, uint32_t enum_bits)
{
    if (!valid_empty(&weapon) ||
        !payload_matches(list, CUP_PLAYERDATA_WEAPON_LIST_TAG, CUP_PLAYERDATA_LIST_BYTES))
        return 0;
    unsigned char *items=(unsigned char *)(uintptr_t)read_word(list+CUP_PLAYERDATA_LIST_ITEMS);
    uint32_t size=read_word(list+CUP_PLAYERDATA_LIST_SIZE);
    uint32_t version=read_word(list+CUP_PLAYERDATA_LIST_VERSION);
    if (size>=4 || version!=size)
        return 0;
    unsigned char *slot;
    if (!size) {
        if (items!=weapon.empty)
            return 0;
        /* Original signed Mono grows zero capacity to 4 on the first Add.
         * The exact same closed T[] changes from 0 to 4 with no data to copy. */
        items=cup_rt_new_array(CUP_PLAYERDATA_WEAPON_ARRAY_TAG,4,4);
        slot=cup_rt_array_element(items,CUP_PLAYERDATA_WEAPON_ARRAY_TAG,0);
        if (!slot || !cup_rt_store_ref(list+CUP_PLAYERDATA_LIST_ITEMS,items,CUP_PLAYERDATA_WEAPON_ARRAY_TAG))
            return 0;
    } else {
        if (!payload_matches(items,CUP_PLAYERDATA_WEAPON_ARRAY_TAG,24) ||
            read_word(items)!=4 || read_word(items+4)!=4)
            return 0;
        slot=cup_rt_array_element(items,CUP_PLAYERDATA_WEAPON_ARRAY_TAG,size);
        if (!slot)
            return 0;
    }
    /* List<T>.Add assigns size before the typed element store and increments
     * version afterwards. Enum elements use exact Int32 bits, no references. */
    write_word(list+CUP_PLAYERDATA_LIST_SIZE,size+1);
    write_word(slot,enum_bits);
    write_word(list+CUP_PLAYERDATA_LIST_VERSION,version+1);
    return 1;
}

typedef struct {
    unsigned char *items;
    uint32_t size, capacity, version;
} PuzzleList;

static int read_puzzle_list(const unsigned char *list, PuzzleList *out)
{
    uint32_t bytes;
    if (!valid_empty(&int32_list) ||
        !payload_matches(list, CUP_PLAYERDATA_INT32_LIST_TAG, CUP_PLAYERDATA_LIST_BYTES))
        return 0;
    unsigned char *items = (unsigned char *)(uintptr_t)read_word(list+CUP_PLAYERDATA_LIST_ITEMS);
    if (!cup_rt_read_payload_size(items, CUP_PLAYERDATA_INT32_ARRAY_TAG, &bytes) ||
        (bytes != 8u && bytes != 24u && bytes != 40u))
        return 0;
    uint32_t capacity = (bytes-8u)/4u;
    uint32_t size = read_word(list+CUP_PLAYERDATA_LIST_SIZE);
    if (read_word(items) != capacity || read_word(items+4) != 4u ||
        size > capacity || (!capacity && items != int32_list.empty))
        return 0;
    *out = (PuzzleList){items,size,capacity,read_word(list+CUP_PLAYERDATA_LIST_VERSION)};
    return 1;
}

int cup_u_playerdata_int32_list_add(unsigned char *list, uint32_t bits)
{
    PuzzleList state;
    if (!read_puzzle_list(list,&state))
        return 0;
    unsigned char *items=state.items;
    if (state.size==state.capacity) {
        if (state.capacity==8u)
            return 0;
        /* Exact Mono growth in this caller: DefaultCapacity(4), then double.
         * On allocation failure, all published fields and old values survive. */
        uint32_t next = state.capacity ? 8u : 4u;
        items=cup_rt_new_array(CUP_PLAYERDATA_INT32_ARRAY_TAG,next,4u);
        if (!items || (uintptr_t)items>UINT32_MAX)
            return 0;
        for (uint32_t i=0;i<state.size;++i)
            write_word(items+8u+4u*i,read_word(state.items+8u+4u*i));
        if (!cup_rt_store_ref(list+CUP_PLAYERDATA_LIST_ITEMS,items,CUP_PLAYERDATA_INT32_ARRAY_TAG))
            return 0;
    }
    write_word(list+CUP_PLAYERDATA_LIST_SIZE,state.size+1u);
    write_word(items+8u+4u*state.size,bits);
    write_word(list+CUP_PLAYERDATA_LIST_VERSION,state.version+1u);
    return 1;
}

int cup_u_playerdata_int32_list_count(const unsigned char *list, uint32_t *count)
{
    PuzzleList state;
    if (!count || !read_puzzle_list(list,&state))
        return 0;
    *count=state.size;
    return 1;
}

int cup_u_playerdata_int32_list_get_item(const unsigned char *list, uint32_t index_bits,
                                        uint32_t *bits)
{
    PuzzleList state;
    /* Mono blt.un rejects both negative Int32 and positive out-of-range. */
    if (!bits || !read_puzzle_list(list,&state) || index_bits>=state.size)
        return 0;
    *bits=read_word(state.items+8u+4u*index_bits);
    return 1;
}

int cup_u_playerdata_int32_list_remove(unsigned char *list, uint32_t bits, uint32_t *removed)
{
    PuzzleList state;
    if (!removed || !read_puzzle_list(list,&state))
        return 0;
    uint32_t i=0;
    while (i<state.size && read_word(state.items+8u+4u*i)!=bits)
        ++i;
    if (i==state.size) {
        *removed=0;
        return 1;
    }
    /* IndexOf uses exact Int32 equality. RemoveAt shifts the remaining
     * elements toward zero in the same backing, clears the vacated tail,
     * then advances version; it does not allocate or reduce capacity. */
    for (uint32_t j=i+1u;j<state.size;++j)
        write_word(state.items+8u+4u*(j-1u),read_word(state.items+8u+4u*j));
    write_word(list+CUP_PLAYERDATA_LIST_SIZE,state.size-1u);
    write_word(state.items+8u+4u*(state.size-1u),0u);
    write_word(list+CUP_PLAYERDATA_LIST_VERSION,state.version+1u);
    *removed=1;
    return 1;
}
