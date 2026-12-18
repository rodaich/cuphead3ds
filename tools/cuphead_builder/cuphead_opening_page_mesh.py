"""Generate private ARM11 startup and title mesh data from authenticated Unity receipts."""
from dataclasses import dataclass, field
import hashlib
import json
import re

from .cuphead_pica_page_geometry import VerifiedPageSampling, _prepare_bound_single_page_sprite, prepare_single_page_sprite
from .cuphead_prefab_sprite_runtime import encode
from .cuphead_stage_sprite_sources import namespace, need, scene_scope
from .cuphead_sprite_mesh import read_sprite_mesh
from .cuphead_sprite_uv_observation import ExpectedSpriteUv
from .cuphead_title_draw_observation import verify as verify_title_observation


@dataclass(frozen=True)
class OpeningMeshObservation:
    renderer: tuple
    material_ordinal: int
    expected: object = field(repr=False)
    observed_uv: dict = field(repr=False)
    sampling: object = field(repr=False)


@dataclass(frozen=True)
class TitleMeshObservation:
    renderer: tuple
    material_ordinal: int
    camera: tuple
    expected: ExpectedSpriteUv = field(repr=False)
    expected_camera: dict = field(repr=False)
    record: dict = field(repr=False)
    sampling: VerifiedPageSampling = field(repr=False)


_SCOPES={
    0:("cuphead-original-opening-page-binding-v1","cup_original_boot_page_meshes"),
    1:("cuphead-original-title-page-binding-v1","cup_original_title_page_meshes"),
}


def binding_sha256(world,row,ordinal,*,build_index=0):
    """Scope a Windows observation to the exact original source/material slot.

    The private observer still has to bind that identity to real Unity
    runtime objects. Computing this digest is not runtime authentication.
    """
    index,level,_=scene_scope(world)
    digest=world.get("serialized_sha256")
    links=row.links
    receipt=row.texture_receipt
    need(type(build_index) is int and index==build_index and index in _SCOPES and type(digest) is str and re.fullmatch(r"[0-9a-f]{64}",digest) and
         links.renderer[0]==level and type(ordinal) is int and 0<=ordinal<len(links.materials) and
         links.sprite.status in ("resolved_local","resolved_external") and
         links.materials[ordinal].status in ("resolved_local","resolved_external") and
         type(receipt) is dict and receipt.get("sprite")==links.sprite.target and
         receipt.get("texture") is not None and "alpha_texture" in receipt and
         receipt["alpha_texture"] is None,"boot_mesh_unverified_color_material")
    identity=(_SCOPES[index][0],digest,links.renderer,
              links.sprite.target,ordinal,links.materials[ordinal].target,receipt["texture"])
    return hashlib.sha256(json.dumps(identity,separators=(",",":"),ensure_ascii=True).encode("ascii")).hexdigest()


def title_draw_digests(world,row,ordinal,camera):
    """Tie the pair label to original level1's exact decoded component slots.

    This does not find live Unity objects. A private observer must still
    independently resolve both authored slots to the actual same-frame objects.
    """
    sprite_binding=binding_sha256(world,row,ordinal,build_index=1)
    _,level,_=scene_scope(world)
    def slot(identity,kind):
        need(type(identity) is tuple and len(identity)==3 and identity[0]==level and
             type(identity[1]) is int and identity[1]!=0 and identity[2]==kind,
             "title_mesh_wrong_component_key")
        matches=[(owner["game_object"],n) for root in world.get("roots",())
                 for owner in root["owners"] for n,c in enumerate(owner["components"])
                 if c["type"]==kind and c["path_id"]==identity[1] and c["source_status"]=="decoded"]
        need(len(matches)==1,"title_mesh_unverified_component_slot")
        return (identity,*matches[0])
    camera_slot=slot(camera,"Camera")
    renderer_slot=slot(row.links.renderer,"SpriteRenderer")
    need((row.owner,row.ordinal)==((level,renderer_slot[1],"GameObject"),renderer_slot[2]),
         "title_mesh_renderer_owner_slot_mismatch")
    def digest(*value):
        return hashlib.sha256(json.dumps(value,separators=(",",":"),ensure_ascii=True).encode("ascii")).hexdigest()
    camera_binding=digest("cuphead-original-title-camera-slot-v1",world["serialized_sha256"],
                          camera_slot,renderer_slot)
    return camera_binding,digest("cuphead-original-title-camera-sprite-pair-v1",camera_binding,sprite_binding)


