#include "cuphead_start_fx_linear.h"
#include "cuphead_object_arena.h"
#include "cuphead_sha256.h"

static void rgb565(unsigned p,uint8_t c[3]) {
    const unsigned r=p>>11,g=(p>>5)&63u,b=p&31u;
    c[0]=(uint8_t)((r<<3)|(r>>2));
    c[1]=(uint8_t)((g<<2)|(g>>4));
    c[2]=(uint8_t)((b<<3)|(b>>2));
}
static void block(const uint8_t *src,uint8_t *dst,uint32_t stride,uint32_t w,uint32_t h) {
    uint8_t a[8]={src[0],src[1]},c[4][3];
    if (a[0]>a[1]) {
        for (unsigned j=1;j<=6;j++) a[j+1]=(uint8_t)(((7-j)*a[0]+j*a[1])/7);
    } else {
        for (unsigned j=1;j<=4;j++) a[j+1]=(uint8_t)(((5-j)*a[0]+j*a[1])/5);
        a[6]=0;a[7]=255;
    }
    rgb565(src[8]|((unsigned)src[9]<<8),c[0]);
    rgb565(src[10]|((unsigned)src[11]<<8),c[1]);
    for (unsigned j=0;j<3;j++) {
        c[2][j]=(uint8_t)((2u*c[0][j]+c[1][j])/3u);
        c[3][j]=(uint8_t)((c[0][j]+2u*c[1][j])/3u);
    }
    for (unsigned y=0;y<h;y++)
        for (unsigned x=0;x<w;x++) {
            const unsigned bit=3u*(4u*y+x);
            const unsigned i=2u+(bit>>3);
            unsigned aa=src[i];
            if (i<7) aa|=(unsigned)src[i+1]<<8;
            aa=(aa>>(bit&7u))&7u;
            const unsigned color=(src[12+y]>>(2u*x))&3u;
            uint8_t *p=dst+y*stride+4u*x;
            for (unsigned k=0;k<3;k++) p[k]=c[color][k];
            p[3]=a[aa];
        }
}
static uint32_t down(uint32_t n) { return n>1 ? n/2u : 1u; }

static int overlaps(const void *a,uint32_t an,const void *b,uint32_t bn) {
    const uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    return x<=y ? y-x<an : x-y<bn;
}

typedef struct {
    uint32_t packed,expanded,first_offset,width,height;
} LinearLayout;

static int linear_layout(uint32_t width,uint32_t height,uint32_t mips,
    uint32_t first,uint32_t count,LinearLayout *out)
{
    if (!width || !height || width>4096 || height>4096 ||
        !mips || mips>CUP_START_FX_LINEAR_MIPS || !count || first>=mips || count>mips-first)
        return 0;
    LinearLayout l={0};
    uint32_t w=width,h=height;
    for (uint32_t i=0;i<mips;i++) {
        if (i+1<mips && w==1 && h==1) return 0;
        const uint32_t block_bytes=16u*((w+3u)/4u)*((h+3u)/4u);
        if (i<first) l.first_offset+=block_bytes;
        else if (i-first<count) {
            if (i==first) { l.width=w; l.height=h; }
            l.expanded+=4u*w*h;
        }
        l.packed+=block_bytes;
        w=down(w);h=down(h);
    }
    *out=l;
    return 1;
}

int cup_start_fx_decode_bc3_view(const void *encoded,uint32_t bytes,uint32_t width,uint32_t height,
    uint32_t mips,uint32_t first,uint32_t count,void *rgba,uint32_t capacity,CupStartFxLinearTexture *out) {
    LinearLayout l;
    if (!encoded || !rgba || !out ||
        !linear_layout(width,height,mips,first,count,&l) || l.packed!=bytes || l.expanded>capacity ||
        overlaps(encoded,bytes,rgba,capacity) || overlaps(encoded,bytes,out,sizeof *out) ||
        overlaps(rgba,capacity,out,sizeof *out)) return 0;
    const uint8_t *raw=(const uint8_t *)encoded+l.first_offset;
    uint8_t *row=rgba;
    CupStartFxLinearTexture draft={.count=count};
    uint32_t w=l.width,h=l.height;
    for (uint32_t i=0;i<count;i++) {
        draft.mips[i]=(CupOpeningMip){row,4u*w*h,4u*w,w,h};
        for (uint32_t y=0;y<h;y+=4u)
            for (uint32_t x=0;x<w;x+=4u) {
                block(raw,row+4u*(y*w+x),4u*w,w-x<4u ? w-x : 4u,h-y<4u ? h-y : 4u);
                raw+=16;
            }
        row+=4u*w*h;
        w=down(w);h=down(h);
    }
    *out=draft;
    return 1;
}

