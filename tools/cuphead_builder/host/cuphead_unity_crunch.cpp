// Host-only Unity Crunch to BC3 mip unpacker. The Python builder admits
// only checked containers read from the user's matching original assets.
// The externally supplied Unity Crunch implementation and notices stay intact.
#include <cstdio>
#include <cstring>
#include <vector>
#include <memory>
#if defined(_WIN32)
#include <fcntl.h>
#include <io.h>
#endif
#include "crn_decomp.h"

namespace {
constexpr unsigned cap=24u<<20;
unsigned be(const unsigned char *p,unsigned n) {
    unsigned r=0;
    while (n--) r=(r<<8)|*p++;
    return r;
}
}

int main() {
#if defined(_WIN32)
    if (_setmode(_fileno(stdin),_O_BINARY)<0 || _setmode(_fileno(stdout),_O_BINARY)<0) return 2;
#endif
    unsigned char prefix[74];
    if (std::fread(prefix,1,sizeof prefix,stdin)!=sizeof prefix ||
        prefix[0]!='H' || prefix[1]!='x') return 2;
    const unsigned header=be(prefix+2,2),size=be(prefix+6,4),width=be(prefix+12,2),
                   height=be(prefix+14,2),levels=prefix[16];
    if (!width || width>4096u || !height || height>4096u || !levels || levels>13u ||
        prefix[17]!=1 || prefix[18]!=2 || be(prefix+19,2)!=0 ||
        header<70u+4u*levels || header>=size || size>cap) return 2;
    unsigned edges=width>height?width:height,limit=0;
    for (; edges; edges>>=1u) ++limit;
    if (levels>limit) return 2;
    std::vector<unsigned char> data(size);
    for (unsigned i=0;i<sizeof prefix;++i) data[i]=prefix[i];
    if (std::fread(data.data()+sizeof prefix,1,size-sizeof prefix,stdin)!=size-sizeof prefix ||
        std::fgetc(stdin)!=EOF || std::ferror(stdin)) return 2;
    unsigned first=be(data.data()+70u,4),previous=0;
    for (unsigned l=0;l<levels;++l) {
        unsigned off=be(data.data()+70u+4u*l,4);
        if (off<header || off>=size || (l && off<=previous)) return 2;
        previous=off;
    }
    for (unsigned at=33;at<=57;at+=8) {
        const unsigned off=be(data.data()+at,3),n=be(data.data()+at+3,3),
                       entries=be(data.data()+at+6,2);
        if (n ? (!entries || entries>8192u || off<header || off>=first || n>first-off) : entries!=0)
            return 2;
    }
    const unsigned table=be(data.data()+67,3),table_size=be(data.data()+65,2);
    if (!table_size || table<header || table>=first || table_size>first-table) return 2;
    if (!unitycrnd::crnd_validate_file(data.data(),size,nullptr)) return 3;
    unitycrnd::crn_texture_info info;
    if (!unitycrnd::crnd_get_texture_info(data.data(),size,&info) ||
        info.m_width!=width || info.m_height!=height || info.m_levels!=levels ||
        info.m_faces!=1u || info.m_bytes_per_block!=16u || info.m_format!=cCRNFmtDXT5) return 3;
    using Context=std::unique_ptr<void,decltype(&unitycrnd::crnd_unpack_end)>;
    Context ctx(unitycrnd::crnd_unpack_begin(data.data(),size),unitycrnd::crnd_unpack_end);
    if (!ctx) return 4;
    for (unsigned l=0;l<levels;++l) {
        unsigned w=width>>l,h=height>>l;
        if (!w) w=1;
        if (!h) h=1;
        const unsigned pitch=((w+3)/4)*16u,bytes=pitch*((h+3)/4);
        if (!bytes || bytes>cap) return 5;
        std::vector<unsigned char> mip(bytes);
        void *dest[]={mip.data()};
        if (!unitycrnd::crnd_unpack_level(ctx.get(),dest,bytes,pitch,l) ||
            std::fwrite(mip.data(),1,mip.size(),stdout)!=mip.size()) return 6;
    }
    return std::fflush(stdout)?7:0;
}
