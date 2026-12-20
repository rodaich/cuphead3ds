"""Build the private Camera hydration record from the verified original prefab."""
from .cuphead_stage_view_state import f32_word, view_words

UINT32 = (1 << 32) - 1


def render_words(values):
    """Recover the authored target and clear policy, not a guessed live camera."""
    def scalar(name, lo, hi):
        x = values.get(name)
        if type(x) is not int or not lo <= x <= hi:
            raise ValueError("camera_render_scalar")
        return x

    def vector(name, keys):
        v = values.get(name)
        if type(v) is not dict or set(v) != set(keys):
            raise ValueError("camera_render_vector")
        return tuple(f32_word(v[k]) for k in keys)

    clear = scalar("m_ClearFlags", 1, 4)
    display = scalar("m_TargetDisplay", 0, 0x7fffffff)
    background = vector("m_BackGroundColor", ("r", "g", "b", "a"))
    viewport = vector("m_NormalizedViewPortRect", ("x", "y", "width", "height"))
    target = values.get("m_TargetTexture")
    if type(target) is not dict or set(target) != {"m_FileID", "m_PathID"}:
        raise ValueError("camera_render_target")
    file_id, path_id = target["m_FileID"], target["m_PathID"]
    if (type(file_id) is not int or not 0 <= file_id <= 0x7fffffff or
        type(path_id) is not int or not -(1 << 63) <= path_id < 1 << 63 or
        (not path_id and file_id)):
        raise ValueError("camera_render_target")
    return (clear, display, file_id, path_id & UINT32, path_id >> 32 & UINT32,
            *background, *viewport)


def plan(owners, renderer, row, camera, values):
    def need(ok):
        if not ok:
            raise ValueError("camera_forest_affinity")
    need(row["site"] == 2 and 0 < len(owners) <= 1024)
    parents, located, transforms = [], {}, []
    slots = 0
    for i, owner in enumerate(owners):
        parent = owner["parent"]
        need(parent is None if i == 0 else type(parent) is int and 0 <= parent < i)
        parents.append(parent)
        pose = []
        for component in owner["components"]:
            key = component["scope"]
            need(key not in located and slots < 4096)
            kind = component["kind"]
            located[key] = i, slots, kind
            if kind in ("Transform", "RectTransform"):
                pose.append((slots, kind))
            slots += 1
        need(len(pose) == 1)
        transforms.append(pose[0])
    wrapper, imaging, grain = (located.get(key) for key in (renderer, camera, row["component"]))
    need(wrapper and imaging and grain and wrapper[0] == 0 and
         wrapper[2] == grain[2] == "MonoBehaviour" and imaging[2] == "Camera" and
         imaging[0] == grain[0] and owners[imaging[0]]["scope"] == row["owner"])
    path, i = [], imaging[0]
    while i is not None:
        slot, kind = transforms[i]
        need(kind == "Transform")
        path.append((i, slot))
        i = parents[i]
    return (len(owners), slots, wrapper[1], imaging[1], grain[1]), tuple(reversed(path)), view_words("Camera", values), render_words(values)


def emit(record):
    ids, path, state, render = record
    if len(ids) != 5 or not path or len(state) != 8 or len(render) != 13 or any(
        type(v) is not int or not 0 <= v <= UINT32
        for v in (*ids, *state, *render, *(v for row in path for v in row))
    ) or any(len(row) != 2 for row in path):
        raise ValueError("camera_forest_record")
    def nums(values):
        return ",".join(f"{v}u" for v in values)
    ancestry = ",".join("{" + nums(row) + "}" for row in path)
    return ('#include "cuphead_opening_camera_forest.h"\n'
            'static const CupOpeningCameraAncestor ancestry[]={' + ancestry + '};\n'
            'const CupOpeningCameraForestPlan cup_original_opening_camera_forest={' +
            nums((*ids, len(path))) + ',ancestry,{' + nums(state) + '},{' +
            nums(render[:5]) + ',{' + nums(render[5:9]) + '},{' + nums(render[9:]) +
            '}}};\n').encode("ascii")


