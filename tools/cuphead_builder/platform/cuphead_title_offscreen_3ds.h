#ifndef CUPHEAD_TITLE_OFFSCREEN_3DS_H
#define CUPHEAD_TITLE_OFFSCREEN_3DS_H

#include "cuphead_opening_offscreen_3ds.h"
#include "cuphead_original_device_boot.h"

typedef struct CupTitleOffscreen3ds {
    const struct CupTitleOffscreen3ds *owner;
    CupTitlePicaSession *pages;
    C3D_RenderTarget *target;
    u32 *linear;
    uint32_t generation,last_frame,pending,completed;
    bool busy;
} CupTitleOffscreen3ds;

/* Single SDK render thread, outside a C3D frame. Open before mounting the
 * page archive, pass device_done/s as its fence hook, and close pages first.
 * No screen attachment or default clear/material state is installed. */
bool cup_title_offscreen_3ds_open(CupTitleOffscreen3ds *,CupTitlePicaSession *);
bool cup_title_offscreen_3ds_close(CupTitleOffscreen3ds *);
bool cup_title_offscreen_3ds_device_done(void *,uint32_t,uint64_t);
/* Retry only the outstanding drain. Never publishes a previously refused
 * image. Until it succeeds, the target and textures must remain alive. */
bool cup_title_offscreen_3ds_drain(CupTitleOffscreen3ds *);

/* Provider supplies the exact clear/other authored state. It may emit
 * commands but must not change targets, begin/end frames, draw title
 * sprites a second time, or manipulate this queue or page cache. */
typedef bool (*CupTitleOffscreenSetup)(void *,uint32_t generation,uint32_t epoch,uint32_t frame);

/* Only inside device draw_title. On success raw borrows GX 240x400 linear
 * bytes until the next draw or close; use the calibrated tilted unpack.
 * Failure never publishes raw, even when partial commands are drained. */
bool cup_title_offscreen_3ds_render(CupTitleOffscreen3ds *,CupOriginalDeviceBoot *,
    uint32_t generation,uint32_t epoch,uint32_t frame,CupTitleOffscreenSetup,void *,
    CupPicaSpriteFrame *,const CupPicaSpriteDrawOps *,void *pipeline_context,uint32_t first_order,
    const CupDeviceTitleSpriteDraw *,uint32_t count,CupPicaSpriteVertex *,uint32_t capacity,
    CupTitlePicaDrawAuthority,void *authority_context,const uint8_t **raw);

typedef struct {
    CupTitleOffscreen3ds queue;
    CupTitlePicaSession pages;
    void *scratch;
    size_t scratch_bytes;
    bool transitioning;
} CupTitleDisplay3ds;

/* A zero-initialized, stable provider-owned display. Mount only after the
 * real title request is active. Open the original archive on SD, allocating
 * one measured page of scratch rather than buffering the archive. The
 * resident texture budget is independent of scratch. */
bool cup_title_display_3ds_mount(CupTitleDisplay3ds *,const CupTitleSceneRequest *,
    const CupTitlePageCatalog *,const char *,size_t scratch_limit,size_t resident_limit,
    const CupPicaTextureOps *,void *texture_context);
/* Stop issuing draws, then unmount before releasing the SDK. Failed drains
 * retain the archive, targets and workspace for retry; no image is presented. */
bool cup_title_display_3ds_unmount(CupTitleDisplay3ds *);

/* Provider draw_title entry for the witnessed top-screen quarter-turn
 * viewport, with exclusive BGR8 double-buffer ownership. Draw the complete
 * admitted batch, retire GPU borrowers, then present the exact same frame.
 * No swap on refusal, including a scene change during transfer. */
bool cup_title_offscreen_3ds_present(CupTitleOffscreen3ds *,CupOriginalDeviceBoot *,
    uint32_t generation,uint32_t epoch,uint32_t frame,CupTitleOffscreenSetup,void *,
    CupPicaSpriteFrame *,const CupPicaSpriteDrawOps *,void *pipeline_context,uint32_t first_order,
    const CupDeviceTitleSpriteDraw *,uint32_t count,CupPicaSpriteVertex *,uint32_t capacity,
    CupTitlePicaDrawAuthority,void *authority_context);
#endif
