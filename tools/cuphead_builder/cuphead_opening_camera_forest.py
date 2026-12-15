"""Build the private Camera hydration record from the verified original prefab."""
from .cuphead_stage_view_state import view_words

UINT32 = (1 << 32) - 1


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
    return (len(owners), slots, wrapper[1], imaging[1], grain[1]), tuple(reversed(path)), view_words("Camera", values)


def emit(record):
    ids, path, state = record
    if len(ids) != 5 or not path or len(state) != 8 or any(
        type(v) is not int or not 0 <= v <= UINT32
        for v in (*ids, *state, *(v for row in path for v in row))
    ) or any(len(row) != 2 for row in path):
        raise ValueError("camera_forest_record")
    def nums(values):
        return ",".join(f"{v}u" for v in values)
    ancestry = ",".join("{" + nums(row) + "}" for row in path)
    return ('#include "cuphead_opening_camera_forest.h"\n'
            'static const CupOpeningCameraAncestor ancestry[]={' + ancestry + '};\n'
            'const CupOpeningCameraForestPlan cup_original_opening_camera_forest={' +
            nums((*ids, len(path))) + ',ancestry,{' + nums(state) + '}};\n').encode("ascii")
