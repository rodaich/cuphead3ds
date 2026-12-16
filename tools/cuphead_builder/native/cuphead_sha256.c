#include "cuphead_sha256.h"

static uint32_t rot(uint32_t w,unsigned n) { return w>>n | w<<(32u-n); }
static uint32_t get32(const unsigned char *p)
{
    return (uint32_t)p[0]<<24 | (uint32_t)p[1]<<16 | (uint32_t)p[2]<<8 | p[3];
}

static void sha_block(uint32_t h[8],const unsigned char data[64])
{
    static const uint32_t k[64]={
        0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
        0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
        0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
        0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
        0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
        0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
        0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
        0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
    uint32_t w[64],a=h[0],b=h[1],c=h[2],d=h[3],e=h[4],f=h[5],g=h[6],v=h[7];
    for (unsigned i=0;i<16;++i) w[i]=get32(data+4u*i);
    for (unsigned i=16;i<64;++i) {
        const uint32_t x=w[i-15],y=w[i-2];
        w[i]=w[i-16]+(rot(x,7)^rot(x,18)^(x>>3))+w[i-7]+(rot(y,17)^rot(y,19)^(y>>10));
    }
    for (unsigned i=0;i<64;++i) {
        const uint32_t t=v+(rot(e,6)^rot(e,11)^rot(e,25))+((e&f)^(~e&g))+k[i]+w[i];
        const uint32_t u=(rot(a,2)^rot(a,13)^rot(a,22))+((a&b)^(a&c)^(b&c));
        v=g;g=f;f=e;e=d+t;d=c;c=b;b=a;a=t+u;
    }
    h[0]+=a;h[1]+=b;h[2]+=c;h[3]+=d;h[4]+=e;h[5]+=f;h[6]+=g;h[7]+=v;
}

static void sha_init(uint32_t h[8])
{
    h[0]=0x6a09e667; h[1]=0xbb67ae85; h[2]=0x3c6ef372; h[3]=0xa54ff53a;
    h[4]=0x510e527f; h[5]=0x9b05688c; h[6]=0x1f83d9ab; h[7]=0x5be0cd19;
}

static int sha_end(uint32_t h[8],const unsigned char *data,uint32_t n,uint32_t tail,
                   const unsigned char digest[32])
{
    unsigned char end[64];
    for (unsigned i=0;i<tail;++i) end[i]=data[i];
    end[tail]=0x80;
    for (unsigned i=tail+1u;i<64u;++i) end[i]=0;
    if (tail>=56u) {
        sha_block(h,end);
        for (unsigned i=0;i<64u;++i) end[i]=0;
    }
    const uint32_t bits_lo=n<<3, bits_hi=n>>29;
    for (unsigned i=0;i<4u;++i) {
        end[63u-i]=(unsigned char)(bits_lo>>(8u*i));
        end[59u-i]=(unsigned char)(bits_hi>>(8u*i));
    }
    sha_block(h,end);
    for (unsigned i=0;i<8u;++i) if (h[i]!=get32(digest+4u*i)) return 0;
    return 1;
}

int cup_sha256_matches(const void *payload,uint32_t n,const unsigned char digest[32])
{
    if ((!payload && n) || !digest) return 0;
    const unsigned char *data=payload;
    uint32_t h[8],consumed=0;
    sha_init(h);
    for (;n-consumed>=64u;consumed+=64u) sha_block(h,data+consumed);
    return sha_end(h,data?data+consumed:0,n,n-consumed,digest);
}

int cup_sha256_stream_matches(CupSha256Read read,void *context,uint32_t n,
                              const unsigned char digest[32],void *scratch,uint32_t capacity)
{
    if (!read || !digest || !scratch || capacity<64u) return 0;
    uint32_t h[8],remaining=n;
    unsigned char *data=scratch;
    capacity &= ~UINT32_C(63);
    sha_init(h);
    while (remaining>=64u) {
        const uint32_t span=remaining<capacity?(remaining&~UINT32_C(63)):capacity;
        if (read(context,data,span)!=span) return 0;
        for (uint32_t i=0;i<span;i+=64u) sha_block(h,data+i);
        remaining-=span;
    }
    if (remaining && read(context,data,remaining)!=remaining) return 0;
    const int matched=sha_end(h,data,n,remaining,digest);
    return matched && read(context,data,1u)==0;
}
