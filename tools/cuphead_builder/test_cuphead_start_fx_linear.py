"""Check native BC3 decoding against the builder's actual Pillow BCN path."""
import os
import ctypes as c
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
#include "cuphead_start_fx_payload.h"
int cup_start_fx_payload_read(CupStartFxPayload *p,const unsigned char *t,
  void *out,uint32_t n,CupStartFxEncodedInfo *i){
    (void)p;(void)t;(void)out;(void)n;(void)i;return 0;
}
''')
            lib=root/("bc3.dll" if os.name=="nt" else "bc3.so")
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2",
                            *([] if os.name=="nt" else ["-fsanitize=undefined","-fno-sanitize-recover=undefined"]),"-I",str(native),
                            "-shared",*([] if os.name=="nt" else ["-fPIC"]),str(native/"cuphead_start_fx_linear.c"),
                            str(root/"provider.c"),"-o",str(lib)],check=True)
            dll=c.CDLL(str(lib))
            try:
                decode=dll.cup_start_fx_decode_bc3
                decode.argtypes=[c.c_void_p,c.c_uint32,c.c_uint32,c.c_uint32,c.c_uint32,
                                 c.c_void_p,c.c_uint32,c.POINTER(Chain)]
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
                    result.count=99
                    self.assertFalse(decode(packed,len(packed)-1,w,h,mip_count,buf,n,c.byref(result)))
                    self.assertEqual(result.count,99)
                    self.assertFalse(decode(packed,len(packed),w,h,mip_count,buf,n-1,c.byref(result)))
                    self.assertEqual(result.count,99)
            finally:
                if os.name=="nt":
                    import _ctypes
                    _ctypes.FreeLibrary(dll._handle)