int cup_start_fx_decode_bc3(const void *encoded,uint32_t bytes,uint32_t width,uint32_t height,
    uint32_t mips,void *rgba,uint32_t capacity,CupStartFxLinearTexture *out) {
    return cup_start_fx_decode_bc3_view(encoded,bytes,width,height,mips,0,mips,rgba,capacity,out);
}

static int registered_layout(const CupStartFxPayload *payload,const unsigned char *texture,
    uint32_t first,uint32_t count,CupStartFxLinearRequirements *out)
{
    CupStartFxEncodedInfo info;
    LinearLayout l;
    if (!cup_start_fx_payload_info(payload,texture,&info) || info.format!=12u ||
        !linear_layout(info.width,info.height,info.mips,first,count,&l) || l.packed!=info.bytes ||
        info.base_bytes!=16u*((info.width+3u)/4u)*((info.height+3u)/4u)) return 0;
    *out=(CupStartFxLinearRequirements){l.packed,l.expanded};
    return 1;
}

int cup_start_fx_linear_requirements(const CupStartFxPayload *payload,const unsigned char *texture,
    uint32_t first,uint32_t count,CupStartFxLinearRequirements *out)
{
    return out && registered_layout(payload,texture,first,count,out);
}

static int open_linear_view(CupStartFxPayload *payload,const unsigned char *texture,
    uint32_t first,uint32_t count,void *encoded,uint32_t encoded_capacity,void *rgba,
    uint32_t rgba_capacity,const unsigned char *digest,CupStartFxLinearTexture *out) {
    CupStartFxEncodedInfo info;
    CupStartFxLinearRequirements req;
    if (!encoded || !rgba || !out || !registered_layout(payload,texture,first,count,&req) ||
        encoded_capacity<req.encoded_bytes || rgba_capacity<req.rgba_bytes ||
        overlaps(encoded,req.encoded_bytes,rgba,rgba_capacity) ||
        overlaps(encoded,req.encoded_bytes,out,sizeof *out) ||
        overlaps(rgba,rgba_capacity,out,sizeof *out) ||
        !cup_start_fx_payload_read(payload,texture,encoded,encoded_capacity,&info) ||
        info.format!=12u) return 0;
    if (digest) {
        LinearLayout l;
        if (count!=1u || !linear_layout(info.width,info.height,info.mips,first,count,&l) ||
            l.packed!=info.bytes ||
            !cup_sha256_matches((const uint8_t *)encoded+l.first_offset,
                16u*((l.width+3u)/4u)*((l.height+3u)/4u),digest)) return 0;
    }
    return cup_start_fx_decode_bc3_view(encoded,info.bytes,info.width,info.height,info.mips,
                                      first,count,rgba,rgba_capacity,out);
}

int cup_start_fx_open_linear_view(CupStartFxPayload *payload,const unsigned char *texture,
    uint32_t first,uint32_t count,void *encoded,uint32_t encoded_capacity,void *rgba,
    uint32_t rgba_capacity,CupStartFxLinearTexture *out)
{
    return open_linear_view(payload,texture,first,count,encoded,encoded_capacity,rgba,rgba_capacity,0,out);
}

int cup_start_fx_open_linear_texture(CupStartFxPayload *payload,const unsigned char *texture,
    void *encoded,uint32_t encoded_capacity,void *rgba,uint32_t rgba_capacity,CupStartFxLinearTexture *out) {
    CupStartFxEncodedInfo info;
    if (!cup_start_fx_payload_info(payload,texture,&info)) return 0;
    return cup_start_fx_open_linear_view(payload,texture,0,info.mips,
                                        encoded,encoded_capacity,rgba,rgba_capacity,out);
}

static int same_draw(const CupStartFxDrawPool *p,CupStartFxDrawKey k)
{
    return p && p->owner==p && p->open && !p->busy && p->key.generation==k.generation &&
        p->key.epoch==k.epoch && p->key.frame==k.frame && p->key.draw==k.draw;
}

int cup_start_fx_draw_begin(CupStartFxDrawPool *p,CupStartFxDrawKey k,CupStartFxPayload *payload,
    void *encoded,uint32_t encoded_capacity,void *rgba,uint32_t rgba_capacity)
{
    if (!p || p->open || p->busy || (p->owner && p->owner!=p) ||
        !k.generation || k.generation!=cup_rt_generation() || !k.epoch || !k.frame || !k.draw ||
        (p->key.generation==k.generation && (k.draw<=p->key.draw || k.frame<p->key.frame)) ||
        !payload || payload->owner!=payload || !payload->opened || payload->busy ||
        payload->generation!=k.generation ||
        !encoded || !rgba || !encoded_capacity || !rgba_capacity ||
        overlaps(encoded,encoded_capacity,rgba,rgba_capacity) ||
        overlaps(encoded,encoded_capacity,p,sizeof *p) ||
        overlaps(rgba,rgba_capacity,p,sizeof *p) ||
        overlaps(encoded,encoded_capacity,payload,sizeof *payload) ||
        overlaps(rgba,rgba_capacity,payload,sizeof *payload) ||
        overlaps(p,sizeof *p,payload,sizeof *payload)) return 0;
    p->owner=p;
    p->key=k;
    p->payload=payload;
    p->encoded=encoded;p->encoded_capacity=encoded_capacity;
    p->rgba=rgba;p->rgba_capacity=rgba_capacity;
    p->used=p->views=0;p->open=1;
    return 1;
}

