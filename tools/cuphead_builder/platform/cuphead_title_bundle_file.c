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

static int basename_ok(const char *name)
{
    if (!name) return 0;
    for (uint32_t i=0;i<=320u;++i) {
        const unsigned char c=(unsigned char)name[i];
        if (!c) return i!=0;
        if (!(c=='_' || (c>='0' && c<='9') || (c>='a' && c<='z') || (c>='A' && c<='Z'))) return 0;
    }
    return 0;
}

int cup_title_bundle_open(CupTitleBundleFile *out,const CupTitleBundleCatalog *catalog,
    uint32_t loader,uint32_t ordinal,const uint16_t *key,uint32_t units,uint32_t location,
    const char *directory,void *scratch,uint32_t capacity)
{
    const uint32_t atlas=UINT32_C(0x020003b2),music=UINT32_C(0x020003af);
    if (!out || out->stream || out->row || out->loader_tag || !catalog ||
        (loader!=atlas && loader!=music) || catalog->banks[0].loader_tag!=atlas ||
        catalog->banks[1].loader_tag!=music || !directory || !*directory ||
        !key || !units || units>160u || location>1u || !scratch || capacity<64u) return 0;
    const CupTitleBundleBank *bank=catalog->banks+(loader==music);
    if (!bank->rows || bank->count>2048u || ordinal>=bank->count) return 0;
    const CupTitleBundleRow *row=bank->rows+ordinal;
    if (!row->key || row->key_units!=units || row->location!=location ||
        !row->cab || !*row->cab || !row->path_id_bits || !row->bytes ||
        row->bytes>MAX_BUNDLE_BYTES || !basename_ok(row->bundle)) return 0;
    for (uint32_t i=0;i<units;++i) if (row->key[i]!=key[i]) return 0;
    char path[768];
    const int length=snprintf(path,sizeof(path),"%s/%s",directory,row->bundle);
    if (length<=0 || (size_t)length>=sizeof(path)) return 0;
    FILE *file=fopen(path,"rb");
    if (!file) return 0;
    if (!cup_title_bundle_verify_file(file,row->bytes,row->digest,scratch,capacity)) {
        (void)fclose(file);
        return 0;
    }
    *out=(CupTitleBundleFile){file,row,loader};
    return 1;
}

int cup_title_bundle_close(CupTitleBundleFile *bundle)
{
    if (!bundle || !bundle->stream || !bundle->row || !bundle->loader_tag) return 0;
    const int result=fclose(bundle->stream)==0;
    *bundle=(CupTitleBundleFile){0};
    return result;
}
