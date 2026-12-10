"""Private ARM11 round-trip of original renderer asset identities, not drawing."""
from pathlib import Path
import argparse
import json

try:
    from .cuphead_prefab_sprite_links import inspect, identity, need
    from .cuphead_player_template_native import run_private_arm11
except ImportError:
    from cuphead_prefab_sprite_links import inspect, identity, need
    from cuphead_player_template_native import run_private_arm11

NATIVE = Path(__file__).with_name("native")
SOURCES = ("cuphead_unity_sprite_links.c","cuphead_unity_sprite_state.c",
           "cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c")


def encode(rows):
    """Require verified PPtr evidence for all authored slots; share exact file namespace IDs."""
    rows = tuple(rows)
    need(0 < len(rows) <= 1024, "unverified_sprite_binding_rows")
    names, seen = {}, set()
    def key(row, kind):
        name, path, _ = identity(row,kind)
        folded=name.casefold()
        n, spelling=names.setdefault(folded,(len(names)+1,name))
        need(name == spelling,"unverified_sprite_binding_namespace")
        return (n,path & 0xffffffff,(path >> 32) & 0xffffffff)
    def ref(link, kind, renderer_namespace, assets):
        if link.status == "explicit_null":
            need(link.target is None,"unverified_sprite_binding_null")
            return (0,0,0)
        need(link.status in ("resolved_local","resolved_external"),"unverified_sprite_binding_target")
        target=key(link.target,kind)
        need((target[0] == renderer_namespace) == (link.status == "resolved_local"),
             "unverified_sprite_binding_scope")
        assets.setdefault((kind,target),None)
        return target
    assets, encoded = {}, []
    for row in rows:
        renderer=key(row.renderer,"SpriteRenderer")
        need(renderer not in seen and row.source_verified is True
             and row.material_vector_verified is True and len(row.materials) <= 128,
             "unverified_sprite_binding_row")
        seen.add(renderer)
        encoded.append((renderer,ref(row.sprite,"Sprite",renderer[0],assets),
                        tuple(ref(m,"Material",renderer[0],assets) for m in row.materials)))
    return encoded,tuple(assets)


