#ifndef CUPHEAD_TITLE_BUNDLE_FILE_H
#define CUPHEAD_TITLE_BUNDLE_FILE_H
#include <stdint.h>
#include <stdio.h>

/* Authenticate the already opened SD bundle against a private builder row.
 * The caller owns a stable binary stream and separate workspace. On success
 * the same stream is rewound for decoding; never reopen the path for decode.
 * This function neither decodes UnityFS nor admits any asset object. */
int cup_title_bundle_verify_file(FILE *,uint32_t,const unsigned char[32],void *,uint32_t);
#endif
