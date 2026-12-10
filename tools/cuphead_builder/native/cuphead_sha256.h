#ifndef CUPHEAD_SHA256_H
#define CUPHEAD_SHA256_H
#include <stdint.h>

/* Check a bounded payload against the independent build catalog. Accepts
 * empty input only if length is zero; catalog bytes are never trusted from
 * the same resource as the encoded payload. */
int cup_sha256_matches(const void *data,uint32_t bytes,const unsigned char expected[32]);
#endif