def fixture(rows):
    encoded, assets=encode(rows)
    def ck(k): return "{" + ",".join(f"0x{x:x}u" for x in k) + "}"
    defs, visits = [], []
    for i,(owner,sprite,materials) in enumerate(encoded):
        material=f"m{i}"
        if materials:
            defs.append(f"static const CupRenderObjectKey {material}[]={{"+",".join(map(ck,materials))+"};")
        defs.append(f"static const CupSpriteAuthoredLinks r{i}={{"
                    f"{ck(owner)},{ck(sprite)},{material if materials else '0'},{len(materials)}u}};")
        visits.append(f" if (!witness(&r{i})) return 2;")
    assets_src=",".join(f"{{CUP_U_{kind.upper()}_ASSET,{ck(k)},0}}" for kind,k in assets)
    if not assets_src:
        assets_src="{0,{0,0,0},0}"
    return r"""
#include "cuphead_unity_sprite_links.h"
#include "cuphead_unity_sprite_state.h"
#include "cuphead_object_arena.h"
#include "cuphead_prefab_materialize.h"
#include "cuphead_unity_create.h"
typedef struct { uint32_t type; CupRenderObjectKey key; unsigned char *ref; } Asset;
static Asset assets[] = { @assets@ };
static _Alignas(8) unsigned char arena[524288];
static CupBoundSpriteLinks state;
static const CupPrefabOwnerSpec owner = {
  4u, UINT32_MAX, 1u, CUP_U_TRANSFORM_PLAIN, 0u,
  {{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}}
};

static const unsigned char *resolve(void *context,uint32_t type,CupRenderObjectKey k) {
    (void)context;
    for (unsigned i=0;i<sizeof assets/sizeof assets[0];++i) {
        Asset *a=&assets[i];
        if (a->type==type && a->key.file==k.file && a->key.path_lo==k.path_lo && a->key.path_hi==k.path_hi)
            return a->ref;
    }
    return 0;
}

static const unsigned char *bad_resolve(void *context,uint32_t type,CupRenderObjectKey k) {
    (void)type; (void)k;
    return context;
}

static int witness(const CupSpriteAuthoredLinks *links) {
    unsigned char *owners[1], *parts[2];
    const CupPrefabComponentSpec spec[] = {
        {0,CUP_NATIVE_TRANSFORM,4},{0,CUP_NATIVE_SPRITE_RENDERER,cup_u_sprite_renderer_payload_bytes()}
    };
    if (!cup_u_materialize_prefab_structure(cup_rt_generation(),&owner,1,spec,2,owners,parts))
        return 0;
    /* Per-clone state; the reused test storage is reset before binding another clone. */
    state.generation=0;
    const unsigned char *out=parts[0];
    uint32_t n=99;
    CupRenderObjectKey wrong=links->renderer;
    wrong.file=0;
    if (links->sprite.file) {
        CupRenderObjectKey alias=links->sprite;
        alias.file ^= 0x80000000u;
        unsigned char *wrong_file=cup_u_new_render_asset_identity(CUP_U_SPRITE_ASSET,alias);
        unsigned char *wrong_kind=cup_u_new_render_asset_identity(CUP_U_MATERIAL_ASSET,links->sprite);
        if (!wrong_file || !wrong_kind
            || cup_u_bind_sprite_links(&state,parts[1],links->renderer,links,bad_resolve,wrong_file)
            || cup_u_bind_sprite_links(&state,parts[1],links->renderer,links,bad_resolve,wrong_kind)
            || cup_u_bind_sprite_links(&state,parts[1],links->renderer,links,bad_resolve,0))
            return 0;
    }
    if (cup_u_read_sprite_link(&state,parts[1],&out,&n) || out!=parts[0] || n!=99
        || cup_u_bind_sprite_links(&state,parts[1],wrong,links,resolve,0)
        || !cup_u_bind_sprite_links(&state,parts[1],links->renderer,links,resolve,0)
        || cup_u_bind_sprite_links(&state,parts[1],links->renderer,links,resolve,0)
        || !cup_u_read_sprite_link(&state,parts[1],&out,&n)
        || out!=resolve(0,CUP_U_SPRITE_ASSET,links->sprite) || n!=links->material_count)
        return 0;
    for (uint32_t i=0;i<n;++i)
        if (!cup_u_read_material_link(&state,parts[1],i,&out)
            || out!=resolve(0,CUP_U_MATERIAL_ASSET,links->materials[i]))
            return 0;
    if (cup_u_read_material_link(&state,parts[1],n,&out)
        || cup_u_read_material_link(&state,parts[0],0,&out))
        return 0;
    return 1;
}
@defs@
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    for (unsigned i=0;i<sizeof assets/sizeof assets[0];++i) {
        Asset *a=&assets[i];
        if (a->type && !(a->ref=cup_u_new_render_asset_identity(a->type,a->key))) return 1;
    }
    @visits@
    return 0;
}
""".replace("@assets@",assets_src).replace("@defs@","\n".join(defs)).replace("@visits@","\n".join(visits))


def verify(rows, compiler):
    rows=tuple(rows)
    run_private_arm11(fixture(rows),compiler,extra_sources=SOURCES)
    return {"status":"original_renderer_link_native_witness","verified_rows":len(rows),
            "covers_graphics_asset_loading":False,"covers_rendering":False,
            "covers_runtime_prefab_instantiation":False}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation",type=Path)
    parser.add_argument("private_plan",type=Path)
    parser.add_argument("--cc",required=True)
    opt=parser.parse_args(argv)
    try:
        export=json.loads(opt.private_plan.read_text(encoding="utf-8"))
        need(type(export.get("schema")) is int and export["schema"]==1, "unverified_sprite_binding_plan")
        print(json.dumps(verify(inspect(opt.installation,export["plan"]),opt.cc),sort_keys=True))
        return 0
    except Exception:
        print('{"status":"original_renderer_link_native_witness_unverified"}')
        return 1


if __name__=="__main__":
    raise SystemExit(main())
