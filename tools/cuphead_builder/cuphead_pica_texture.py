"""Pack one caller-verified Texture2D RGBA8 surface for PICA200.

This module only changes byte layout. It does not decode Unity formats,
modify colors, resize, pad, premultiply, reverse rows, choose atlas UVs,
create mip levels, emit a .t3x container, or load anything onto a GPU.
"""
from dataclasses import dataclass, field


MIN_EDGE = 8
MAX_EDGE = 1024
TILE_EDGE = 8
RGBA_BYTES = 4


class PicaTextureError(ValueError):
    """A fixed error label safe to report without source texture metadata."""


@dataclass(frozen=True)
class PicaRgba8:
    width: int
    height: int
    payload: bytes = field(repr=False)  # Private, caller-owned pixel data.


def _byte_count(width, height):
    # C3D_TexInitWithParams accepts powers of two from 8 to 1024 per edge:
    # https://github.com/devkitPro/citro3d/blob/master/source/texture.c
    for edge in (width, height):
        if (type(edge) is not int or not MIN_EDGE <= edge <= MAX_EDGE
                or edge & (edge - 1)):
            raise PicaTextureError("pica_rgba8_unsupported_dimensions")
    return RGBA_BYTES * width * height


def _compact_even_bits(code):
    return ((code >> 0) & 1) | ((code >> 1) & 2) | ((code >> 2) & 4)


# Independently derive intra-tile scan coordinates from the Morton index.
# Behavior checked against tex3ds's separate permutation and pixel encoder:
# https://github.com/devkitPro/tex3ds/blob/6d5e8681027d59a13fba95b8ee223e324125704e/source/swizzle.cpp
# https://github.com/devkitPro/tex3ds/blob/6d5e8681027d59a13fba95b8ee223e324125704e/source/encode.cpp
_TILE_SCAN = tuple((_compact_even_bits(code), _compact_even_bits(code >> 1))
                   for code in range(TILE_EDGE * TILE_EDGE))


def pack_rgba8(width, height, rgba):
    """Take tightly packed RGBA bytes in scanline order; return raw texels.

    The first input row is the first native logical row. The caller must
    verify the source row convention separately from the corresponding UVs.
    """
    size = _byte_count(width, height)
    if type(rgba) is not bytes or len(rgba) != size:
        raise PicaTextureError("pica_rgba8_invalid_scanline_buffer")
    result = bytearray(size)
    out = 0
    row_bytes = width * RGBA_BYTES
    offsets = tuple(y * row_bytes + x * RGBA_BYTES for x,y in _TILE_SCAN)
    for y in range(0, height, TILE_EDGE):
        for x in range(0, width, TILE_EDGE):
            base = y * row_bytes + x * RGBA_BYTES
            for offset in offsets:
                i = base + offset
                # tex3ds's GPU_RGBA8 stores each pixel in A,B,G,R byte order.
                result[out:out+RGBA_BYTES] = rgba[i:i+RGBA_BYTES][::-1]
                out += RGBA_BYTES
    return PicaRgba8(width, height, bytes(result))


def pack_decoded_rgba8(image, *, authored_size):
    """Pack a decoded RGBA Pillow image without silently transforming it.

    Pass the already authenticated Texture2D dimensions from the loader.
    This wrapper does not attest the Unity image's identity or decoder's
    orientation.
    """
    if type(authored_size) is not tuple or len(authored_size) != 2:
        raise PicaTextureError("pica_rgba8_unverified_authored_size")
    width, height = authored_size
    size = _byte_count(width, height)
    if getattr(image, "mode", None) != "RGBA" or getattr(image, "size", None) != authored_size:
        raise PicaTextureError("pica_rgba8_unverified_decoded_image")
    try:
        rgba = image.tobytes("raw", "RGBA", width * RGBA_BYTES, 1)
    except Exception:
        raise PicaTextureError("pica_rgba8_unverified_decoded_image") from None
    if type(rgba) is not bytes or len(rgba) != size:
        raise PicaTextureError("pica_rgba8_invalid_scanline_buffer")
    return pack_rgba8(width, height, rgba)
