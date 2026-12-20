#ifndef CUPHEAD_PROGRESS_REF_LIST_H
#define CUPHEAD_PROGRESS_REF_LIST_H

#include <stdint.h>

/* Closed same-assembly class arguments. The caller must prove each
 * actual signed Mono ctor/Add call before binding.
 * Only exact element types (or null); no CLR subtype or covariance service. */
enum CupProgressRefKind {
    CUP_PROGRESS_LEVEL_COINS = 0,
    CUP_PROGRESS_COIN_PROPERTIES,
    CUP_PROGRESS_MAP_DATA,
    CUP_PROGRESS_LEVEL_DATA,
    CUP_BOOT_NOISE_SOURCE_LIST,
    CUP_BOOT_NOISE_SOUND_GROUP_LIST,
    CUP_UI_CANVAS_ELEMENT_LIST
};

#define CUP_PROGRESS_LIST_FIRST_TAG UINT32_C(0x02b00008)
#define CUP_PROGRESS_ARRAY_FIRST_TAG UINT32_C(0x02d00008)
#define CUP_UI_CANVAS_ELEMENT_LIST_TAG UINT32_C(0x02b00030)
#define CUP_UI_CANVAS_ELEMENT_ARRAY_TAG UINT32_C(0x02d00030)
/* The verified native ICanvasElement subset currently admits UI Image only. */
#define CUP_UI_CANVAS_IMAGE_TAG UINT32_C(0x02a0004e)
#define CUP_PROGRESS_LIST_BYTES 12u
#define CUP_BOOT_NOISE_SOURCE_LIST_TAG UINT32_C(0x02b00020)
#define CUP_BOOT_NOISE_SOUND_GROUP_LIST_TAG UINT32_C(0x02b00021)
#define CUP_BOOT_NOISE_SOURCE_ARRAY_TAG UINT32_C(0x02d00020)
#define CUP_BOOT_NOISE_SOUND_GROUP_ARRAY_TAG UINT32_C(0x02d00021)

typedef struct {
    unsigned char *items;
    uint32_t size, capacity, version;
} CupProgressRefListState;

/* Arena-owned _items, _size and _version, with a shared empty closed
 * array and private grown backings. An arena rebind invalidates handles.
 * Failure returns null/zero without mutating the list or output argument. */
unsigned char *cup_progress_ref_list_create(enum CupProgressRefKind kind);
int cup_progress_ref_list_add(enum CupProgressRefKind kind, unsigned char *list, unsigned char *value);
int cup_progress_ref_list_get(enum CupProgressRefKind kind, const unsigned char *list,
                             uint32_t index, unsigned char **value);
int cup_progress_ref_list_state(enum CupProgressRefKind kind, const unsigned char *list,
                               CupProgressRefListState *state);

typedef struct {
    uint32_t size,capacity,version,use_mono_empty;
} CupBootObservedListState;

/* Only the two closed boot audio list types. The private caller supplies
 * authenticated counts/identities from the original engine observation.
 * EmptyArray sharing is explicit, arbitrary live list/array aliasing is not.
 * Allocate and publish transactionally; never infer capacity or version. */
unsigned char *cup_boot_noise_import_list(enum CupProgressRefKind kind,uint32_t generation,
    const CupBootObservedListState *,unsigned char *const *values);

// Only an authenticated, privately restored List<Source>. Invalid index is
// a refusal; the calling original IL lowering supplies its CLR exception.
int cup_boot_noise_source_remove_at(unsigned char *list,uint32_t index);

#endif
