#ifndef CUPHEAD_TITLE_BUNDLE_FILE_H
#define CUPHEAD_TITLE_BUNDLE_FILE_H
#include "cuphead_title_bundle_catalog.h"
#include <stdio.h>

/* Authenticate the already opened SD bundle against a private builder row.
 * The caller owns a stable binary stream and separate workspace. On success
 * the same stream is rewound for decoding; never reopen the path for decode.
 * This function neither decodes UnityFS nor admits any asset object. */
int cup_title_bundle_verify_file(FILE *,uint32_t,const unsigned char[32],void *,uint32_t);
typedef struct {
    FILE *stream;
    const CupTitleBundleRow *row;
    uint32_t loader_tag;
} CupTitleBundleFile;

/* Open the exact ordered private runtime row. The caller supplies the
 * verified streaming directory and the live typed request (key/location).
 * Decode only from the returned stream and exact CAB/path ID. Nothing is
 * returned until the original bundle's complete digest has matched. */
int cup_title_bundle_open(CupTitleBundleFile *,const CupTitleBundleCatalog *,
    uint32_t,uint32_t,const uint16_t *,uint32_t,uint32_t,const char *,void *,uint32_t);
int cup_title_bundle_close(CupTitleBundleFile *);

typedef struct {
    uint32_t data_offset,data_bytes,logical_bytes;
    uint32_t cab_offset,cab_bytes,block_count;
    /* Borrowed from the authenticated stream and untouched decoded index. */
    const CupTitleBundleFile *bundle;
    const CupTitleBundleRow *row;
    FILE *stream;
    const unsigned char *index;
    uint32_t index_bytes;
} CupTitleBundleCab;

/* Read the bounded UnityFS v6 directory for the already authenticated stream.
 * Workspaces must be separate (compressed index, decoded index). CAB offsets
 * are in the logical decompressed stream, never raw SD offsets. This locates
 * the exact serialized file; it does not decode payload blocks or objects. */
int cup_title_bundle_locate_cab(const CupTitleBundleFile *,void *,uint32_t,
    void *,uint32_t,CupTitleBundleCab *);
/* CAB-relative range, on the same live stream and intact index workspace.
 * Only compressed blocks intersecting the range need the two block scratch
 * buffers. The caller must discard output on failure (which may be partial);
 * no bytes outside the requested destination extent are touched. */
int cup_title_bundle_read_cab(const CupTitleBundleCab *,uint32_t,void *,uint32_t,
    void *,uint32_t,void *,uint32_t);

typedef struct {
    uint64_t path_id_bits;
    uint32_t class_id,cab_offset,bytes;
} CupTitleCabObject;

typedef struct {
    uint32_t packed,raw,metadata;
} CupTitleCabObjectWorkspace;
/* Report the scratch extents for this exact CAB's object table, not for the
 * entire UnityFS bundle. The caller still needs enough initial scratch to
 * decompress a block containing the v17 header. Zero block sizes mean the
 * object table requires no LZ4 buffers. Does not admit an object. */
int cup_title_cab_object_workspace(const CupTitleBundleCab *,
    void *,uint32_t,void *,uint32_t,CupTitleCabObjectWorkspace *);

/* Resolve the exact catalog object in a Unity 2017 little-endian SerializedFile
 * v17. Metadata scratch is separate from both block scratch buffers and the
 * validated index. Returns an object span, not a decoded Unity instance. */
int cup_title_cab_find_object(const CupTitleBundleCab *,void *,uint32_t,
    void *,uint32_t,void *,uint32_t,CupTitleCabObject *);
typedef struct { void *data; uint32_t capacity; } CupTitleBundleScratch;
typedef struct {
    CupTitleBundleScratch index_packed,index,block_packed,block,metadata;
} CupTitleBundleWorkspaces;

typedef int (*CupTitleBundleReadObject)(void *,uint32_t offset,void *,uint32_t count);
typedef int (*CupTitleBundleVisitObject)(void *,const CupTitleBundleRow *,
    const CupTitleCabObject *,CupTitleBundleReadObject,void *reader);

/* Open one original route, authenticate its complete SD file and visit only
 * its exact typed CAB object. The callback may read object-relative ranges,
 * not adjacent objects or arbitrary bundle bytes. All borrows expire when it
 * returns. Stage callback results privately and publish only on return 1.
 * Workspaces are exclusive and cannot overlap; do not recurse using them. */
int cup_title_bundle_visit_object(const CupTitleBundleCatalog *,uint32_t loader,uint32_t ordinal,
    const uint16_t *,uint32_t key_units,uint32_t location,const char *directory,
    const CupTitleBundleWorkspaces *,CupTitleBundleVisitObject,void *context,
    CupTitleCabObjectWorkspace *optional_measured);
#endif
