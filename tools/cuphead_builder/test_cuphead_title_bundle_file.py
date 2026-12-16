import ctypes as C
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(shutil.which("cc"), "host C compiler unavailable")
class TitleBundleFileTests(unittest.TestCase):
    def test_exact_file_stream_and_rewind(self):
        base=Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as temp:
            tmp=Path(temp)
            so=tmp/"native.so"
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                            "-shared","-fPIC","-I",str(base/"native"),
                            str(base/"native/cuphead_sha256.c"),
                            str(base/"platform/cuphead_title_bundle_file.c"),"-o",str(so)],check=True)
            lib=C.CDLL(str(so))
            libc=C.CDLL(None)
            libc.fopen.argtypes=[C.c_char_p,C.c_char_p]
            libc.fopen.restype=C.c_void_p
            libc.ftell.argtypes=[C.c_void_p]
            libc.ftell.restype=C.c_long
            libc.fclose.argtypes=[C.c_void_p]
            validate=lib.cup_title_bundle_verify_file
            validate.argtypes=[C.c_void_p,C.c_uint32,C.c_void_p,C.c_void_p,C.c_uint32]
            memory=lib.cup_sha256_matches
            memory.argtypes=[C.c_void_p,C.c_uint32,C.c_void_p]
            scratch=C.create_string_buffer(513)
            path=tmp/"bundle"
            for n in (1,55,56,63,64,65,511,512,513,4097,125001):
                body=bytes((n-i)&255 for i in range(n))
                digest=C.create_string_buffer(sha256(body).digest(),32)
                self.assertEqual(memory(body,n,digest),1)
                for data,size,expected in ((body,n,1),(body+b"X",n,0),(body[:-1],n,0),
                                            (b"Z"+body[1:],n,0),(body,0,0)):
                    with self.subTest(n=n,size=size,actual=len(data),expected=expected):
                        path.write_bytes(data)
                        fp=libc.fopen(str(path).encode(),"rb".encode())
                        self.assertTrue(fp)
                        try:
                            self.assertEqual(validate(fp,size,digest,scratch,len(scratch)),expected)
                            if expected:
                                self.assertEqual(libc.ftell(fp),0)
                        finally:
                            self.assertEqual(libc.fclose(fp),0)
