#include "cuphead_title_bundle_file.h"
#include "cuphead_sha256.h"

#define MAX_BUNDLE_BYTES (UINT32_C(512)<<20)

static uint32_t read_bundle(void *context,unsigned char *data,uint32_t count)
{
    FILE *file=context;
    const size_t read=fread(data,1,count,file);
    return ferror(file)?UINT32_MAX:(uint32_t)read;
}

int cup_title_bundle_verify_file(FILE *file,uint32_t bytes,const unsigned char digest[32],
                                 void *scratch,uint32_t capacity)
{
    if (!file || !bytes || bytes>MAX_BUNDLE_BYTES || !digest || !scratch || capacity<64u ||
        ferror(file) || fseek(file,0,SEEK_SET)) return 0;
    return cup_sha256_stream_matches(read_bundle,file,bytes,digest,scratch,capacity) &&
        fseek(file,0,SEEK_SET)==0;
}
