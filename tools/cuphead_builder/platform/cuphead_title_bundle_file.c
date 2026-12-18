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

static int extend(const unsigned char **p,const unsigned char *end,uint32_t *length,uint32_t limit)
{
    unsigned value;
    do {
        if (*p==end) return 0;
        value=*(*p)++;
        if (*length>limit || value>limit-*length) return 0;
        *length+=value;
    } while (value==255u);
    return 1;
}

/* Raw independent LZ4 blocks: no frame header or external dictionary.
 * Format reference: https://github.com/lz4/lz4/blob/dev/doc/lz4_Block_format.md */
static int block_lz4(const unsigned char *p,uint32_t packed,unsigned char *out,uint32_t bytes)
{
    const unsigned char *end=p+packed;
    uint32_t written=0;
    while (p<end) {
        const unsigned token=*p++;
        uint32_t literal=token>>4,match=token&15u;
        if (literal==15u && !extend(&p,end,&literal,bytes)) return 0;
        if (literal>(uint32_t)(end-p) || literal>bytes-written) return 0;
        memcpy(out+written,p,literal);
        written+=literal;
        p+=literal;
        if (p==end) return written==bytes;
        if (end-p<2) return 0;
        const uint32_t distance=(uint32_t)p[0] | (uint32_t)p[1]<<8;
        p+=2;
        if (!distance || distance>written || (match==15u && !extend(&p,end,&match,bytes))) return 0;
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
            fread(compressed,1,packed,file)!=packed || !block_lz4(compressed,packed,decoded,raw)) return 0;
    }
    if (!parse_index(decoded,raw,bundle->row->cab,&found) ||
        fseek(file,(long)found.data_offset,SEEK_SET)) return 0;
    found.bundle=bundle; found.row=bundle->row; found.stream=file;
    found.index=decoded; found.index_bytes=raw;
    *out=found;
    return 1;
}

#define MAX_COMPRESSED_BLOCK_BYTES (UINT32_C(8)<<20)

static int disjoint(const void *a,uint32_t a_bytes,const void *b,uint32_t b_bytes)
{
    const uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    return x<=y?y-x>=a_bytes:x-y>=b_bytes;
}

int cup_title_bundle_read_cab(const CupTitleBundleCab *cab,uint32_t offset,void *output,uint32_t count,
    void *packed_scratch,uint32_t packed_cap,void *raw_scratch,uint32_t raw_cap)
{
    if (!cab || !cab->bundle || !cab->stream || cab->bundle->stream!=cab->stream ||
        !cab->row || cab->bundle->row!=cab->row ||
        !cab->index || cab->index_bytes<24u || cab->index_bytes>MAX_INDEX_BYTES ||
        !cab->block_count || cab->block_count>16384u || cab->block_count>(cab->index_bytes-24u)/10u ||
        be32(cab->index+16u)!=cab->block_count || !output || !count ||
        offset>cab->cab_bytes || count>cab->cab_bytes-offset ||
        cab->logical_bytes>MAX_LOGICAL_BYTES || cab->cab_offset>cab->logical_bytes ||
        cab->cab_bytes>cab->logical_bytes-cab->cab_offset ||
        cab->data_offset>cab->bundle->row->bytes || cab->data_bytes>cab->bundle->row->bytes-cab->data_offset ||
        !disjoint(output,count,cab->index,cab->index_bytes)) return 0;
    const uint32_t start=cab->cab_offset+offset,end=start+count;
    uint32_t disk=0,logical=0,written=0;
    const unsigned char *b=cab->index+20u;
    unsigned char *dst=output;
    FILE *file=cab->stream;
    for (uint32_t i=0;i<cab->block_count && written<count;++i,b+=10u) {
        const uint32_t raw=be32(b),packed=be32(b+4u),flags=(uint32_t)b[8]<<8|b[9],codec=flags&63u;
        if (!raw || !packed || raw>cab->logical_bytes-logical || packed>cab->data_bytes-disk ||
            (flags&~UINT32_C(0x7f)) || (codec!=0u && codec!=2u && codec!=3u) ||
            (!codec && raw!=packed)) return 0;
        const uint32_t hi=logical+raw;
        if (start<hi && logical<end) {
            const uint32_t from=(start>logical?start:logical)-logical;
            const uint32_t to=(end<hi?end:hi)-logical;
            const uint32_t n=to-from;
            const uint32_t position=cab->data_offset+disk;
            if (!codec) {
                if (fseek(file,(long)(position+from),SEEK_SET) ||
                    fread(dst+written,1,n,file)!=n) return 0;
            } else {
                if (!packed_scratch || !raw_scratch || packed>packed_cap || raw>raw_cap ||
                    raw>MAX_COMPRESSED_BLOCK_BYTES || packed>MAX_COMPRESSED_BLOCK_BYTES ||
                    !disjoint(packed_scratch,packed,raw_scratch,raw) ||
                    !disjoint(cab->index,cab->index_bytes,packed_scratch,packed) ||
                    !disjoint(cab->index,cab->index_bytes,raw_scratch,raw) ||
                    !disjoint(output,count,packed_scratch,packed) || !disjoint(output,count,raw_scratch,raw) ||
                    fseek(file,(long)position,SEEK_SET) || fread(packed_scratch,1,packed,file)!=packed ||
                    !block_lz4(packed_scratch,packed,raw_scratch,raw)) return 0;
                memcpy(dst+written,(unsigned char *)raw_scratch+from,n);
            }
            written+=n;
        }
        disk+=packed;
        logical=hi;
    }
    return written==count;
}