def clone_plan(resources, owners, managed):
    """Use exact serialized local transforms and independently verified layouts."""
    from .cuphead_boot_prefab_spatial import spatial_state
    from .cuphead_prefab_binding import ENGINE_TAGS, size_ok
    from .cuphead_prefab_engine_abi import probe_native_prefab_engine_sizes
    from .cuphead_transform_list_proof import GAME
    from .cuphead_stage_graph import script_header

    sizes = probe_native_prefab_engine_sizes()
    spatial = spatial_state(resources, owners)
    if any(row["rect"] for row in spatial):
        raise ValueError("camera_clone_rect_unsupported")

    components, behaviours = [], []
    for i, owner in enumerate(owners):
        for component in owner["components"]:
            kind = component["kind"]
            if kind == "MonoBehaviour":
                asm, namespace, name = component["script"]
                if asm not in (GAME, "Assembly-CSharp"):
                    raise ValueError("camera_clone_foreign_script")
                tag, size = managed(namespace, name)
                scope = component["scope"]
                reader = resources.reader(scope)[1]
                if reader.type.name != "MonoBehaviour":
                    raise ValueError("camera_clone_behaviour_type")
                header = script_header(reader)
                link = resources.read(resources.follow(scope,header["m_Script"],"MonoScript"))
                if (tuple(link.get(k) for k in ("m_AssemblyName","m_Namespace","m_ClassName"))
                    != (asm,namespace,name) or
                    resources.follow(scope,header["m_GameObject"],"GameObject") != owner["scope"]):
                    raise ValueError("camera_clone_behaviour_affinity")
                enabled = header.get("m_Enabled")
                if type(enabled) not in (int, bool) or enabled not in (0,1):
                    raise ValueError("camera_clone_behaviour_enabled")
                behaviours.append((len(components),tag,int(enabled)))
            else:
                tag, size = ENGINE_TAGS.get(kind), sizes.get(kind)
            if type(tag) is not int or not size_ok(size):
                raise ValueError("camera_clone_unknown_abi")
            components.append((i, tag, size))
    return spatial, sizes["GameObject"], components, behaviours


