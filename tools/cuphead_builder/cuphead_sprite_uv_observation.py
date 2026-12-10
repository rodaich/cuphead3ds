"""Admit exact original Unity Sprite.uv observations, not inferred packed UVs.

This bridge has no authority to identify a runtime Unity object by its name,
size, material, or atlas. The private observer ties live object handles to a
verified source receipt and an authenticated original engine image first.
"""
from dataclasses import dataclass, field
import re
import struct

MAX_VERTICES=65535
MAX_INDEX_WORDS=196608


class SpriteUvObservationError(ValueError):
    """Fixed privacy-safe errors."""


def need(ok,label):
    if not ok:
        raise SpriteUvObservationError(label)


@dataclass(frozen=True)
class ExpectedSpriteUv:
    # Digests are independently verified by the private original runner. The
    # binding digest scopes one exact renderer/sprite/texture/material choice,
    # not a runtime object instance ID that could change between launches.
    binding_sha256: str = field(repr=False)
    engine_image_sha256: str = field(repr=False)
    unity_version: str
    process_word_bytes: int
    dimensions: tuple
    runtime_asset_binding_authenticated: bool = False


@dataclass(frozen=True)
class BoundSpriteUv:
    dimensions: tuple
    normalized_uv_words: tuple = field(repr=False)
    submesh_triangles: tuple = field(repr=False)
    covers_scanline_basis: bool = False
    covers_sampler_state: bool = False


def word(value):
    need(type(value) is int and -0x80000000<=value<=0xffffffff,"sprite_uv_invalid_bit_word")
    w=value&0xffffffff
    need((w&0x7f800000)!=0x7f800000,"sprite_uv_nonfinite_bit_word")
    return w


def mesh_word(value):
    need(type(value) in (int,float),"sprite_uv_invalid_source_vertex")
    try:
        raw=struct.pack("<f",value)
    except (OverflowError,struct.error):
        raise SpriteUvObservationError("sprite_uv_invalid_source_vertex") from None
    need(struct.unpack("<f",raw)[0]==value,"sprite_uv_invalid_source_vertex")
    return word(struct.unpack("<I",raw)[0])


def accept_observed_sprite_uv(observation,expected,mesh):
    """Cross-check the observed Unity UV array against exact source mesh order.

    Use original Unity-normalized UV binary32 words only; never interpret
    serialized UV0 or uvTransform as the runtime coordinate source. Atlas
    row-origin, sampler, clipping, material properties and GPU draw still
    require independent evidence.
    """
    need(type(expected) is ExpectedSpriteUv and expected.runtime_asset_binding_authenticated is True and
         all(type(s) is str and re.fullmatch(r"[a-f0-9]{64}",s) is not None
             for s in (expected.binding_sha256,expected.engine_image_sha256)) and
         type(expected.unity_version) is str and re.fullmatch(r"2017\.\d+\.\d+f\d+",expected.unity_version) and
         type(expected.process_word_bytes) is int and expected.process_word_bytes in (4,8) and type(expected.dimensions) is tuple and
         len(expected.dimensions)==2 and all(type(n) is int and 1<=n<=4096 for n in expected.dimensions),
         "sprite_uv_unverified_oracle_binding")
    keys={"schema","binding_sha256","engine_image_sha256","unity_version","process_word_bytes",
          "width","height","position_xy_words","normalized_uv_xy_words","triangle_indices"}
    need(type(observation) is dict and set(observation)==keys and
         observation["schema"]=="cuphead-observed-unity-sprite-uv-v1" and
         tuple(observation[k] for k in ("binding_sha256","engine_image_sha256","unity_version","process_word_bytes",
             "width","height"))==(expected.binding_sha256,expected.engine_image_sha256,expected.unity_version,
                                                   expected.process_word_bytes,*expected.dimensions) and
         all(type(observation[k]) is int for k in ("width","height","process_word_bytes")),
         "sprite_uv_observation_provenance_mismatch")
    need(type(mesh) is dict,"sprite_uv_unsupported_mesh_shape")
    pos,sub=mesh.get("positions"),mesh.get("submesh_triangles")
    need(isinstance(pos,(tuple,list)) and 0<len(pos)<=MAX_VERTICES and
         all(isinstance(p,(tuple,list)) and len(p)==3 for p in pos) and
         isinstance(sub,(tuple,list)) and len(sub)==1 and isinstance(sub[0],(tuple,list)) and
         0<len(sub[0])<=MAX_INDEX_WORDS//3 and
         all(isinstance(t,(tuple,list)) and len(t)==3 for t in sub[0]),
         "sprite_uv_unsupported_mesh_shape")
    need(all(mesh_word(p[2]) in (0,0x80000000) for p in pos),"sprite_uv_unsupported_source_depth")
    coords,uv,idx=(observation[k] for k in ("position_xy_words","normalized_uv_xy_words","triangle_indices"))
    need(type(coords) is list and type(uv) is list and type(idx) is list and
         len(coords)==len(uv)==len(pos)*2 and len(idx)==len(sub[0])*3,
         "sprite_uv_observation_mesh_size_mismatch")
    need(tuple(word(x) for x in coords)==tuple(mesh_word(a) for p in pos for a in p[:2]),
         "sprite_uv_observation_vertex_order_mismatch")
    exact_idx=tuple(n for t in sub[0] for n in t)
    need(all(type(n) is int and 0<=n<len(pos) for n in (*idx,*exact_idx)) and tuple(idx)==exact_idx,
         "sprite_uv_observation_index_order_mismatch")
    uv=tuple(word(x) for x in uv)
    need(all(w==0x80000000 or w<=0x3f800000 for w in uv),"sprite_uv_outside_texture")
    return BoundSpriteUv(expected.dimensions,tuple(zip(uv[::2],uv[1::2])),tuple(map(tuple,sub[0])))