#define MAX_CAB_METADATA_BYTES (UINT32_C(8)<<20)
#define MAX_SERIALIZED_TYPES 4096u

static uint32_t le32(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}

/* The v17 type/asset table layout follows UnityPy SerializedFile and
 * ObjectReader. Type tree data is skipped by its exact v17 recorded extent. */
static int find_object(const unsigned char *base,uint32_t size,uint32_t data_offset,
    uint32_t file_size,uint64_t path,uint32_t class_id,CupTitleCabObject *object)
{
    const unsigned char *end=base+size,*p=memchr(base,0,size);
    if (!p || p-base<5 || p-base>63 || memcmp(base,"2017.",5)) return 0;
    ++p;
    if (end-p<9 || p[4]>1u) return 0;
    const uint32_t tree=p[4],types=le32(p+5);
    unsigned char correct[MAX_SERIALIZED_TYPES/8]={0};
    p+=9u; /* platform, type tree flag, type count */
    if (!types || types>MAX_SERIALIZED_TYPES) return 0;
    for (uint32_t i=0;i<types;++i) {
        if (end-p<23 || p[4]>1u) return 0;
        const uint32_t kind=le32(p);
        if (kind==class_id && !p[4]) correct[i/8u]|=(unsigned char)(1u<<(i%8u));
        const uint32_t type_bytes=kind==114u?39u:23u;
        if ((uint32_t)(end-p)<type_bytes) return 0;
        p+=type_bytes; /* includes optional MonoBehaviour script identifier */
        if (tree) {
            if (end-p<8) return 0;
            const uint32_t nodes=le32(p),strings=le32(p+4);
            p+=8u;
            if (nodes>(uint32_t)(end-p)/24u) return 0;
            p+=nodes*24u;
            if (strings>(uint32_t)(end-p)) return 0;
            p+=strings;
        }
    }
    if (end-p<4) return 0;
    const uint32_t count=le32(p);
    p+=4u;
    /* Header size 20 and object stride 20 are both 4-aligned. */
    const uint32_t pad=(4u-((uint32_t)(p-base)&3u))&3u;
    if ((uint32_t)(end-p)<pad) return 0;
    p+=pad;
    if (!count || count>65536u || count>(uint32_t)(end-p)/20u) return 0;
    CupTitleCabObject found={0};
    for (uint32_t i=0;i<count;++i,p+=20u) {
        const uint64_t id=(uint64_t)le32(p) | (uint64_t)le32(p+4)<<32;
        const uint32_t off=le32(p+8),bytes=le32(p+12),type=le32(p+16);
        if (off>file_size-data_offset || bytes>file_size-data_offset-off || type>=types) return 0;
        if (id==path) {
            if (found.bytes || !bytes || !(correct[type/8u]&(1u<<(type%8u)))) return 0;
            found=(CupTitleCabObject){id,class_id,data_offset+off,bytes};
        }
    }
    if (!found.bytes) return 0;
    *object=found;
    return 1;
}

static int object_header(const CupTitleBundleCab *cab,void *packed,uint32_t packed_cap,
    void *raw,uint32_t raw_cap,uint32_t *metadata_bytes,uint32_t *data_offset)
{
    unsigned char h[20];
    if (!cup_title_bundle_read_cab(cab,0,h,sizeof(h),packed,packed_cap,raw,raw_cap) ||
        be32(h+4)!=cab->cab_bytes || be32(h+8)!=17u || be32(h+16)!=0u) return 0;
    const uint32_t bytes=be32(h),offset=be32(h+12);
    if (!bytes || bytes>MAX_CAB_METADATA_BYTES || offset<sizeof(h) ||
        offset>cab->cab_bytes || bytes>offset-sizeof(h)) return 0;
    *metadata_bytes=bytes;
    *data_offset=offset;
    return 1;
}