def emit_clone(camera, body, *, bind_grain=False, bind_blur=False):
    """An unpublished clone with exact allocated type/pose and Camera state."""
    spatial, owner_size, components, behaviours = body
    ids, _, _, _ = camera
    if len(spatial) != ids[0] or len(components) != ids[1]:
        raise ValueError("camera_clone_plan_mismatch")
    managed_slots = {i: row[1] for i,row in enumerate(components) if 0x02000001 <= row[1] < 0x02f00000}
    if (not 0 < len(behaviours) <= 256 or len(behaviours) != len(managed_slots) or any(
            len(row)!=3 or type(row[0]) is not int or managed_slots.get(row[0])!=row[1] or
            type(row[2]) is not int or row[2] not in (0,1) for row in behaviours)
            or set(row[0] for row in behaviours)!=set(managed_slots)):
        raise ValueError("camera_clone_behaviour_plan")

    blur_slots=[i for i,tag,_ in behaviours if tag==0x020003df]
    if bind_blur and (not bind_grain or len(blur_slots)!=1):
        raise ValueError("camera_clone_blur_slot")

    def tree(value):
        if isinstance(value, (list, tuple)):
            return "{" + ",".join(tree(x) for x in value) + "}"
        if type(value) is not int or not 0 <= value <= UINT32:
            raise ValueError("camera_clone_bad_word")
        return f"{value}u"

    def name(row):
        data = row["name"].encode("utf-16-le", "strict")
        return [int.from_bytes(data[i:i+2], "little") for i in range(0, len(data), 2)]

    layout, names, spans = [], [], []
    for row in spatial:
        if row["rect"]:
            raise ValueError("camera_clone_rect_unsupported")
        parent = UINT32 if row["parent"] is None else row["parent"]
        layout.append((owner_size, parent, row["active"], 1, row["layer"], row["pose"]))
        units = name(row)
        spans.append((len(names),len(units)))
        names.extend(units)
    bind = r'''
#include "cuphead_opening_camera_instance.h"
int cup_original_opening_camera_prepare(uint32_t g,unsigned char **owners,uint32_t n,
    unsigned char **components,uint32_t count,CupOpeningCameraComponents *out,
    CupOpeningShaderResolve resolve,void *context)
{
    if (!out || !resolve) return 0;
    CupOpeningCameraComponents ready;
    if (!cup_original_opening_camera_materialize(g,owners,n,components,count,&ready) ||
        !cup_opening_grain_hydrate(g,ready.effect,&cup_original_opening_grain_source,resolve,context)) return 0;
    out->renderer_camera=ready.renderer_camera;
    out->camera=ready.camera;
    out->effect=ready.effect;
    return 1;
}

int cup_original_opening_camera_bind_instance_split(CupOpeningCameraInstance *instance,
    CupOpeningCameraInstanceServices *storage,unsigned char *prefab,
    const uint8_t *excluded,uint32_t exclusion_count,unsigned char **owners,uint32_t owner_count,
    unsigned char **components,uint32_t component_count,CupOpeningShaderResolve shader,
    void *shader_context,CupOpeningCameraActivate activate,void *context)
{
    if (!instance || instance->owner || !storage || storage->plan || storage->prepare)
        return 0;
    const CupOpeningCameraInstanceServices staged={
        .context=context,.prefab_asset=prefab,.plan=&cup_original_opening_camera_forest,
        .excluded=excluded,.exclusion_count=exclusion_count,.owners=owners,.components=components,
        .owner_count=owner_count,.component_count=component_count,
        .prepare=cup_original_opening_camera_prepare,.shader=shader,.shader_context=shader_context,.activate=activate
    };
    if (!cup_opening_camera_instance_bind(instance,&staged)) return 0;
    *storage=staged;
    instance->services=storage;
    return 1;
}

int cup_original_opening_camera_bind_instance(CupOpeningCameraInstance *instance,
    CupOpeningCameraInstanceServices *storage,unsigned char *prefab,
    const uint8_t *excluded,uint32_t exclusion_count,unsigned char **owners,uint32_t owner_count,
    unsigned char **components,uint32_t component_count,CupOpeningShaderResolve shader,
    CupOpeningCameraActivate activate,void *context)
{
    return cup_original_opening_camera_bind_instance_split(instance,storage,prefab,excluded,exclusion_count,
        owners,owner_count,components,component_count,shader,0,activate,context);
}
''' if bind_grain else ""
    if bind_blur:
        bind=bind.replace('#include "cuphead_opening_camera_instance.h"',
                          '#include "cuphead_opening_camera_instance.h"\n#include "cuphead_opening_blur_source.h"')
        bind=bind.replace("    out->renderer_camera=ready.renderer_camera;",
            f"    if (!cup_opening_blur_hydrate(g,components[{blur_slots[0]}u],&cup_original_opening_blur_source,resolve,context)) return 0;\n"
            "    out->renderer_camera=ready.renderer_camera;")
    return (f'''#include "cuphead_opening_camera_forest.h"
#include "cuphead_prefab_materialize.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
static const CupPrefabOwnerSpec camera_owners[]={tree(layout)};
static const CupPrefabComponentSpec camera_components[]={tree(components)};
static const uint16_t camera_names[]={tree(names or [0])};
static const uint32_t camera_name_spans[][2]={tree(spans)};
static const uint32_t camera_behaviours[][3]={tree(behaviours)};
int cup_original_opening_camera_materialize(uint32_t g,unsigned char **owners,uint32_t n,
    unsigned char **components,uint32_t count,CupOpeningCameraComponents *out)
{{
    if (!g || g!=cup_rt_generation() || n!={ids[0]}u || count!={ids[1]}u ||
        !owners || !components || !out) return 0;
    const unsigned char *names_bound[{ids[0]}];
    for (uint32_t i=0;i<n;++i) {{
        const uint32_t length=camera_name_spans[i][1];
        names_bound[i]=cup_rt_intern_string(camera_names+camera_name_spans[i][0],length);
        if (!names_bound[i]) return 0;
    }}
    CupOpeningCameraComponents ready={{0}};
    if (!cup_u_materialize_scene_forest_with_names(g,camera_owners,n,camera_components,count,1,
                0,0,0,0,0,0,0,0,names_bound,owners,components) ||
        !cup_opening_camera_forest_hydrate(&cup_original_opening_camera_forest,g,
                owners,n,components,count,&ready)) return 0;
    CupAuthoredBehaviour stable[{len(behaviours)}];
    for (uint32_t i=0;i<{len(behaviours)}u;++i) {{
        const uint32_t *b=camera_behaviours[i];
        stable[i]=(CupAuthoredBehaviour){{components[b[0]],b[1],b[2]}};
    }}
    if (!cup_u_restore_authored_behaviour_batch(g,stable,{len(behaviours)}u)) return 0;
    *out=ready;
    return 1;
}}
'''+bind).encode("ascii")
