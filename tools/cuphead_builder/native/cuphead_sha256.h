#ifndef CUPHEAD_SHA256_H
#define CUPHEAD_SHA256_H
#include <stdint.h>

/* Check a bounded payload against the independent build catalog. Accepts
 * empty input only if length is zero; catalog bytes are never trusted from
 * the same resource as the encoded payload. */
int cup_sha256_matches(const void *data,uint32_t bytes,const unsigned char expected[32]);
/* Exact bounded reads. Return UINT32_MAX on I/O failure, not EOF (0).
 * Caller owns the stream, its stable identity, and nonoverlapping workspace.
 * A match includes an EOF check; extra trailing bytes never authenticate. */
typedef uint32_t (*CupSha256Read)(void *,unsigned char *,uint32_t);
int cup_sha256_stream_matches(CupSha256Read,void *,uint32_t,const unsigned char[32],void *,uint32_t);
#endif
