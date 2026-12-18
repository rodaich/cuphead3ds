"""Join private original title UV and CPU camera evidence from one observer."""
from __future__ import annotations
from dataclasses import dataclass, field
import json
import re

from . import cuphead_orthographic_observation as camera
from .cuphead_sprite_uv_observation import ExpectedSpriteUv, accept_observed_sprite_uv


@dataclass(frozen=True, repr=False)
class TitleDrawObservation:
    camera: camera.OrthographicSourceFrame = field(repr=False)
    sprite_uv: object = field(repr=False)


def verify(record, *, verified_pair_sha256, expected_camera, expected_sprite, expected_material_ordinal, mesh):
    """Both bindings and pair ID must come from independent original identity proof.

    This does not establish sampler/scanline basis, visibility, draw order or
    GPU clip transforms, and the private record must never be published.
    """
    fields={"schema","pair_sha256","build_index","frame","material_ordinal","sprite_uv","camera"}
    camera.need(type(record) is dict and set(record)==fields and record["schema"]=="cuphead-unity-title-draw-v1",
                "title_draw_observation_schema")
    camera.need(type(verified_pair_sha256) is str and re.fullmatch(r"[a-f0-9]{64}",verified_pair_sha256) and
                record["pair_sha256"]==verified_pair_sha256 and type(record["build_index"]) is int and
                record["build_index"]==1 and type(expected_material_ordinal) is int and
                0<=expected_material_ordinal<256 and type(record["material_ordinal"]) is int and
                record["material_ordinal"]==expected_material_ordinal,"title_draw_observation_binding")
    checked=camera.verify(record["camera"],expected_camera)
    camera.need(type(record["frame"]) is int and record["frame"]==checked.frame and
                type(expected_sprite) is ExpectedSpriteUv and
                (expected_sprite.engine_image_sha256,expected_sprite.unity_version,expected_sprite.process_word_bytes)
                ==tuple(expected_camera[k] for k in ("engine_image_sha256","unity_version","process_word_bytes")),
                "title_draw_observation_frame_or_engine_mismatch")
    raw=record["sprite_uv"]
    camera.need(type(raw) is str and 0<len(raw)<=5_000_000,"title_draw_observation_uv_payload")
    try:
        uv=json.loads(raw)
    except (ValueError, RecursionError):
        raise camera.CameraObservationError("title_draw_observation_uv_payload") from None
    return TitleDrawObservation(checked,accept_observed_sprite_uv(uv,expected_sprite,mesh))
