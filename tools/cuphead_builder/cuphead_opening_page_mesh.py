"""Generate private ARM11 startup and title mesh data from authenticated Unity receipts."""
from dataclasses import dataclass, field
import hashlib
import json
import re

from .cuphead_pica_page_geometry import prepare_single_page_sprite
from .cuphead_prefab_sprite_runtime import encode
from .cuphead_stage_sprite_sources import namespace, need, scene_scope
from .cuphead_sprite_mesh import read_sprite_mesh


@dataclass(frozen=True)
class OpeningMeshObservation:
    renderer: tuple
    material_ordinal: int
    expected: object = field(repr=False)
    observed_uv: dict = field(repr=False)
    sampling: object = field(repr=False)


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
         all(type(x) is OpeningMeshObservation for x in observations) and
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
        need(color is not None and alpha is None and item.sampling.texture_key==color and
             item.expected.binding_sha256==fingerprint and item.sampling.binding_sha256==fingerprint,
             "boot_mesh_binding_mismatch")
        mesh=prepare_single_page_sprite(item.observed_uv,item.expected,mesh_loader(row.links.sprite.target),
                                       item.sampling,archive_geometry)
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