int cup_title_cab_object_workspace(const CupTitleBundleCab *cab,
    void *packed,uint32_t packed_cap,void *raw,uint32_t raw_cap,
    CupTitleCabObjectWorkspace *out)
{
    uint32_t bytes,data_offset;
    if (!out || !object_header(cab,packed,packed_cap,raw,raw_cap,&bytes,&data_offset)) return 0;
    CupTitleCabObjectWorkspace need={.metadata=bytes};
    const uint32_t start=cab->cab_offset,end=start+20u+bytes;
    uint32_t logical=0,disk=0;
    const unsigned char *b=cab->index+20u;
    for (uint32_t i=0;i<cab->block_count && logical<end;++i,b+=10u) {
        const uint32_t n=be32(b),p=be32(b+4u),flags=(uint32_t)b[8]<<8|b[9],codec=flags&63u;
        if (!n || !p || n>cab->logical_bytes-logical || p>cab->data_bytes-disk ||
            (flags&~UINT32_C(0x7f)) || (codec!=0u && codec!=2u && codec!=3u) || (!codec && n!=p))
            return 0;
        const uint32_t next=logical+n;
        if (start<next && codec) {
            if (n>MAX_COMPRESSED_BLOCK_BYTES || p>MAX_COMPRESSED_BLOCK_BYTES) return 0;
            if (need.raw<n) need.raw=n;
            if (need.packed<p) need.packed=p;
        }
        logical=next;
        disk+=p;
    }
    if (logical<end) return 0;
    *out=need;
    return 1;
}

int cup_title_cab_find_object(const CupTitleBundleCab *cab,void *metadata,uint32_t metadata_cap,
    void *packed,uint32_t packed_cap,void *raw,uint32_t raw_cap,CupTitleCabObject *out)
{
    if (!cab || !cab->bundle || !cab->row || !cab->row->path_id_bits || !out || !metadata) return 0;
    uint32_t class_id;
    switch (cab->bundle->loader_tag) {
    case UINT32_C(0x020003b2): class_id=UINT32_C(687078895); break; /* SpriteAtlas */
    case UINT32_C(0x020003af): class_id=83u; break; /* AudioClip */
    default: return 0;
    }
    uint32_t bytes,data_offset;
    if (!object_header(cab,packed,packed_cap,raw,raw_cap,&bytes,&data_offset) ||
        bytes>metadata_cap ||
        !cup_title_bundle_read_cab(cab,20u,metadata,bytes,packed,packed_cap,raw,raw_cap)) return 0;
    return find_object(metadata,bytes,data_offset,cab->cab_bytes,cab->row->path_id_bits,class_id,out);
}


typedef struct {
    const CupTitleBundleCab *cab;
    CupTitleCabObject object;
    const CupTitleBundleWorkspaces *work;
} CupTitleObjectReader;

static int read_object(void *context,uint32_t offset,void *output,uint32_t count)
{
    const CupTitleObjectReader *r=context;
    if (!r || offset>r->object.bytes || !count || count>r->object.bytes-offset) return 0;
    const CupTitleBundleWorkspaces *w=r->work;
    return cup_title_bundle_read_cab(r->cab,r->object.cab_offset+offset,output,count,
        w->block_packed.data,w->block_packed.capacity,w->block.data,w->block.capacity);
}

int cup_title_bundle_visit_object(const CupTitleBundleCatalog *original,uint32_t loader,uint32_t ordinal,
    const uint16_t *key,uint32_t units,uint32_t location,const char *directory,
    const CupTitleBundleWorkspaces *work,CupTitleBundleVisitObject visit,void *context,
    CupTitleCabObjectWorkspace *measured)
{
    if (!work || !visit) return 0;
    const CupTitleBundleWorkspaces snapshot=*work;
    const CupTitleBundleWorkspaces *w=&snapshot;
    const CupTitleBundleScratch spans[]={w->index_packed,w->index,w->block_packed,w->block,w->metadata};
    for (uint32_t i=0;i<5u;++i) {
        if (!spans[i].data || !spans[i].capacity ||
            spans[i].capacity>UINTPTR_MAX-(uintptr_t)spans[i].data ||
            (measured && !disjoint(spans[i].data,spans[i].capacity,measured,sizeof *measured)))
            return 0;
        for (uint32_t j=0;j<i;++j)
            if (!disjoint(spans[i].data,spans[i].capacity,spans[j].data,spans[j].capacity))
                return 0;
    }
    CupTitleBundleFile file={0};
    if (!cup_title_bundle_open(&file,original,loader,ordinal,key,units,location,directory,
            w->index_packed.data,w->index_packed.capacity)) return 0;
    CupTitleBundleCab cab={0};
    CupTitleCabObjectWorkspace needed={0};
    CupTitleObjectReader reader={.cab=&cab,.work=w};
    int ok=cup_title_bundle_locate_cab(&file,w->index_packed.data,w->index_packed.capacity,
            w->index.data,w->index.capacity,&cab) &&
        (!measured || (cup_title_cab_object_workspace(&cab,
            w->block_packed.data,w->block_packed.capacity,w->block.data,w->block.capacity,&needed) &&
            needed.metadata<=w->metadata.capacity && needed.packed<=w->block_packed.capacity &&
            needed.raw<=w->block.capacity)) &&
        cup_title_cab_find_object(&cab,w->metadata.data,measured?needed.metadata:w->metadata.capacity,
            w->block_packed.data,measured?needed.packed:w->block_packed.capacity,
            w->block.data,measured?needed.raw:w->block.capacity,&reader.object);
    if (ok) ok=visit(context,file.row,&reader.object,read_object,&reader)==1;
    if (!cup_title_bundle_close(&file) || !ok) return 0;
    if (measured) *measured=needed;
    return 1;
}
