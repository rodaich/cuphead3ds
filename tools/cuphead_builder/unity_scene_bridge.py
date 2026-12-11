"""Generic Unity serialized hierarchy to the bounded SCN1 scene contract.

The caller supplies a local scene and explicit native callback bindings. This
module preserves object identity and parent links; it does not translate game
logic, MonoBehaviours, meshes, animation, or cross-file prefab dependencies.
"""
import argparse
import json
from pathlib import Path
from synthetic_scene_runtime import MAX_OBJECTS, scene_bytes

ROOT = 0xffffffff

class SceneBridgeError(ValueError):
    pass

def integer(value, description):
    if type(value) is not int:
        raise SceneBridgeError(f"{description} must be an integer")
    return value

def local_ptr(ptr, description):
    file_id = integer(ptr["m_FileID"], description + " file ID")
    path_id = integer(ptr["m_PathID"], description + " path ID")
    if file_id != 0:
        raise SceneBridgeError(f"{description}: external reference not supported")
    return path_id

def collect_hierarchy(objects):
    """Accept UnityPy ObjectReader objects from one serialized file."""
    game_objects, transforms = {}, {}
    owner = None
    for obj in objects:
        kind = obj.type.name
        if kind not in ("GameObject", "Transform", "RectTransform"):
            continue
        if owner is None:
            owner = obj.assets_file
        elif obj.assets_file is not owner:
            raise SceneBridgeError("multiple serialized files: select exactly one")
        path_id = integer(obj.path_id, "path ID")
        if not path_id:
            raise SceneBridgeError("zero object path ID")
        if path_id in game_objects or path_id in transforms:
            raise SceneBridgeError(f"duplicate path ID {path_id}")
        value = obj.read_typetree()
        if kind == "GameObject":
            active = value["m_IsActive"]
            if type(active) not in (bool, int) or active not in (0,1):
                raise SceneBridgeError(f"invalid active state for {path_id}")
            game_objects[path_id] = int(active)
        else:
            transforms[path_id] = (local_ptr(value["m_GameObject"],"transform owner"),
                                   local_ptr(value["m_Father"],"transform parent"))
    if not game_objects or len(game_objects)>MAX_OBJECTS:
        raise SceneBridgeError(f"scene size must be in 1..{MAX_OBJECTS}")
    by_game = {}
    for tid, (gid, father) in transforms.items():
        if gid not in game_objects:
            raise SceneBridgeError(f"transform {tid} owner missing")
        if gid in by_game:
            raise SceneBridgeError(f"multiple transforms for {gid}")
        if father and father not in transforms:
            raise SceneBridgeError(f"transform {tid} parent missing")
        by_game[gid] = tid
    if set(by_game) != set(game_objects):
        raise SceneBridgeError("GameObject missing transform")
    nodes = {}
    for gid, tid in by_game.items():
        father = transforms[tid][1]
        nodes[gid] = (transforms[father][0] if father else None, game_objects[gid])
    return nodes

def compile_hierarchy(nodes, bindings):
    """Return (SCN1, identity map), with parent-before-child ordering."""
    if not nodes or len(nodes)>MAX_OBJECTS:
        raise SceneBridgeError("unsupported scene size")
    if set(bindings) != set(nodes):
        raise SceneBridgeError("explicit native binding required for every object")
    order, visiting, done = [], set(), set()
    def visit(gid):
        if gid in done:
            return
        if gid in visiting:
            raise SceneBridgeError("transform cycle")
        visiting.add(gid)
        parent, active = nodes[gid]
        if type(active) is not int or active not in (0,1):
            raise SceneBridgeError(f"invalid active state for {gid}")
        if parent is not None:
            if parent not in nodes:
                raise SceneBridgeError("missing parent")
            visit(parent)
        visiting.remove(gid)
        done.add(gid)
        order.append(gid)
    for gid in sorted(nodes):
        visit(gid)
    indices = {gid: i for i,gid in enumerate(order)}
    rows = []
    for gid in order:
        native_type, initial_state = bindings[gid]
        if type(native_type) is not int or not 0<native_type<=ROOT:
            raise SceneBridgeError(f"invalid native type for {gid}")
        if type(initial_state) is not int or not 0<=initial_state<=ROOT:
            raise SceneBridgeError(f"invalid initial state for {gid}")
        parent, active = nodes[gid]
        rows.append((indices[gid]+1, native_type,
                     ROOT if parent is None else indices[parent], active, initial_state))
    return scene_bytes(rows), {str(gid):indices[gid]+1 for gid in order}

def import_scene(path, bindings):
    try:
        import UnityPy
    except ImportError as exc:
        raise SceneBridgeError("UnityPy is required for binary Unity input") from exc
    env = UnityPy.load(str(path))
    return compile_hierarchy(collect_hierarchy(env.objects), bindings)

def synthetic_fixture():
    """Original synthetic hierarchy, deliberately shuffled and using 64-bit IDs."""
    base = 1<<40
    nodes = {base+4:(base+3,1), base+2:(base+1,1),
             base+1:(None,1), base+3:(base+1,0)}
    bindings = {base+i:(1 if i%2 else 2,i*10) for i in range(1,5)}
    return compile_hierarchy(nodes,bindings)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene",type=Path)
    parser.add_argument("bindings",type=Path,help='JSON: path ID -> [native type, initial state]')
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    try:
        bindings={int(k):tuple(v) for k,v in json.loads(args.bindings.read_text()).items()}
        package,mapping=import_scene(args.scene,bindings)
    except (SceneBridgeError, OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_bytes(package)
    args.output.with_suffix(args.output.suffix+".ids.json").write_text(json.dumps(mapping,indent=2))

if __name__=="__main__":
    main()
