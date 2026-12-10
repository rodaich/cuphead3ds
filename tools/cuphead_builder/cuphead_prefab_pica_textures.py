"""Pack already-resolved original player Texture2D base levels for PICA200.

Paths and packed bytes remain private. The optional CLI reports counts only.
The builder API preserves serialized row order and does not establish Unity
sampling orientation, atlas UV, material decoding or runtime GPU binding.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import stat

try:
    from . import cuphead_prefab_sprite_links as links
    from .cuphead_bundle_texture_payload import BundleTextureError, BundleTextureSource
    from . import cuphead_pica_atlas_pages as pages
    from .cuphead_pica_texture import PicaTextureError, _byte_count, pack_decoded_rgba8
    from .cuphead_prefab_texture_routes import texture_routes
    from .cuphead_stage_graph import LocalExternalResolver
    from .cuphead_stage_index import data_directory
except ImportError:
    import cuphead_prefab_sprite_links as links
    from cuphead_bundle_texture_payload import BundleTextureError, BundleTextureSource
    import cuphead_pica_atlas_pages as pages
    from cuphead_pica_texture import PicaTextureError, _byte_count, pack_decoded_rgba8
    from cuphead_prefab_texture_routes import texture_routes
    from cuphead_stage_graph import LocalExternalResolver
    from cuphead_stage_index import data_directory


# Unity TextureFormat RGB24/RGBA32/ARGB32/DXT1/DXT5/BGRA32/BC7; these are linear
# Windows payloads with known byte or fixed-block geometry. No Crunch, platform
# swizzle, on-the-fly decompression of entire asset files, or unsupported masks.
FORMATS = {3: (1, 3), 4: (1, 4), 5: (1, 4), 10: (4, 8), 12: (4, 16), 14: (1, 4), 25: (4, 16)}
MAX_TEXTURES = 256
MAX_PAYLOAD = 6 << 20
MAX_ATLAS_PAYLOAD = 96 << 20


class PayloadError(ValueError):
    """Fixed, non-sensitive stage label."""


def require(test, status):
    if not test:
        raise PayloadError(status)


def _level_bytes(width, height, layout):
    block, byte_count = layout
    return ((width+block-1)//block) * ((height+block-1)//block) * byte_count


def _source_shape(tree, reader, *, atlas=False, observe_format=None):
    major = getattr(getattr(reader, "version", None), "major", None)
    platform = getattr(reader, "platform", None)
    require(major == 2017 and isinstance(platform, int) and int(platform) in (5, 19),
            "unverified_unity_platform")
    width, height = tree.get("m_Width"), tree.get("m_Height")
    if atlas:
        require(pages.supported_source(width,height),"unsupported_atlas_source_dimensions")
    else:
        try:
            _byte_count(width,height)
        except PicaTextureError:
            raise PayloadError("unsupported_pica_dimensions") from None
    dimension, images, mip_count, fmt = (tree.get(k) for k in (
        "m_TextureDimension", "m_ImageCount", "m_MipCount", "m_TextureFormat"))
    require(type(dimension) is int and dimension == 2 and type(images) is int and images == 1,
            "unsupported_texture_shape")
    require(type(mip_count) is int and 1 <= mip_count <= max(width,height).bit_length(),
            "unverified_mip_count")
    require(not tree.get("m_MipsStripped") and not tree.get("m_PlatformBlob") and not tree.get("m_IsPreProcessed"),
            "unsupported_texture_shape")
    require(type(fmt) is int and 0 <= fmt <= 255, "unverified_unity_texture_format")
    if observe_format is not None:
        observe_format(fmt)
    require(fmt in FORMATS, "unsupported_unity_texture_format")
    layout = FORMATS[fmt]
    lengths = [_level_bytes(max(1,width>>level),max(1,height>>level),layout)
               for level in range(mip_count)]
    total = sum(lengths)
    declared = tree.get("m_CompleteImageSize")
    require(type(declared) is int and declared == total and total <= (MAX_ATLAS_PAYLOAD if atlas else MAX_PAYLOAD),
            "unverified_texture_byte_span")
    return width,height,fmt,lengths[0],total


def _bounded_companion(resolver, source, name, offset, size):
    # A Windows install may serialize offsets into its own .resS companion.
    # No archive URI, arbitrary siblings, path lookup or UnityPy ResourceReader.
    expected = source.name + ".resS"
    require(name == expected, "unverified_stream_namespace")
    matches = resolver.entries.get(expected.casefold(), ())
    require(len(matches) == 1 and matches[0].name == expected,
            "unverified_stream_namespace")
    candidate = matches[0]
    try:
        require(not candidate.is_symlink() and candidate.resolve(strict=True).parent == resolver.data,
                "unverified_stream_namespace")
        before = candidate.stat(follow_symlinks=False)
        require(stat.S_ISREG(before.st_mode), "unverified_stream_namespace")
        with os.fdopen(os.open(candidate, os.O_RDONLY | getattr(os,"O_BINARY",0)
                              | getattr(os,"O_NOFOLLOW",0)), "rb") as stream:
            now = os.fstat(stream.fileno())
            require(stat.S_ISREG(now.st_mode) and os.path.samestat(before,now),
                    "unverified_stream_namespace")
            require(offset <= now.st_size and size <= now.st_size-offset,
                    "unverified_texture_byte_span")
            stream.seek(offset)
            raw = stream.read(size)
            after = os.fstat(stream.fileno())
            require(len(raw) == size and after.st_size == now.st_size and after.st_mtime_ns == now.st_mtime_ns,
                    "unverified_texture_byte_span")
            return raw
    except OSError:
        raise PayloadError("unverified_stream_namespace") from None


def _payload(tree, size, read_companion):
    inline = tree.get("image data") if "image data" in tree else tree.get("image_data")
    require(not ("image_data" in tree and "image data" in tree) and type(inline) is bytes,
            "unverified_inline_payload")
    stream = tree.get("m_StreamData")
    require(isinstance(stream,dict) and set(stream) == {"offset","size","path"},
            "unverified_stream_metadata")
    offset,length,name = (stream[k] for k in ("offset","size","path"))
    require(type(offset) is int and 0 <= offset < 1 << 64 and type(length) is int and
            0 <= length <= MAX_ATLAS_PAYLOAD and isinstance(name,str),
            "unverified_stream_metadata")
    if inline:
        require((offset,length,name) == (0,0,"") and len(inline) == size,
                "unverified_texture_byte_span")
        return "inline",inline
    require(length == size and name, "unverified_texture_byte_span")
    return "companion",read_companion(name,offset,length)


def _read_verified_texture(identity,resolver,bundle_source,consume):
    """Return the private payload provenance and PICA base-level bytes."""
    if isinstance(identity,(list,tuple)) and len(identity) == 4:
        require(bundle_source is not None,"unverified_bundle_texture_lineage")
        try:
            return bundle_source.read_texture(tuple(identity),lambda *body: consume(*body, prefix="bundle_"))
        except BundleTextureError as exc:
            raise PayloadError(str(exc)) from None
        except PayloadError:
            raise
        except Exception:
            raise PayloadError("unverified_bundle_texture_lineage") from None
    try:
        identity = links.identity(identity,"Texture2D")
        source,tree = links.read(identity,resolver)  # strict full typetree parse
        row = resolver.readers[source][identity[1]]
    except Exception:
        raise PayloadError("unverified_texture_identity") from None
    return consume(tree,row,lambda n,o,l:_bounded_companion(resolver,source,n,o,l))


def prepare_texture(identity,resolver,bundle_source=None):
    """Return private payload provenance and native bytes for one full texture."""
    return _read_verified_texture(identity,resolver,bundle_source,_prepare)


def _read_encoded(tree,row,read_companion,*,atlas=False,observe_format=None):
    width,height,fmt,base_size,full_size = _source_shape(tree,row,atlas=atlas,observe_format=observe_format)
    origin,encoded = _payload(tree,full_size,read_companion)
    # BC7 modes are encoded as a unary index in the first byte of each block.
    # A zero byte specifies no legal mode; do not let the decoder substitute
    # default pixels on malformed data (including any declared mip tail).
    require(fmt != 25 or all(encoded[i] for i in range(0,full_size,16)),
            "invalid_bc7_block_mode")
    return origin,encoded,(width,height),fmt,base_size


def _decode(tree,row,read_companion,*,atlas=False,observe_format=None):
    origin,encoded,dimensions,fmt,base_size=_read_encoded(
        tree,row,read_companion,atlas=atlas,observe_format=observe_format)
    width,height=dimensions
    return origin,_decode_pixels(encoded,width,height,fmt,base_size,row),dimensions


def _decode_pixels(encoded,width,height,fmt,base_size,row):
    try:
        # Invoke UnityPy's decoder directly on validated bytes. The convenient
        # Texture2D.image property would open ResourceReader paths on its own.
        from UnityPy.export.Texture2DConverter import parse_image_data
        image = parse_image_data(encoded[:base_size],width,height,fmt,row.version,
                                 row.platform,flip=False)
        if fmt == 3 and image.mode == "RGB":
            image = image.convert("RGBA")  # RGB24 has no stored alpha.
        require(image.mode=="RGBA" and image.size==(width,height),"texture_rgba8_decode_unverified")
        return image
    except Exception:
        raise PayloadError("texture_rgba8_decode_unverified") from None


def _prepare(tree,row,read_companion,prefix=""):
    origin,image,dimensions=_decode(tree,row,read_companion)
    return prefix+origin,pack_decoded_rgba8(image,authored_size=dimensions)


def prepare_atlas_pages(identity,authored_size,resolver,bundle_source=None,*,region=None,halo=1,observe_format=None):
    """Return origin and streaming native pages for an exact authored atlas.

    Caller obtains identity and dimensions from a strict PackedAtlasReceipt.
    Use region only after independently verifying the Unity rectangle's
    conversion to decoded scanline coordinates.
    """
    def consume(tree,row,read_companion,prefix=""):
        origin,encoded,size,fmt,base_size=_read_encoded(
            tree,row,read_companion,atlas=True,observe_format=observe_format)
        require(size==authored_size,"unverified_atlas_authored_size")
        width,height=size
        if fmt==25:
            source=Bc7AtlasPageSource(prefix+origin,encoded[:base_size],size,
                                      pages.plan(*size,region=region,halo=halo),row.version,row.platform)
            return source.origin,(source.read(i) for i in range(source.page_count))
        image=_decode_pixels(encoded,width,height,fmt,base_size,row)
        rgba=image.tobytes("raw","RGBA",width*4,1)
        return prefix+origin,pages.tiles(width,height,rgba,region=region,halo=halo)
    return _read_verified_texture(identity,resolver,bundle_source,consume)


@dataclass(frozen=True)
class Bc7AtlasPageSource:
    """Request one bounded native page without decoding the whole atlas.

    Holds only the verified compressed base level after opening. The owner
    must include stored_bytes in its builder-side compressed source budget.
    Bundle verification/extraction may still read a full bundle/container.
    """
    origin: str
    _encoded: bytes = field(repr=False)
    _size: tuple = field(repr=False)
    _pages: tuple = field(repr=False)
    _version: object = field(repr=False)
    _platform: int

    @property
    def stored_bytes(self):
        return len(self._encoded)

    @property
    def page_count(self):
        return len(self._pages)

    def read(self, ordinal):
        require(type(ordinal) is int and 0<=ordinal<len(self._pages),"invalid_atlas_page_ordinal")
        page=self._pages[ordinal]
        x,y,w,h=page.source_rect
        # BC7 blocks are independent. Extract only the covering 4x4 blocks,
        # then crop back to the original source basis (never a Unity UV flip).
        stride=(self._size[0]+3)//4
        left,top=x//4,y//4
        right,bottom=(x+w+3)//4,(y+h+3)//4
        require(right<=stride and bottom<=(self._size[1]+3)//4,
                "unverified_atlas_bc7_window")
        window=b"".join(self._encoded[16*(j*stride+left):16*(j*stride+right)]
                        for j in range(top,bottom))
        dx,dy=x-left*4,y-top*4
        ww,hh=4*(right-left),4*(bottom-top)
        require(ww<=pages.MAX_PAGE_EDGE+4 and hh<=pages.MAX_PAGE_EDGE+4
                and len(window)==(right-left)*(bottom-top)*16,"unverified_atlas_bc7_window")
        try:
            from UnityPy.export.Texture2DConverter import parse_image_data
            image=parse_image_data(window,ww,hh,25,self._version,self._platform,flip=False)
            require(image.mode=="RGBA" and image.size==(ww,hh),"texture_rgba8_decode_unverified")
            image=image.crop((dx,dy,dx+w,dy+h))
            return page,pack_decoded_rgba8(image,authored_size=(w,h))
        except Exception:
            raise PayloadError("texture_rgba8_decode_unverified") from None


def open_bc7_atlas_page_source(identity,authored_size,resolver,bundle_source=None,*,halo=1):
    """Verify exact original BC7 input once; retain only reusable compressed bytes."""
    def consume(tree,row,read_companion,prefix=""):
        origin,encoded,size,fmt,base_size=_read_encoded(tree,row,read_companion,atlas=True)
        require(fmt==25,"unsupported_atlas_page_source_format")
        require(size==authored_size,"unverified_atlas_authored_size")
        return Bc7AtlasPageSource(prefix+origin,encoded[:base_size],size,
                                  pages.plan(*size,halo=halo),row.version,row.platform)
    return _read_verified_texture(identity,resolver,bundle_source,consume)


def inspect(rows,resolver,bundle_source=None):
    texture_ids = set()
    for _,sprite,__,materials in rows:
        if sprite is not None:
            texture_ids.add(sprite["texture"])
            if sprite.get("alpha_texture") is not None:
                texture_ids.add(sprite["alpha_texture"])
        for _,material in materials:
            if material is not None:
                texture_ids.update(t["texture"] for t in material["textures"].values()
                                   if t["texture"] is not None)
    require(len(texture_ids) <= MAX_TEXTURES, "texture_payload_budget_exceeded")
    counts = Counter()
    packed_bytes = 0
    for identity in texture_ids:
        try:
            origin,native = prepare_texture(identity,resolver,bundle_source)
        except PayloadError as exc:
            counts[str(exc)] += 1
        else:
            counts["packed_" + origin] += 1
            packed_bytes += len(native.payload)
    return {"status":"original_player_pica_texture_inventory",
            "distinct_resolved_textures":len(texture_ids),
            "payload_result_counts":dict(sorted(counts.items())),
            "packed_base_level_bytes":packed_bytes,"covers_native_uv":False,
            "covers_runtime_rendering":False}


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("installation",type=Path)
    ap.add_argument("private_prefab_plan",type=Path)
    ap.add_argument("--bundle-root",type=Path)
    args=ap.parse_args(argv)
    try:
        import UnityPy
        private=json.loads(args.private_prefab_plan.read_text(encoding="utf-8"))
        require(type(private.get("schema")) is int and private["schema"] == 1,
                "unverified_private_texture_plan")
        resolver=LocalExternalResolver(data_directory(args.installation),UnityPy.load)
        bundle_source=None
        def factory(root,tags):
            nonlocal bundle_source
            bundle_source=BundleTextureSource(root,tags)
            return bundle_source
        routes=texture_routes(resolver,private["plan"],args.bundle_root,atlas_factory=factory)
        report=inspect(routes,resolver,bundle_source)
    except Exception:
        print('{"status":"original_player_pica_texture_inventory_unverified"}')
        return 1
    print(json.dumps(report,sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
