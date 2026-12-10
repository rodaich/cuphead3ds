#include "cuphead_pica_tex_upload.h"

enum { LOADING = 1, READY, BORROWING, RETIRING };

static bool edge(uint32_t size)
{
    return size >= 8u && size <= 1024u && !(size & (size - 1u));
}

static bool valid_ops(const CupPicaTextureOps *ops)
{
    return ops && ops->permit && ops->create && ops->upload && ops->destroy;
}

static void reset(CupPicaTextureSlot *slot)
{
    slot->handle = NULL;
    slot->ctx = NULL;
    slot->ops.permit = NULL;
    slot->ops.create = NULL;
    slot->ops.upload = NULL;
    slot->ops.destroy = NULL;
    slot->phase = 0;
    slot->owner = NULL;
}

bool cup_pica_texture_load(CupPicaTextureSlot *slot, const CupPicaTextureOps *ops,
    void *ctx, uint32_t width, uint32_t height, const void *tiled, size_t bytes)
{
    if (!slot || slot->owner || slot->phase || slot->handle || !valid_ops(ops)
        || !tiled || !edge(width) || !edge(height) || bytes != (size_t)width * height * 4u)
        return false;

    slot->owner = slot;
    slot->phase = LOADING;
    slot->ops = *ops;
    slot->ctx = ctx;
    if (!slot->ops.permit(ctx, NULL, CUP_PICA_BEFORE_CREATE)) {
        reset(slot);
        return false;
    }
    void *handle = slot->ops.create(ctx, (uint16_t)width, (uint16_t)height);
    if (!handle) {
        reset(slot);
        return false;
    }
    if (!slot->ops.upload(ctx, handle, tiled, bytes)) {
        slot->ops.destroy(ctx, handle); /* Never published or submitted. */
        reset(slot);
        return false;
    }
    slot->handle = handle;
    slot->phase = READY;
    return true;
}

static bool resident(const CupPicaTextureSlot *slot)
{
    return slot && slot->owner == slot && slot->phase == READY
        && slot->handle && valid_ops(&slot->ops);
}

void *cup_pica_texture_borrow(CupPicaTextureSlot *slot)
{
    if (!resident(slot))
        return NULL;
    slot->phase = BORROWING;
    bool approved = slot->ops.permit(slot->ctx, slot->handle, CUP_PICA_BEFORE_BORROW);
    slot->phase = READY;
    return approved ? slot->handle : NULL;
}

bool cup_pica_texture_retire(CupPicaTextureSlot *slot)
{
    if (!slot)
        return false;
    if (!slot->owner && !slot->phase && !slot->handle)
        return true;
    if (!resident(slot))
        return false;
    slot->phase = RETIRING;
    if (!slot->ops.permit(slot->ctx, slot->handle, CUP_PICA_BEFORE_RETIRE)) {
        slot->phase = READY;
        return false;
    }
    slot->ops.destroy(slot->ctx, slot->handle);
    reset(slot);
    return true;
}
