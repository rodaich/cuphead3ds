#ifndef CUPHEAD_PICA_PAGE_RESIDENCY_H
#define CUPHEAD_PICA_PAGE_RESIDENCY_H

#include "cuphead_pica_tex_upload.h"

#define CUP_PICA_RESIDENT_SLOTS 16u

/* The builder owns texture namespace and page ordinals. They are not UVs. */
typedef struct {
    uint32_t file, path_lo, path_hi;
    uint32_t page;
} CupPicaPageKey;

typedef struct {
    uint32_t width,height;
    const void *tiled;
    size_t bytes;
} CupPicaPageData;

typedef struct {
    /* Return only exact caller-verified page bytes for this generation/key.
     * The payload must remain valid until the synchronous upload returns. */
    bool (*resolve)(void *ctx,uint32_t generation,CupPicaPageKey key,CupPicaPageData *);
    /* Attest the device completed ALL submissions through a sealed frame. */
    bool (*device_done)(void *ctx,uint32_t generation,uint64_t sealed_frame);
} CupPicaPageOps;

typedef struct {
    CupPicaTextureSlot texture;
    CupPicaPageKey key;
    uint64_t last_frame,lru;
    size_t bytes;
} CupPicaResidentPage;

typedef struct CupPicaPageCache {
    const struct CupPicaPageCache *owner;
    uint32_t generation,newest_generation;
    size_t limit,used;
    uint64_t issued,sealed,done,lru;
    bool open,busy;
    CupPicaPageOps ops;
    CupPicaTextureOps texture_ops;
    void *ctx,*texture_ctx;
    CupPicaResidentPage entries[CUP_PICA_RESIDENT_SLOTS];
} CupPicaPageCache;

typedef struct {
    const CupPicaPageCache *owner;
    CupPicaPageKey key;
    uint32_t generation;
    uint64_t frame;
    unsigned index;
} CupPicaPageTicket;

/* Zero-initialize once and keep addresses stable. Caller owns one render
 * thread/session, live texture ops and device fence hook. limit accounts
 * exact native RGBA8 base-level bytes, not the driver or allocator metadata.
 * Generation must increase on re-open even if the cache was emptied. */
bool cup_pica_pages_init(CupPicaPageCache *,uint32_t generation,size_t limit,
    const CupPicaPageOps *,void *,const CupPicaTextureOps *,void *);
bool cup_pica_pages_begin(CupPicaPageCache *,uint32_t generation,uint64_t frame);
bool cup_pica_pages_seal(CupPicaPageCache *,uint32_t generation);
bool cup_pica_pages_ack(CupPicaPageCache *,uint32_t generation,uint64_t completed_frame);

/* A successful ticket pins the entry for the whole frame, including then
 * queued GPU work. Failures leave out untouched. Safe prior evictions may
 * remain committed if allocation or admission of the new page then fails. */
bool cup_pica_pages_acquire(CupPicaPageCache *,uint32_t generation,CupPicaPageKey,CupPicaPageTicket *);
CupPicaTextureSlot *cup_pica_pages_ticket_slot(CupPicaPageCache *,const CupPicaPageTicket *);
/* With the exact ticket, borrow this slot only inside the current frame, and
 * let the draw adapter perform its own Citro3D texture borrow admission. */

/* Requires a sealed, fence-complete queue plus texture retirement guards
 * (including unbind). Returns false if some resources must remain live. */
bool cup_pica_pages_close(CupPicaPageCache *,uint32_t generation);

#endif
