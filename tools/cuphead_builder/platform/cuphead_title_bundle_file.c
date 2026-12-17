#include "cuphead_title_bundle_file.h"
#include "cuphead_sha256.h"
#include <string.h>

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

/* UnityFS wire layout: UnityPy BundleFile.read_fs, format v6 only. */
#define MAX_INDEX_BYTES (UINT32_C(512)<<10)
#define MAX_LOGICAL_BYTES (UINT32_C(1)<<30)

static uint32_t be32(const unsigned char *p)
{
    return (uint32_t)p[0]<<24 | (uint32_t)p[1]<<16 | (uint32_t)p[2]<<8 | p[3];
}

static int read_string(FILE *file,char *text,size_t capacity)
{
    for (size_t i=0;i<capacity;++i) {
        const int c=fgetc(file);
        if (c==EOF) return 0;
        text[i]=(char)c;
        if (!c) return 1;
    }
    return 0;
}

static int extend(const unsigned char **p,const unsigned char *end,uint32_t *length)
{
    unsigned value;
    do {
        if (*p==end) return 0;
        value=*(*p)++;
        if (value>MAX_INDEX_BYTES-*length) return 0;
        *length+=value;
    } while (value==255u);
    return 1;
}

/* Raw independent LZ4 blocks: no frame header or external dictionary.
 * Format reference: https://github.com/lz4/lz4/blob/dev/doc/lz4_Block_format.md */
static int index_lz4(const unsigned char *p,uint32_t packed,unsigned char *out,uint32_t bytes)
{
    const unsigned char *end=p+packed;
    uint32_t written=0;
    while (p<end) {
        const unsigned token=*p++;
        uint32_t literal=token>>4,match=token&15u;
        if (literal==15u && !extend(&p,end,&literal)) return 0;
        if (literal>(uint32_t)(end-p) || literal>bytes-written) return 0;
        memcpy(out+written,p,literal);
        written+=literal;
        p+=literal;
        if (p==end) return written==bytes;
        if (end-p<2) return 0;
        const uint32_t distance=(uint32_t)p[0] | (uint32_t)p[1]<<8;
        p+=2;
        if (!distance || distance>written || (match==15u && !extend(&p,end,&match))) return 0;
        match+=4u;
        if (match>bytes-written) return 0;
        while (match--) {
            out[written]=out[written-distance];
            ++written;
        }
    }
    return 0;
}

static int parse_index(const unsigned char *p,uint32_t n,const char *cab,CupTitleBundleCab *found)
{
    if (n<24u) return 0;
    const unsigned char *end=p+n;
    const uint32_t blocks=be32(p+16u);
    p+=20u;
    if (!blocks || blocks>16384u || blocks>(uint32_t)(end-p-4)/10u) return 0;
    uint32_t disk=0,logical=0;
    for (uint32_t i=0;i<blocks;++i,p+=10) {
        const uint32_t raw=be32(p),packed=be32(p+4);
        const uint32_t flags=(uint32_t)p[8]<<8 | p[9],codec=flags&63u;
        if (!raw || !packed || (codec!=0u && codec!=2u && codec!=3u) ||
            (flags & ~UINT32_C(0x7f)) || (!codec && raw!=packed) ||
            raw>MAX_LOGICAL_BYTES-logical || packed>found->data_bytes-disk) return 0;
        logical+=raw;
        disk+=packed;
    }
    if (disk!=found->data_bytes) return 0;
    const uint32_t count=be32(p);
    p+=4u;
    if (!count || count>128u) return 0;
    uint32_t matches=0;
    for (uint32_t i=0;i<count;++i) {
        if (end-p<21 || be32(p) || be32(p+8)) return 0;
        const uint32_t offset=be32(p+4),bytes=be32(p+12);
        if (offset>logical || bytes>logical-offset) return 0;
        p+=20u;
        const unsigned char *zero=memchr(p,0,(size_t)(end-p));
        if (!zero || zero==p || zero-p>320) return 0;
        if (strcmp((const char *)p,cab)==0) {
            if (++matches!=1u || !bytes) return 0;
            found->cab_offset=offset;
            found->cab_bytes=bytes;
        }
        p=zero+1u;
    }
    if (matches!=1u || p!=end) return 0;
    found->logical_bytes=logical;
    found->block_count=blocks;
    return 1;
}

int cup_title_bundle_locate_cab(const CupTitleBundleFile *bundle,void *compressed,uint32_t packed_cap,
    void *decoded,uint32_t raw_cap,CupTitleBundleCab *out)
{
    if (!bundle || !bundle->stream || !bundle->row || !bundle->row->cab ||
        !compressed || !decoded || !out || fseek(bundle->stream,0,SEEK_SET)) return 0;
    FILE *file=bundle->stream;
    char text[64];
    unsigned char h[20];
    if (!read_string(file,text,sizeof(text)) || strcmp(text,"UnityFS") ||
        fread(h,1,4,file)!=4u || be32(h)!=6u ||
        !read_string(file,text,sizeof(text)) || !*text ||
        !read_string(file,text,sizeof(text)) || strncmp(text,"2017.",5) ||
        fread(h,1,sizeof(h),file)!=sizeof(h) || be32(h) || be32(h+4)!=bundle->row->bytes) return 0;
    const uint32_t packed=be32(h+8),raw=be32(h+12),flags=be32(h+16),codec=flags&63u;
    const uint32_t file_size=bundle->row->bytes;
    const long header=ftell(file);
    if (header<0 || (unsigned long)header>=file_size || !packed || packed>MAX_INDEX_BYTES ||
        packed>=file_size-(uint32_t)header || raw<24u || raw>MAX_INDEX_BYTES || raw>raw_cap ||
        (flags&~UINT32_C(0xff)) || !(flags&64u) ||
        (codec!=0u && codec!=2u && codec!=3u) || (!codec && packed!=raw)) return 0;
    const uint32_t index=(flags&128u)?file_size-packed:(uint32_t)header;
    CupTitleBundleCab found={.data_offset=(flags&128u)?(uint32_t)header:index+packed,
        .data_bytes=file_size-(uint32_t)header-packed};
    if (fseek(file,(long)index,SEEK_SET)) return 0;
    if (!codec) {
        if (fread(decoded,1,raw,file)!=raw) return 0;
    } else {
        const uintptr_t a=(uintptr_t)compressed,b=(uintptr_t)decoded;
        if (packed>packed_cap || (a<=b?b-a<packed:a-b<raw) ||
            fread(compressed,1,packed,file)!=packed || !index_lz4(compressed,packed,decoded,raw)) return 0;
    }
    if (!parse_index(decoded,raw,bundle->row->cab,&found) ||
        fseek(file,(long)found.data_offset,SEEK_SET)) return 0;
    *out=found;
    return 1;
}
