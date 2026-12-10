#ifndef CUPHEAD_PICA_PAGE_ARCHIVE_H
#define CUPHEAD_PICA_PAGE_ARCHIVE_H

#include <stdio.h>
#include "cuphead_pica_page_residency.h"

typedef struct {
    CupPicaPageKey key;
    uint32_t width,height,offset,bytes;
    unsigned char digest[32];
} CupPicaArchiveRow;

/* Single-threaded. Keep the initialized object and trusted catalog stable;
 * archive bytes on disk are never authority for their own identity/hash.
 * One caller-owned scratch page is reused after synchronous upload. */
typedef struct CupPicaArchive {
    const struct CupPicaArchive *owner;
    FILE *file;
    uint32_t generation, newest, count;
    const CupPicaArchiveRow *rows;
    void *scratch;
    size_t scratch_bytes;
    bool (*device_done)(void *,uint32_t,uint64_t);
    void *device_context;
} CupPicaArchive;

bool cup_pica_archive_open(CupPicaArchive *,uint32_t,const char *,const CupPicaArchiveRow *,
    uint32_t,void *,size_t,bool (*device_done)(void *,uint32_t,uint64_t),void *);
const CupPicaPageOps *cup_pica_archive_ops(void);
/* Close only after retiring the page cache and all dependent frame work. */
bool cup_pica_archive_close(CupPicaArchive *,uint32_t);

#endif
