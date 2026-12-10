"""Accept a private original Unity frame only after independent source attestation.

Unity's CPU clip matrix is not the PICA200 GPU clip matrix. This verifier does
not guess GPU viewport mapping, coordinate rotation or depth conversion.
"""
from dataclasses import dataclass, field
import re
import struct


class CameraObservationError(ValueError):
    pass


def need(ok,label):
    if not ok:
        raise CameraObservationError(label)


MATRIX=("camera_view","camera_projection_gl","renderer_local_to_world")
META=("binding_sha256","engine_image_sha256","unity_version","process_word_bytes",
      "frame","pixel_width","pixel_height","culling_mask")
FIELDS=set(MATRIX)|set(META)|{"schema","viewport_rect"}


@dataclass(frozen=True,repr=False)
class OrthographicSourceFrame:
    frame: int
    pixel_dimensions: tuple
    culling_mask: int
    matrices: tuple=field(repr=False)
    viewport: tuple=field(repr=False)


def words(raw,n):
    need(type(raw) is list and len(raw)==n and
         all(type(x) is int and -(1<<31)<=x<(1<<31) for x in raw),"camera_observation_word_shape")
    result=tuple(x&0xffffffff for x in raw)
    need(all(x&0x7f800000!=0x7f800000 for x in result),"camera_observation_nonfinite")
    return result


def verify(observation,expected):
    need(type(observation) is dict and set(observation)==FIELDS and
         observation.get("schema")=="cuphead-unity-orthographic-matrices-v1" and
         type(expected) is dict and set(expected)==set(META),"camera_observation_schema")
    need(all(type(observation[k]) is type(expected[k]) and observation[k]==expected[k] for k in META),
         "camera_observation_source_mismatch")
    need(all(type(expected[k]) is str and re.fullmatch(r"[a-f0-9]{64}",expected[k])
             for k in META[:2]) and type(expected["unity_version"]) is str and
         re.fullmatch(r"2017\.\d+\.\d+f\d+",expected["unity_version"]),
         "camera_observation_image_or_runtime_mismatch")
    need(all(type(expected[k]) is int for k in META[3:]) and expected["process_word_bytes"] in (4,8) and
         0<=expected["frame"]<1<<31 and -(1<<31)<=expected["culling_mask"]<(1<<31) and
         all(0<expected[k]<=16384 for k in ("pixel_width","pixel_height")),
         "camera_observation_authored_bounds")
    matrices=tuple(words(observation[k],16) for k in MATRIX)
    for matrix in matrices:
        need(not any(x&0x7fffffff for x in matrix[12:15]) and matrix[15]==0x3f800000,
             "camera_observation_not_affine")
    viewport=words(observation["viewport_rect"],4)
    x,y,w,h=(struct.unpack("<f",struct.pack("<I",n))[0] for n in viewport)
    need(0<=x<1 and 0<=y<1 and 0<w<=1 and 0<h<=1 and x+w<=1 and y+h<=1,
         "camera_observation_viewport_bounds")
    return OrthographicSourceFrame(expected["frame"],(expected["pixel_width"],expected["pixel_height"]),
                                   expected["culling_mask"]&0xffffffff,matrices,viewport)