static int same_bytes(const unsigned char *a,const unsigned char *b,uint32_t n)
{
    unsigned diff=0;
    for (uint32_t i=0;i<n;++i) diff|=a[i]^b[i];
    return diff==0;
}

static int proof_matches_wrapper(const CupStartFxPayload *payload,const unsigned char *texture,
                                 const CupStartFxMipProof *proof)
{
    CupStartFxEncodedInfo info;
    uint32_t row=0;
    LinearLayout l;
    return cup_start_fx_payload_texture_index(payload,texture,&row) && proof->row==row &&
        cup_start_fx_payload_info(payload,texture,&info) && info.format==12u &&
        linear_layout(info.width,info.height,info.mips,proof->mip,1,&l) &&
        proof->width==l.width && proof->height==l.height &&
        same_bytes((const unsigned char *)proof->bundle_sha256,
            (const unsigned char *)payload->catalog->bundle_sha256,65u) &&
        same_bytes(proof->row_digest,payload->catalog->rows[row].digest,32u);
}

static int draw_get(CupStartFxDrawPool *p,CupStartFxDrawKey k,const unsigned char *texture,
    uint32_t first,uint32_t count,const CupStartFxMipProof *proof,const CupStartFxLinearTexture **out)
{
    CupStartFxLinearRequirements r;
    if (!same_draw(p,k) || !out || k.generation!=cup_rt_generation() ||
        overlaps(out,sizeof *out,p,sizeof *p) ||
        overlaps(out,sizeof *out,p->payload,sizeof *p->payload) ||
        overlaps(out,sizeof *out,p->encoded,p->encoded_capacity) ||
        overlaps(out,sizeof *out,p->rgba,p->rgba_capacity) ||
        !cup_start_fx_linear_requirements(p->payload,texture,first,count,&r) ||
        (proof && !proof_matches_wrapper(p->payload,texture,proof))) return 0;
    for (uint32_t i=0;i<p->views;++i) {
        const CupStartFxDrawView *v=p->slots+i;
        if (v->texture==texture && v->first==first && v->count==count) {
            if (proof && (!v->proved || !same_bytes(v->mip_digest,proof->mip_digest,32u))) return 0;
            *out=&v->chain;
            return 1;
        }
    }
    if (p->views>=CUP_START_FX_DRAW_VIEWS || p->used>p->rgba_capacity ||
        r.rgba_bytes>p->rgba_capacity-p->used || r.encoded_bytes>p->encoded_capacity) return 0;
    CupStartFxDrawView *v=p->slots+p->views;
    p->busy=1;
    const int ok=open_linear_view(p->payload,texture,first,count,p->encoded,
        p->encoded_capacity,p->rgba+p->used,r.rgba_bytes,proof ? proof->mip_digest : 0,&v->chain);
    p->busy=0;
    if (!ok || k.generation!=cup_rt_generation()) return 0;
    v->texture=texture;v->first=first;v->count=count;v->proved=proof!=0;
    if (proof) for (uint32_t i=0;i<32u;++i) v->mip_digest[i]=proof->mip_digest[i];
    p->used+=r.rgba_bytes;++p->views;
    *out=&v->chain;
    return 1;
}

int cup_start_fx_draw_get(CupStartFxDrawPool *p,CupStartFxDrawKey k,const unsigned char *texture,
    uint32_t first,uint32_t count,const CupStartFxLinearTexture **out)
{
    return draw_get(p,k,texture,first,count,0,out);
}

int cup_start_fx_draw_get_proven(CupStartFxDrawPool *p,CupStartFxDrawKey k,const unsigned char *texture,
    const CupStartFxMipProof *proof,const CupStartFxLinearTexture **out)
{
    if (!proof) return 0;
    /* Reader callbacks must not be able to swap the expected digest. */
    const CupStartFxMipProof fixed=*proof;
    return draw_get(p,k,texture,fixed.mip,1,&fixed,out);
}

int cup_start_fx_draw_end(CupStartFxDrawPool *p,CupStartFxDrawKey k)
{
    if (!same_draw(p,k)) return 0;
    p->open=0;p->used=p->views=0;
    p->payload=0;p->encoded=0;p->rgba=0;
    return 1;
}
