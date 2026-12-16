#ifndef CUPHEAD_START_FX_FILE_3DS_H
#define CUPHEAD_START_FX_FILE_3DS_H
#include <3ds/types.h>
#include "cuphead_start_fx_payload.h"

typedef struct CupStartFxFile3ds {
    const struct CupStartFxFile3ds *owner;
    CupStartFxPayload payload;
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
int cup_start_fx_file_3ds_close(CupStartFxFile3ds *);
/* Private aggregate C emitted alongside its exact SD sidecar. Use that unit
 * in lieu of the separately emitted order, BC3 and sampler catalogs. */
int cup_original_screen_fx_sd_open(CupStartFxFile3ds *,uint32_t,unsigned char **,uint32_t,
                                    CupStartFxTextureInput *);
#endif