def original_mesh_loader(resolver):
    def get(identity):
        path=namespace(resolver,identity[0])
        need(resolver.cache[path].get(identity[1])==identity[2]=="Sprite","boot_mesh_wrong_original_source")
        return read_sprite_mesh(resolver.readers[path][identity[1]])
    return get


def emit_c(world,rows,bindings,archive_geometry,observations,mesh_loader=None,*,build_index=0):
    """Emit only selected, genuine one-page meshes, not a draw order or image.

    Inputs come from the same private scene, renderer traversal and archive
    conversion. No fallback to a serialized UV0, other renderer or material.
    An absent observation means no compiled row, never a blank fake mesh.
    """
    need(type(build_index) is int and build_index in _SCOPES and
         scene_scope(world)[0]==build_index,"boot_mesh_wrong_scene")
    # A title catalog is only available from actual matched observations.
    # Empty boot catalogs are allowed because the opening has dynamic FX.
    rows,bindings,observations=tuple(rows),tuple(bindings),tuple(observations)
    need(build_index==0 or observations,"title_mesh_missing_observations")
    need(len(rows)==len(bindings)<=256 and len(observations)<=256 and
         all(type(x) is (TitleMeshObservation if build_index==1 else OpeningMeshObservation) for x in observations) and
         (not observations or callable(mesh_loader)),
         "boot_mesh_unverified_inventory")
    source=tuple(r.links for r in rows)
    encoded,_=encode(source) if source else ((),())
    by_renderer={}
    for row,keys,binding in zip(rows,encoded,bindings):
        raw,color,alpha=binding
        need(raw==row.links.renderer and raw not in by_renderer,"boot_mesh_unverified_routes")
        by_renderer[raw]=(row,keys,color,alpha)
    observed=set()
    data=['#include "cuphead_sprite_projection.h"']
    entries=[]

    def words(values):
        return "{"+",".join(f"{x}u" for x in values)+"}"
    def array(typ,name,value,shape=""):
        data.append(f"static const {typ} {name}[]{shape}={{"+",".join(words(x) for x in value)+"};")
    for i,item in enumerate(observations):
        slot=(item.renderer,item.material_ordinal)
        need(slot not in observed and item.renderer in by_renderer,"boot_mesh_duplicate_or_unknown_renderer")
        observed.add(slot)
        row,(renderer,sprite,materials),color,alpha=by_renderer[item.renderer]
        ordinal=item.material_ordinal
        fingerprint=binding_sha256(world,row,ordinal,build_index=build_index)
        need(color is not None and alpha is None and type(item.sampling) is VerifiedPageSampling and
             type(item.expected) is ExpectedSpriteUv and item.sampling.texture_key==color and
             item.expected.binding_sha256==fingerprint and item.sampling.binding_sha256==fingerprint,
             "boot_mesh_binding_mismatch")
        source_mesh=mesh_loader(row.links.sprite.target)
        if build_index==1:
            camera_binding,pair=title_draw_digests(world,row,ordinal,item.camera)
            need(type(item.expected_camera) is dict and item.expected_camera.get("binding_sha256")==camera_binding,
                 "title_mesh_camera_binding_mismatch")
            verified=verify_title_observation(item.record,verified_pair_sha256=pair,
                expected_camera=item.expected_camera,expected_sprite=item.expected,
                expected_material_ordinal=ordinal,mesh=source_mesh)
            mesh=_prepare_bound_single_page_sprite(verified.sprite_uv,fingerprint,source_mesh,
                                                  item.sampling,archive_geometry)
        else:
            mesh=prepare_single_page_sprite(item.observed_uv,item.expected,source_mesh,item.sampling,archive_geometry)
        xyz,uv,indices=f"xyz_{i}",f"uv_{i}",f"indices_{i}"
        array("uint32_t",xyz,mesh.local_xyz_words,"[3]")
        array("uint32_t",uv,mesh.page_uv_words,"[2]")
        data.append(f"static const uint16_t {indices}[]={words(mesh.indices)};")
        entry=",".join((words(renderer),words(sprite),words(materials[ordinal]),words(mesh.page_key),
                       xyz,uv,indices,f"{len(mesh.local_xyz_words)}u",f"{len(mesh.indices)}u"))
        entries.append("  {{"+entry+"},"+f"{ordinal}u"+"}")
    if entries:
        data.append("static const CupOpeningPageMeshRow rows[]={\n"+",\n".join(entries)+"\n};")
    data.append(f"const CupOpeningPageMeshCatalog {_SCOPES[build_index][1]}={{"+
                f"{len(entries)}u,"+("rows" if entries else "0")+"};")
    return "\n".join(data)+"\n"
