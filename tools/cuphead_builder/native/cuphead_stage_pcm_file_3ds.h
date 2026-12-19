#ifndef CUPHEAD_STAGE_PCM_FILE_3DS_H
#define CUPHEAD_STAGE_PCM_FILE_3DS_H
#include <stdio.h>
#include "cuphead_ndsp_pcm16_3ds.h"

typedef struct {
    uint32_t offset,bytes,frames;
    unsigned char digest[32];
} CupStagePcmDiskBlock;
typedef struct {
    uint32_t first_block,block_count,rate,channels,frames;
} CupStagePcmDiskClip;
typedef struct {
    uint32_t bank_bytes,block_count,clip_count;
    const CupStagePcmDiskBlock *blocks;
    const CupStagePcmDiskClip *clips;
} CupStagePcmDiskCatalog;

typedef struct CupStagePcmFile {
    const struct CupStagePcmFile *owner;
    FILE *file;
    const CupStagePcmDiskCatalog *catalog;
    void *scratch;
    uint32_t generation,token,next,end,scratch_bytes;
    uint8_t staged,failed;
} CupStagePcmFile;

enum { CUP_STAGE_PCM_EOF=4 };

/* The builder-generated catalog is a trusted separate compile input. The
 * bank file must only supply raw bytes. The caller reserves the channel
 * and keeps the file, catalog and scratch exclusive and unmodified until
 * drain/close. The reader owns the sequential FILE cursor. */
int cup_stage_pcm_file_open(CupStagePcmFile *,uint32_t generation,
    const char *path,const CupStagePcmDiskCatalog *,uint32_t clip_index,uint32_t channel,
    void *scratch,uint32_t scratch_bytes);
/* One block per call. BUSY holds the digest-checked bytes in exclusive
 * scratch without rereading the SD card; EOF means all blocks
 * were submitted, not that the DSP has finished. I/O, digest and submit
 * errors are terminal for this stream: drain/close before reopening it.
 * Keep polling close until the DSP has relinquished all queued blocks. */
int cup_stage_pcm_file_pump(CupStagePcmFile *);
int cup_stage_pcm_file_close(CupStagePcmFile *);
#endif

