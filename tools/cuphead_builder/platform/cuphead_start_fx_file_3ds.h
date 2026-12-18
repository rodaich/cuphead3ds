#ifndef CUPHEAD_START_FX_FILE_3DS_H
#define CUPHEAD_START_FX_FILE_3DS_H
#include <3ds/types.h>
#include "cuphead_opening_fx_views.h"
#include "cuphead_boot_start_flow.h"

typedef struct CupStartFxFile3ds {
    const struct CupStartFxFile3ds *owner;
    CupStartFxPayload payload;
    CupStartFxTextureInput input;
    CupStartFxTextureCache *cache;
    CupOpeningFxViews *views;
    CupBootStartServices *boot;
    Handle file;
    uint32_t generation,bytes;
    uint8_t busy,used;
} CupStartFxFile3ds;

/* Read-only SD archive sidecar emitted by the private builder. Path is an
 * absolute ASCII path within the SD archive under /3ds/, not a filename
 * taken from a Unity asset. Managed identity and per-row digests are still
 * checked by the original payload layer. No decoding or GPU upload here. */
int cup_start_fx_file_3ds_open(CupStartFxFile3ds *,uint32_t,const char *,
    const CupStartFxTexturePlan *,const CupStartFxPayloadCatalog *,
    unsigned char **,uint32_t,CupStartFxTextureInput *);
/* Mount this exact file-backed provider into the original Start flow's
 * textures service (pipeline.boot.textures). Keep the cache address stable
 * through close. Render callers borrow the corresponding payload only after
 * original Start published the cached array; stop rendering before close. */
int cup_start_fx_file_3ds_bind_cache(CupStartFxFile3ds *,CupStartFxTextureCache *);
CupStartFxPayload *cup_start_fx_file_3ds_payload(CupStartFxFile3ds *,
    const CupStartFxTextureCache *);
/* Configure views before mounting the original camera. Both owners must
 * remain live until close. A draw can borrow only after original Start. */
int cup_start_fx_file_3ds_bind_views(CupStartFxFile3ds *,CupOpeningFxViews *);
/* Atomically publish both scene-0 consumers after the archive opens.
 * Both the services table and renderer view must outlive the file. */
int cup_start_fx_file_3ds_mount_scene(CupStartFxFile3ds *,CupStartFxTextureCache *,
    CupOpeningFxViews *,CupBootStartServices *);
int cup_start_fx_file_3ds_close(CupStartFxFile3ds *);
/* Private aggregate C emitted alongside its exact SD sidecar. Use that unit
 * in lieu of the separately emitted order, BC3 and sampler catalogs. */
int cup_original_screen_fx_sd_open(CupStartFxFile3ds *,uint32_t,unsigned char **,uint32_t,
                                    CupStartFxTextureInput *);
/* Original provider entry: fixed SD file + matching Start/render services. */
int cup_original_screen_fx_sd_mount(CupStartFxFile3ds *,uint32_t,unsigned char **,uint32_t,
    CupStartFxTextureCache *,CupOpeningFxViews *,CupBootStartServices *);
#endif
