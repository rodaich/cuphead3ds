"""Prove the original camera clone's managed lifecycle targets and absences."""
from .cuphead_collision_layout import blob, table_name, type_name
from .cuphead_boot_prefab_awake_arm import prove_base
from .cuphead_transform_list_proof import at

EVENTS = {"Awake", "OnEnable", "Start"}


def prove(md, methods, sha):
    t = md.game.net.mdtables
    def own(rid, name, base_kind, base_id, expected):
        row = at(t, "TypeDef", rid)
        if (type_name(row) != name or table_name(row.Extends) != base_kind or
                row.Extends.row_index != base_id):
            raise ValueError("opening_camera_lifecycle_type")
        found = [(str(m.row.Name), m.row_index, blob(m.row.Signature))
                 for m in row.MethodList if str(m.row.Name) in EVENTS]
        if sorted(found) != sorted((name, mid, b"\x20\x00\x01") for name, mid in expected):
            raise ValueError("opening_camera_lifecycle_message")
        return row
    own(0xafb, "CupheadRendererCamera", "TypeDef", 0x35c, ())
    engine = own(0x35c, "AbstractMonoBehaviour", "TypeRef", 0x22, (("Awake",0x95f),))
    own(0x3e2, "ChromaticAberrationFilmGrain", "TypeDef", 0xce1, ())
    own(0x3df, "BlurGamma", "TypeDef", 0xce1, ())
    fx_base = own(0xce1, "UnityStandardAssets.ImageEffects.PostEffectsBase", "TypeRef", 0x22,
                 (("OnEnable",0x523a),("Start",0x523d)))
    for row in (engine, fx_base):
        _, linked, mod = md.resolve_ref(t, row.Extends.row)
        if (type_name(linked) != "UnityEngine.MonoBehaviour" or mod != "UnityEngine.CoreModule"
                or any(str(m.row.Name) in EVENTS for m in linked.MethodList)):
            raise ValueError("opening_camera_lifecycle_engine")
    prove_base(md, methods, 0xafb)
    from .cuphead_stage_managed_storage import RawStorage
    from .cuphead_playerinput_layout import playerinput_layout_from_metadata
    from .cuphead_transform_list_proof import GAME
    store=RawStorage(md,sha).build((GAME,"","BlurGamma"),(playerinput_layout_from_metadata(md,sha),))
    field=store["fields"]["0x040056af"]
    if store["object_sizes"]["0x020003df"]!=20 or (field["offset"],field["signature_hex"])!=(2,"0602"):
        raise ValueError("opening_camera_lifecycle_blur_layout")
