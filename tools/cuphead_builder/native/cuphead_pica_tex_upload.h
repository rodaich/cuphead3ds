#ifndef CUPHEAD_PICA_TEX_UPLOAD_H
#define CUPHEAD_PICA_TEX_UPLOAD_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef enum {
    CUP_PICA_BEFORE_CREATE = 1,
    CUP_PICA_BEFORE_BORROW = 2,
    CUP_PICA_BEFORE_RETIRE = 3,
} CupPicaTextureUse;

/* The producer first validates authored Texture2D identity and packs exact
 * GPU_RGBA8 8x8 Morton/ABGR base-level bytes. This adapter checks geometry,
 * byte span and lifetime; it does not infer content from the bytes. */
typedef struct {
    bool (*permit)(void *ctx, void *handle, CupPicaTextureUse use);
    void *(*create)(void *ctx, uint16_t width, uint16_t height);
    bool (*upload)(void *ctx, void *handle, const void *tiled, size_t bytes);
    void (*destroy)(void *ctx, void *handle);
} CupPicaTextureOps;

typedef struct CupPicaTextureSlot {
    const struct CupPicaTextureSlot *owner;
    CupPicaTextureOps ops;
    void *ctx;
    void *handle;
    unsigned phase;
} CupPicaTextureSlot;

/* Zero-initialize once, do not copy/move an active slot. Single-owner/render
 * thread only. Hooks run synchronously; no GPU refs may escape on failure.
 * The caller keeps ctx and backend graphics initialization alive until
 * retirement succeeds. */
bool cup_pica_texture_load(CupPicaTextureSlot *slot, const CupPicaTextureOps *ops,
    void *ctx, uint32_t width, uint32_t height, const void *tiled, size_t bytes);

/* Borrowed handle lifetime ends at retirement. The caller must no longer
 * retain/bind it and all previous use must have completed before retirement. */
void *cup_pica_texture_borrow(CupPicaTextureSlot *slot);
bool cup_pica_texture_retire(CupPicaTextureSlot *slot);

#endif
