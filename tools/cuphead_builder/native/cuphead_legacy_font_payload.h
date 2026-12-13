#ifndef CUPHEAD_LEGACY_FONT_PAYLOAD_H
#define CUPHEAD_LEGACY_FONT_PAYLOAD_H

#include <stdint.h>

enum { CUP_LEGACY_FONT_COUNT=20,CUP_LEGACY_FONT_MAX_BYTES=16u<<20 };

typedef struct {
    uint32_t bytes,bundle_length,asset_length;
    const uint16_t *bundle,*asset;
    unsigned char sha256[32];
} CupLegacyFontRow;

/* The private builder emits this as an independent immutable C catalog.
 * Payloads themselves stay outside the binary. */
extern const CupLegacyFontRow cup_original_legacy_fonts[CUP_LEGACY_FONT_COUNT];

typedef struct {
    const void *owner;
    uint32_t generation,busy;
    const CupLegacyFontRow *rows;
    void *io_context;
    /* Read the exact canonical font-NN.sfnt for this ordinal and return
     * success only on exactly bytes bytes including EOF. */
    int (*read)(void *,uint32_t,void *,uint32_t);
} CupLegacyFontSource;

int cup_legacy_font_bind(CupLegacyFontSource *,uint32_t,const CupLegacyFontRow *,void *,
                          int (*)(void *,uint32_t,void *,uint32_t));
/* The caller owns scratch; use it only on success. No managed Font wrapper,
 * coroutine completion, glyph rasterization, or cache publication occurs. */
int cup_legacy_font_read(CupLegacyFontSource *,uint32_t,const unsigned char *,const unsigned char *,
                         void *,uint32_t,uint32_t *);
#endif
