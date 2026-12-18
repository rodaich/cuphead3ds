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


    def test_unityfs_index_locates_exact_cab(self):
        import struct

        def index(cabs,blocks=((16,16,0),)):
            nodes=b"".join(struct.pack(">QQI",offset,size,4)+name+b"\0"
                           for name,offset,size in cabs)
            table=b"".join(struct.pack(">IIH",*block) for block in blocks)
            return b"\0"*16+struct.pack(">I",len(blocks))+table+struct.pack(">I",len(cabs))+nodes

        def archive(directory,flags,encode,data=bytes(range(16))):
            wire=encode(directory)
            header=b"UnityFS\0"+struct.pack(">I",6)+b"5.x.x\x002017.4.9f1\0"
            header+=struct.pack(">QIII",len(header)+20+len(wire)+len(data),len(wire),len(directory),flags)
            return header+(data+wire if flags&128 else wire+data)

        def literals(data):
            n=len(data)-15
            return b"\xf0"+b"\xff"*(n//255)+bytes((n%255,))+data

        # First sequence: zero literal and offset=0, illegal even with valid archive extent.
        def bad_lz4(data):
            return b"\x00\x00\x00"+literals(data)

        driver=r"""
#include "cuphead_title_bundle_file.h"
#include <stdlib.h>
#include <string.h>
int main(int argc,char **argv)
{
    if (argc!=4) return 2;
    FILE *stream=fopen(argv[1],"rb");
    if (!stream || fseek(stream,0,SEEK_END)) return 3;
    CupTitleBundleRow row={.bytes=(uint32_t)ftell(stream),.cab=argv[2]};
    CupTitleBundleFile bundle={stream,&row,0x020003b2};
    CupTitleBundleCab found={0};
    unsigned char packed[512],decoded[512];
    const int ok=cup_title_bundle_locate_cab(&bundle,packed,sizeof(packed),decoded,sizeof(decoded),&found);
    const int want=atoi(argv[3]);
    if (ok!=(want!=0)) return 4;
    if (ok && ((found.block_count!=1 && found.block_count!=2) ||
               found.cab_offset!=2 || found.cab_bytes!=7 || found.logical_bytes!=16 ||
               ftell(stream)!=(long)found.data_offset || fgetc(stream)!=0)) return 5;
    if (!ok && (found.data_bytes || found.cab_bytes)) return 6;
    if (ok) {
        unsigned char block[64],raw[64],bytes[9];
        memset(bytes,0xff,sizeof(bytes));
        if (cup_title_bundle_read_cab(&found,6,bytes+1,2,block,sizeof(block),raw,sizeof(raw)) ||
            cup_title_bundle_read_cab(&found,0,decoded,1,block,sizeof(block),raw,sizeof(raw))) return 7;
        /* The first four CAB bytes lie in a stored block, even when a
           separate compressed block not in the requested range is bad. */
        if (!cup_title_bundle_read_cab(&found,0,bytes+1,4,NULL,0,NULL,0) ||
            memcmp(bytes+1,"\x02\x03\x04\x05",4)) return 8;
        const int read=cup_title_bundle_read_cab(&found,0,bytes+1,7,block,sizeof(block),raw,sizeof(raw));
        if (read!=(want==1) || bytes[0]!=0xff || bytes[8]!=0xff ||
            (read && memcmp(bytes+1,"\x02\x03\x04\x05\x06\x07\x08",7))) return 9;
    }
    return fclose(stream)!=0;
}
"""
        base=Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            fixture=tmp/"cab.c"
            fixture.write_text(driver,encoding="ascii")
            exe=tmp/("cab-test.exe" if os.name=="nt" else "cab-test")
            sanitizer=[] if os.name=="nt" else ["-fsanitize=undefined","-fno-sanitize-recover=undefined"]
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",*sanitizer,
                            "-I",str(base/"native"),"-I",str(base/"platform"),str(fixture),
                            str(base/"native/cuphead_sha256.c"),
                            str(base/"platform/cuphead_title_bundle_file.c"),"-o",str(exe)],check=True)
            normal=index([(b"CAB-fixture",2,7),(b"other",10,4)])
            # Generated independently by liblz4 LZ4_compress_default for this 92-byte index.
            packed=bytes.fromhex("1e0001005301000000100400300000020500070800f10107000000044341422d"
                                 "666978747572651d00410000000a0600d0000004000000046f7468657200")
            duplicate=index([(b"CAB-fixture",2,7),(b"CAB-fixture",10,4)])
            out_of_range=index([(b"CAB-fixture",2,17)])
            compressed_tail=b"\xa0"+bytes(range(6,16))
            mixed=index([(b"CAB-fixture",2,7)],((6,6,0),(10,len(compressed_tail),2)))
            for contents,cab,want in (
                (archive(mixed,194,literals,bytes(range(6))+compressed_tail),"CAB-fixture",1),
                (archive(mixed,194,literals,bytes(range(6))+b"\0"*len(compressed_tail)),"CAB-fixture",-1),
                (archive(normal,64,lambda x:x),"CAB-fixture",1),
                (archive(normal,194,literals),"CAB-fixture",1),
                (archive(normal,194,lambda _:packed),"CAB-fixture",1),
                (archive(normal,66,literals),"CAB-fixture",1),
                (archive(normal,194,literals),"cab-fixture",0),
                (archive(duplicate,64,lambda x:x),"CAB-fixture",0),
                (archive(out_of_range,64,lambda x:x),"CAB-fixture",0),
                (archive(normal,194,bad_lz4),"CAB-fixture",0),
                (archive(normal,194,literals)[:-1],"CAB-fixture",0),
            ):
                with self.subTest(cab=cab,want=want,bytes=len(contents)):
                    path=tmp/"archive"
                    path.write_bytes(contents)
                    subprocess.run([str(exe),str(path),cab,str(want)],check=True)

    def test_serialized_cab_resolves_exact_signed_path_and_class(self):
        import struct

        def cab(kind,*,version=17,tree=False,duplicate=False,type_index=1,overlap=False):
            meta=b"2017.4.9f1\0"+struct.pack("<IBI",5,tree,2)
            for cls in (114,kind):
                meta+=struct.pack("<IBh",cls,0,-1)+b"\0"*(32 if cls==114 else 16)
                if tree:
                    meta+=struct.pack("<II",1,3)+b"\0"*24+b"xy\0"
            meta+=struct.pack("<I",2)
            meta+=b"\0"*((-len(meta))%4)
            meta+=struct.pack("<qIII",-1 if duplicate else 1,0,4,1 if duplicate else 0)
            meta+=struct.pack("<qIII",-1,4,4,type_index)
            meta+=b"\0"*9
            data_start=20+len(meta)
            return (struct.pack(">IIII",len(meta),data_start+8,version,data_start-int(overlap))+
                    b"\0"*4+meta+b"awayHERE")

        def wrap(serialized,compressed):
            def literals(v):
                n=len(v)
                return ((bytes((n<<4,)) if n<15 else bytes((240,))+
                        b"\xff"*((n-15)//255)+bytes(((n-15)%255,)))+v)
            bytes_=len(serialized)
            if compressed:
                # A compressed block includes the CAB header and half the
                # metadata. A larger neighboring compressed block outside
                # the CAB must not inflate the object lookup's RAM budget.
                a=serialized[:60]
                b=serialized[60:]
                blocks=[(a,literals(a),2),(b,b,0),(bytes(600),literals(bytes(600)),2)]
            else:
                blocks=[(serialized,serialized,0)]
            index=(b"\0"*16+struct.pack(">I",len(blocks))+
                   b"".join(struct.pack(">IIH",len(raw),len(wire),codec) for raw,wire,codec in blocks)+
                   struct.pack(">IQQI",1,0,bytes_,4)+b"CAB-object\0")
            wire=b"".join(wire for _,wire,_ in blocks)
            header=b"UnityFS\0"+struct.pack(">I",6)+b"5.x.x\x002017.4.9f1\0"
            header+=struct.pack(">QIII",len(header)+20+len(index)+len(wire),len(index),len(index),64)
            return header+index+wire

        driver=r"""
#include "cuphead_title_bundle_file.h"
#include <stdlib.h>
#include <string.h>
static int visit(void *context,const CupTitleBundleRow *row,const CupTitleCabObject *object,
    CupTitleBundleReadObject read_bytes,void *reader)
{
    unsigned *seen=context;
    unsigned char data[5]={0,0,0,0,0x9f};
    ++*seen;
    if (row->path_id_bits!=UINT64_MAX || object->bytes!=4 ||
        read_bytes(reader,3,data,2) || read_bytes(reader,UINT32_MAX,data,1) ||
        data[0] || !read_bytes(reader,0,data,4) || memcmp(data,"HERE",4) || data[4]!=0x9f)
        return 0;
    return *seen==1;
}
int main(int argc,char **argv)
{
    if (argc!=7) return 2;
    FILE *stream=fopen(argv[1],"rb");
    if (!stream || fseek(stream,0,SEEK_END)) return 3;
    CupTitleBundleRow row={.bytes=(uint32_t)ftell(stream),.cab="CAB-object",.path_id_bits=UINT64_MAX};
    const int atlas=atoi(argv[2]);
    CupTitleBundleFile bundle={stream,&row,atlas?0x020003b2u:0x020003afu};
    CupTitleBundleCab found={0};
    unsigned char packed[512],decoded[512],raw[512],metadata[2048],payload[4];
    if (!cup_title_bundle_locate_cab(&bundle,packed,sizeof(packed),decoded,sizeof(decoded),&found)) return 4;
    CupTitleCabObject object={0};
    CupTitleCabObjectWorkspace size={0};
    const int compressed=atoi(argv[4]);
    const int planned=cup_title_cab_object_workspace(&found,packed,sizeof(packed),raw,sizeof(raw),&size);
    if ((atoi(argv[3]) && !planned) || (!planned && (size.packed || size.raw || size.metadata))) return 7;
    if (planned && (size.packed!=(compressed?62u:0u) || size.raw!=(compressed?60u:0u) ||
        !size.metadata || size.metadata>=sizeof(metadata))) return 8;
    const int ok=cup_title_cab_find_object(&found,metadata,size.metadata,
                                          packed,size.packed,raw,size.raw,&object);
    if (ok && cup_title_cab_find_object(&found,metadata,size.metadata-1,
                                        packed,size.packed,raw,size.raw,&object)) return 9;
    if (ok!=atoi(argv[3]) || (!ok && object.bytes)) return 5;
    if (ok && (object.bytes!=sizeof(payload) || object.path_id_bits!=UINT64_MAX ||
        object.class_id!=(atlas?687078895u:83u) ||
        !cup_title_bundle_read_cab(&found,object.cab_offset,payload,sizeof(payload),NULL,0,NULL,0) ||
        memcmp(payload,"HERE",4))) return 6;
    if (fclose(stream)) return 10;
    static const uint16_t key[]={'D','e','m','o'};
    row.key=key;
    row.key_units=4u;
    row.bundle="archive";
    for (unsigned i=0;i<32;++i)
        if (sscanf(argv[6]+i*2,"%2hhx",row.digest+i)!=1) return 11;
    const CupTitleBundleCatalog catalog={{{atlas?&row:NULL,0x020003b2u,atlas?1u:0u},
        {atlas?NULL:&row,0x020003afu,atlas?0u:1u}}};
    unsigned char block[512];
    CupTitleBundleWorkspaces work={{packed,sizeof packed},{decoded,sizeof decoded},
        {block,sizeof block},{raw,sizeof raw},{metadata,sizeof metadata}};
    unsigned seen=0;
    if (cup_title_bundle_visit_object(&catalog,bundle.loader_tag,0,key,3,0,argv[5],&work,visit,&seen,NULL)
        || seen) return 12;
    const int accepted=cup_title_bundle_visit_object(&catalog,bundle.loader_tag,0,key,4,0,argv[5],
        &work,visit,&seen,NULL);
    if (accepted!=ok || seen!=(unsigned)ok) return 13;
    row.digest[0]^=1;
    if (cup_title_bundle_visit_object(&catalog,bundle.loader_tag,0,key,4,0,argv[5],&work,visit,&seen,NULL)
        || seen!=(unsigned)ok) return 14;
    return 0;
}
"""
        base=Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            fixture=tmp/"object.c"
            fixture.write_text(driver,encoding="ascii")
            exe=tmp/("object-test.exe" if os.name=="nt" else "object-test")
            sanitizer=[] if os.name=="nt" else ["-fsanitize=undefined","-fno-sanitize-recover=undefined"]
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",*sanitizer,
                            "-I",str(base/"native"),"-I",str(base/"platform"),str(fixture),
                            str(base/"native/cuphead_sha256.c"),
                            str(base/"platform/cuphead_title_bundle_file.c"),"-o",str(exe)],check=True)
            for serialized,atlas,want in (
                (cab(83),0,1),(cab(687078895,tree=True),1,1),
                (cab(83),1,0),(cab(83,duplicate=True),0,0),
                (cab(83,type_index=2),0,0),(cab(83,version=18),0,0),
                (cab(83,overlap=True),0,0),
            ):
                with self.subTest(atlas=atlas,want=want,bytes=len(serialized)):
                    path=tmp/"archive"
                    for compressed in (0,1):
                        contents=wrap(serialized,compressed)
                        path.write_bytes(contents)
                        subprocess.run([str(exe),str(path),str(atlas),str(want),str(compressed),
                                        str(tmp),sha256(contents).hexdigest()],check=True)
