"""Synthetic PICA200 raw texture bytes compared with devkitPro's tex3ds."""
from hashlib import sha256
import unittest

try:
    from . import cuphead_pica_texture as pica
except ImportError:
    import cuphead_pica_texture as pica


def pattern(width,height):
    return bytes(c for y in range(height) for x in range(width)
                 for c in (x,y,(x*17+y*29)&255,(255-x*13-y*7)&255))


class PicaTextureTests(unittest.TestCase):
    def test_morton_tiles_against_official_tex3ds_source_fixture(self):
        # Synthetic pattern digests obtained independently by applying the
        # swizzle cycle/pair operations and RGBA8888 encoder's channel order
        # from devkitPro/tex3ds at 6d5e8681027d59a13fba95b8ee223e324125704e.
        # No game data or upstream GPL implementation is copied into the test.
        digests = {
            (8,8): "3ab5ba36e53293ece2a4778d0e12edc12107a8d1132c9532a67a0c5ffaac671f",
            (16,8): "5cd8818af8e7130dc08cb1afc3e9c591147fadadf7668b6e793159c384b92509",
            (8,16): "b34d2614d6b2d70407298f05aecdaf1ba53bc71dc071377e6489eb12e59f7861",
            (32,16):"54f15fc3e804446fa89b414debd766c2e3f23af0a812a87253806af7b336129d",
        }
        for (w,h),digest in digests.items():
            with self.subTest(width=w,height=h):
                raw = pattern(w,h)
                encoded = pica.pack_rgba8(w,h,raw)
                self.assertEqual((encoded.width,encoded.height), (w,h))
                self.assertEqual(len(encoded.payload),len(raw))
                self.assertEqual(sha256(encoded.payload).hexdigest(),digest)
                self.assertNotIn("payload",repr(encoded))
                self.assertEqual(encoded.payload[:4], b"\xff\0\0\0")

    def test_no_premultiply_flip_pad_or_resample(self):
        raw = bytearray(16*16*4)
        raw[:4] = bytes((9,51,201,0))
        raw[-4:] = bytes((81,122,219,129))
        encoded = pica.pack_rgba8(16,16,bytes(raw)).payload
        self.assertEqual(encoded[:4],bytes((0,201,51,9)))
        self.assertEqual(encoded[-4:],bytes((129,219,122,81)))
        self.assertFalse(any(encoded[4:-4]))

    def test_strict_dimensions_and_buffer_length(self):
        for w,h in ((4,8),(8,0),(8,12),(2048,8),(8,-8),(True,8),(8.0,8)):
            with self.subTest(width=w,height=h), self.assertRaisesRegex(
                    pica.PicaTextureError,"unsupported_dimensions"):
                pica.pack_rgba8(w,h,b"")
        for raw in (b"", bytes(255), bytes(257), bytearray(256), memoryview(bytes(256))):
            with self.subTest(type=type(raw),size=len(raw)), self.assertRaisesRegex(
                    pica.PicaTextureError,"invalid_scanline_buffer"):
                pica.pack_rgba8(8,8,raw)

    def test_decoded_rgba_image_wrapper(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed")
        input_bytes = pattern(16,8)
        image = Image.frombytes("RGBA",(16,8),input_bytes)
        result = pica.pack_decoded_rgba8(image,authored_size=(16,8))
        self.assertEqual(result,pica.pack_rgba8(16,8,input_bytes))
        with self.assertRaisesRegex(pica.PicaTextureError,"unverified_decoded_image"):
            pica.pack_decoded_rgba8(image,authored_size=(8,16))
        with self.assertRaisesRegex(pica.PicaTextureError,"unverified_decoded_image"):
            pica.pack_decoded_rgba8(image.convert("RGB"),authored_size=(16,8))


if __name__ == "__main__":
    unittest.main()
