#ifndef CUPHEAD_START_FX_PAYLOAD_H
#define CUPHEAD_START_FX_PAYLOAD_H
#include "cuphead_start_fx_cache.h"

#define CUP_START_FX_PAYLOAD_MAX (UINT32_C(768)<<20)

typedef struct {
    uint32_t offset,bytes,base_bytes,format; /* 0 base_bytes means one Unity CRN container. */
    unsigned char digest[32];
} CupStartFxPayloadRow;

typedef struct {
    const char *bundle_sha256;
    const CupStartFxPayloadRow *rows;
    uint32_t count,bytes;
} CupStartFxPayloadCatalog;

extern const CupStartFxPayloadCatalog cup_original_screen_fx_payloads;
extern const CupStartFxPayloadCatalog cup_original_screen_fx_bc3;

/* A single private archive, never a lookup by asset name or arbitrary path.
   Callbacks must be synchronous. Read succeeds only after obtaining the
   entire requested span. The caller retains the file and wrapper storage. */
typedef struct {
    void *context;
    int (*size)(void *,uint32_t *);
    int (*read)(void *,uint32_t,void *,uint32_t);
} CupStartFxPayloadIO;

typedef struct CupStartFxPayload {
    const struct CupStartFxPayload *owner;
    const CupStartFxTexturePlan *plan;
    const CupStartFxPayloadCatalog *catalog;
    CupStartFxPayloadIO io;
    unsigned char **wrappers;
    uint32_t generation;
    uint8_t opened,busy;
} CupStartFxPayload;

typedef struct {
    uint32_t width,height,mips,format,bytes,base_bytes;
} CupStartFxEncodedInfo;

/* Caller supplies at least plan->count wrapper slots. These hold references
   to actual archive entries; GPU upload and original shader use are separate. */
int cup_start_fx_payload_bind(CupStartFxPayload *,uint32_t,
    const CupStartFxTexturePlan *,const CupStartFxPayloadCatalog *,
    const CupStartFxPayloadIO *,unsigned char **,uint32_t,CupStartFxTextureInput *);
/* Resolve identity in this exact live texture bank, without disk reads. */
int cup_start_fx_payload_texture_index(const CupStartFxPayload *,const unsigned char *,uint32_t *);
/* Inspect the registered row and dimensions without reading storage. This is
   planning metadata, not proof that archive content passed its digest. */
int cup_start_fx_payload_info(const CupStartFxPayload *,const unsigned char *,CupStartFxEncodedInfo *);
/* A failed read does not publish info. Its scratch buffer must be discarded. */
int cup_start_fx_payload_read(CupStartFxPayload *,const unsigned char *,
    void *,uint32_t,CupStartFxEncodedInfo *);

#endif
