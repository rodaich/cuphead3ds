from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder.cuphead_title_bundle_routes import emit_native


# Keep each FILE and its consumer in one C runtime, especially on Windows
# where Python and MinGW executables can use different CRT implementations.
DRIVER=r"""
#include "cuphead_title_bundle_file.h"
#include "cuphead_sha256.h"
#include <stdlib.h>
#include <string.h>

static unsigned char data[125002];

static int verify(const char *path,uint32_t file_bytes,uint32_t expected_bytes,
                  const unsigned char digest[32],int expected)
{
    FILE *stream=fopen(path,"wb");
    if (!stream) return 0;
    const int written=fwrite(data,1,file_bytes,stream)==file_bytes;
    if (fclose(stream)!=0 || !written) return 0;
    stream=fopen(path,"rb");
    if (!stream) return 0;
    unsigned char scratch[513];
    const int actual=cup_title_bundle_verify_file(stream,expected_bytes,digest,scratch,sizeof(scratch));
    const int correct=actual==expected && (!actual || ftell(stream)==0);
    return fclose(stream)==0 && correct;
}

int main(int argc,char **argv)
{
    if (argc!=5 || strlen(argv[3])!=64) return 2;
    unsigned long n=strtoul(argv[2],NULL,10);
    if (!n || n>=sizeof(data)) return 2;
    unsigned char digest[32];
    for (unsigned i=0;i<32;++i) {
        unsigned value;
        if (sscanf(argv[3]+2u*i,"%2x",&value)!=1) return 2;
        digest[i]=(unsigned char)value;
    }
    for (uint32_t i=0;i<n;++i) data[i]=(unsigned char)(n-i);
    if (!cup_sha256_matches(data,(uint32_t)n,digest)) return 3;
    const uint32_t bytes=(uint32_t)n;
    if (!verify(argv[1],bytes,bytes,digest,1)) return 4;
    if (bytes==65) {
        uint16_t key[]={65,98,67}; /* AbC: preserve the serialized UTF-16 key. */
        unsigned char scratch[129];
        CupTitleBundleFile opened={0};
        const CupTitleBundleCatalog *cat=&cup_original_title_bundles;
        if (cup_title_bundle_open(&opened,cat,0x020003af,0,key,3,1,argv[4],scratch,sizeof(scratch)) ||
            cup_title_bundle_open(&opened,cat,0x020003b2,1,key,3,1,argv[4],scratch,sizeof(scratch)) ||
            cup_title_bundle_open(&opened,cat,0x020003b2,0,key,3,0,argv[4],scratch,sizeof(scratch)) ||
            opened.stream || opened.row) return 9;
        key[0]='a';
        if (cup_title_bundle_open(&opened,cat,0x020003b2,0,key,3,1,argv[4],scratch,sizeof(scratch))) return 10;
        key[0]='A';
        if (!cup_title_bundle_open(&opened,cat,0x020003b2,0,key,3,1,argv[4],scratch,sizeof(scratch)) ||
            !opened.row || strcmp(opened.row->cab,"CAB-test") || opened.row->path_id_bits!=UINT64_MAX ||
            fgetc(opened.stream)!=data[0] || !cup_title_bundle_close(&opened) || opened.stream) return 11;
    }
    if (!verify(argv[1],bytes+1,bytes,digest,0)) return 5;
    if (!verify(argv[1],bytes-1,bytes,digest,0)) return 6;
    if (!verify(argv[1],bytes,0,digest,0)) return 7;
    data[0]^=1;
    return verify(argv[1],bytes,bytes,digest,0)?0:8;
}
"""


@unittest.skipUnless(shutil.which("cc"), "host C compiler unavailable")
class TitleBundleFileTests(unittest.TestCase):
    def test_exact_file_stream_and_rewind(self):
        base=Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as temp:
            tmp=Path(temp)
            fixture=tmp/"test.c"
            fixture.write_text(DRIVER,encoding="ascii")
            generated=tmp/"catalog.c"
            digest=sha256(bytes((65-i)&255 for i in range(65))).hexdigest()
            generated.write_bytes(emit_native((
                dict(loader=0x020003b2,rows=[dict(key="AbC",bundle="bundle",kind="SpriteAtlas",
                     cab="CAB-test",path_id=-1,location=1,bytes=65,sha256=digest)]),
                dict(loader=0x020003af,rows=[]))))
            exe=tmp/("bundle-test.exe" if os.name=="nt" else "bundle-test")
            # GNU MinGW used by the converter job does not provide libubsan.
            sanitizer=[] if os.name=="nt" else ["-fsanitize=undefined","-fno-sanitize-recover=undefined"]
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",*sanitizer,
                            "-I",str(base/"native"),"-I",str(base/"platform"),str(fixture),
                            str(base/"native/cuphead_sha256.c"),str(generated),
                            str(base/"platform/cuphead_title_bundle_file.c"),"-o",str(exe)],check=True)
            for n in (1,55,56,63,64,65,511,512,513,4097,125001):
                with self.subTest(n=n):
                    body=bytes((n-i)&255 for i in range(n))
                    subprocess.run([str(exe),str(tmp/"bundle"),str(n),sha256(body).hexdigest(),str(tmp)],
                                   check=True)
