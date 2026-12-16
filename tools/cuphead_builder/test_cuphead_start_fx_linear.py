"""Check native BC3 decoding against the builder's actual Pillow BCN path."""
import os
import ctypes as c
import hashlib
from pathlib import Path
import random
import shutil
import subprocess
import tempfile
import unittest

try:
    from PIL import Image
except ImportError:
    Image=None


class Mip(c.Structure):
    _fields_=[("pixels",c.c_void_p),("bytes",c.c_size_t),("stride",c.c_size_t),
              ("width",c.c_uint32),("height",c.c_uint32)]


class Chain(c.Structure):
    _fields_=[("mips",Mip*15),("count",c.c_uint32)]


@unittest.skipUnless(shutil.which("cc") and Image is not None, "C compiler or Pillow unavailable")
class NativeOpeningBc3(unittest.TestCase):
    def test_decoded_odd_edges_and_mip_order_match_builder(self):
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"provider.c").write_text('''
#include "cuphead_start_fx_linear.h"
#include "cuphead_object_arena.h"
#include <string.h>

static _Alignas(8) unsigned char arena[4096];
static const char source_sha[]="0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
static const CupStartFxTextureId id={"cab",7,4,4,2};
static const CupStartFxTexturePlan plan={&id,1,source_sha};
static int size(void *c,uint32_t *out) { (void)c; *out=32;return 1; }
static unsigned reads;
static int read(void *c,uint32_t offset,void *out,uint32_t bytes) {
    if (offset || bytes!=32) return 0;
    reads++; memcpy(out,c,32); return 1;
}
int load_view(void *data,const unsigned char *hash,void *rgba,uint32_t bytes,CupStartFxLinearTexture *out) {
    CupStartFxPayload payload={0};
    CupStartFxPayloadRow row={0,32,16,12,{0}};
    memcpy(row.digest,hash,32);
    CupStartFxPayloadCatalog catalog={source_sha,&row,1,32};
    CupStartFxPayloadIO io={data,size,read};
    CupStartFxTextureInput input={0};
    unsigned char *wrapper=0,*image=0,encoded[32];
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_start_fx_payload_bind(&payload,cup_rt_generation(),&plan,&catalog,&io,&wrapper,1,&input) ||
        !input.open(input.context,source_sha) || !input.get(input.context,&id,&image))
        return -1;
    CupStartFxLinearRequirements req={1,2};
    reads=0;
    if (cup_start_fx_linear_requirements(&payload,image,2,1,&req) ||
        req.encoded_bytes!=1 || req.rgba_bytes!=2 ||
        cup_start_fx_linear_requirements(&payload,(unsigned char *)encoded,1,1,&req) ||
        !cup_start_fx_linear_requirements(&payload,image,1,1,&req) ||
        req.encoded_bytes!=32 || req.rgba_bytes!=16 || reads)
        return -2;
    if (cup_start_fx_open_linear_view(&payload,image,1,1,encoded,31,rgba,bytes,out) ||
        cup_start_fx_open_linear_view(&payload,image,1,1,encoded,32,rgba,15,out) ||
        cup_start_fx_open_linear_view(&payload,image,1,1,encoded,32,encoded,16,out) || reads)
        return -3;
    const int ok=cup_start_fx_open_linear_view(&payload,image,1,1,encoded,sizeof encoded,rgba,bytes,out);
    return reads==1 ? ok : -4;
}

int draw_pool(void *data,const unsigned char *hash) {
    CupStartFxPayload payload={0};
    CupStartFxPayloadRow row={0,32,16,12,{0}};
    memcpy(row.digest,hash,32);
    CupStartFxPayloadCatalog catalog={source_sha,&row,1,32};
    CupStartFxPayloadIO io={data,size,read};
    CupStartFxTextureInput input={0};
    unsigned char *wrapper=0,*image=0,encoded[32],rgba[80],saved[16];
    CupStartFxDrawPool p={0};
    const CupStartFxLinearTexture *a=0,*b=0,*c=0;
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_start_fx_payload_bind(&payload,cup_rt_generation(),&plan,&catalog,&io,&wrapper,1,&input) ||
        !input.open(input.context,source_sha) || !input.get(input.context,&id,&image)) return 1;
    CupStartFxDrawKey k={cup_rt_generation(),2,3,1},wrong=k;
    wrong.frame++;
    reads=0;
    if (cup_start_fx_draw_begin(&p,k,&payload,encoded,32,encoded,32) ||
        !cup_start_fx_draw_begin(&p,k,&payload,encoded,32,rgba,sizeof rgba) ||
        cup_start_fx_draw_begin(&p,k,&payload,encoded,32,rgba,sizeof rgba) ||
        cup_start_fx_draw_get(&p,wrong,image,1,1,&a) || a || reads ||
        cup_start_fx_draw_end(&p,wrong)) return 2;
    if (!cup_start_fx_draw_get(&p,k,image,1,1,&a) || !a || a->count!=1 ||
        a->mips[0].width!=2 || a->mips[0].pixels!=rgba || reads!=1) return 3;
    memcpy(saved,rgba,16);
    if (!cup_start_fx_draw_get(&p,k,image,1,1,&b) || b!=a || reads!=1 ||
        !cup_start_fx_draw_get(&p,k,image,0,1,&c) || !c || c==a ||
        c->mips[0].pixels!=rgba+16 || reads!=2 || memcmp(saved,rgba,16) ||
        cup_start_fx_draw_get(&p,k,image,0,2,&c) || reads!=2) return 4;
    if (!cup_start_fx_draw_end(&p,k) || cup_start_fx_draw_get(&p,k,image,1,1,&a) ||
        cup_start_fx_draw_begin(&p,k,&payload,encoded,32,rgba,sizeof rgba)) return 5;
    wrong=k;wrong.draw++;
    if (!cup_start_fx_draw_begin(&p,wrong,&payload,encoded,32,rgba,sizeof rgba) ||
        cup_start_fx_draw_get(&p,k,image,1,1,&a) || reads!=2 ||
        !cup_start_fx_draw_get(&p,wrong,image,1,1,&a) || reads!=3 ||
        !cup_rt_bind_arena(arena,sizeof arena) ||
        cup_start_fx_draw_get(&p,wrong,image,1,1,&a) || reads!=3 ||
        !cup_start_fx_draw_end(&p,wrong)) return 6;
    return 0;
}
''')
            lib=root/("bc3.dll" if os.name=="nt" else "bc3.so")
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2",
                            *([] if os.name=="nt" else ["-fsanitize=undefined","-fno-sanitize-recover=undefined"]),"-I",str(native),
                            "-shared",*([] if os.name=="nt" else ["-fPIC"]),str(native/"cuphead_start_fx_linear.c"),
                            *(str(native/f"cuphead_{unit}.c") for unit in ("start_fx_payload","object_arena","sha256")),
                            str(root/"provider.c"),"-o",str(lib)],check=True)
            dll=c.CDLL(str(lib))
            try:
                decode=dll.cup_start_fx_decode_bc3
                decode.argtypes=[c.c_void_p,c.c_uint32,c.c_uint32,c.c_uint32,c.c_uint32,
                                 c.c_void_p,c.c_uint32,c.POINTER(Chain)]
                view=dll.cup_start_fx_decode_bc3_view
                view.argtypes=decode.argtypes[:5]+[c.c_uint32,c.c_uint32]+decode.argtypes[5:]
                rng=random.Random(3)
                for w,h in [(4,4)]*64+[(13,7),(2,15),(9,1),(1,1)]:
                    mip_count=max(w,h).bit_length()
                    packed,expected=b"",[]
                    for level in range(mip_count):
                        x,y=max(1,w>>level),max(1,h>>level)
                        b=rng.randbytes(16*((x+3)//4)*((y+3)//4))
                        packed+=b
                        expected.append(Image.frombytes("RGBA",(x,y),b,"bcn",3).tobytes())
                    n=sum(map(len,expected))
                    buf=c.create_string_buffer(n)
                    result=Chain()
                    self.assertEqual(decode(packed,len(packed),w,h,mip_count,buf,n,c.byref(result)),1)
                    self.assertEqual(result.count,mip_count)
                    self.assertEqual(buf.raw,b"".join(expected))
                    self.assertEqual([c.string_at(m.pixels,m.bytes) for m in result.mips[:result.count]],
                                     expected)
                    for first in range(mip_count):
                        count=min(2,mip_count-first)
                        selected=b"".join(expected[first:first+count])
                        small=c.create_string_buffer(len(selected))
                        self.assertTrue(view(packed,len(packed),w,h,mip_count,first,count,small,len(selected),c.byref(result)))
                        self.assertEqual(small.raw,selected)
                        self.assertEqual(result.count,count)
                        self.assertEqual(result.mips[0].width,max(1,w>>first))
                        self.assertEqual(result.mips[0].height,max(1,h>>first))
                        result.count=99
                        self.assertFalse(view(packed,len(packed)-1,w,h,mip_count,first,count,small,len(selected),c.byref(result)))
                        self.assertFalse(view(packed,len(packed),w,h,mip_count,first,count,small,len(selected)-1,c.byref(result)))
                        self.assertEqual(result.count,99)
                    self.assertFalse(view(packed,len(packed),w,h,mip_count,mip_count,1,buf,n,c.byref(result)))
                    self.assertFalse(view(packed,len(packed),w,h,mip_count,0,mip_count+1,buf,n,c.byref(result)))
                    result.count=99
                    self.assertFalse(decode(packed,len(packed)-1,w,h,mip_count,buf,n,c.byref(result)))
                    self.assertEqual(result.count,99)
                    self.assertFalse(decode(packed,len(packed),w,h,mip_count,buf,n-1,c.byref(result)))
                    self.assertEqual(result.count,99)
                load_view=dll.load_view
                load_view.argtypes=[c.c_void_p,c.c_void_p,c.c_void_p,c.c_uint32,c.POINTER(Chain)]
                archive=rng.randbytes(32)
                result=Chain()
                small=c.create_string_buffer(16)
                digest=hashlib.sha256(archive).digest()
                draw_pool=dll.draw_pool
                draw_pool.argtypes=[c.c_void_p,c.c_void_p]
                self.assertEqual(draw_pool(archive,digest),0)
                self.assertEqual(load_view(archive,digest,small,16,c.byref(result)),1)
                self.assertEqual(small.raw,Image.frombytes("RGBA",(2,2),archive[16:],"bcn",3).tobytes())
                result.count=99
                # Corrupt an unseen top level: authentication still covers all mips.
                corrupted=bytes([archive[0]^1])+archive[1:]
                self.assertEqual(load_view(corrupted,digest,small,16,c.byref(result)),0)
                self.assertEqual(result.count,99)
            finally:
                if os.name=="nt":
                    import _ctypes
                    _ctypes.FreeLibrary(dll._handle)
