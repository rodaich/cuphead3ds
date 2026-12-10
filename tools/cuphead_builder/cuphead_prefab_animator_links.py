"""Verify private Animator controller, avatar and animation-clip provenance.

This reads exact serialized PPtrs and counts the player controller's embedded
Unity 2017 runtime state tables. It never exports identities, clip contents,
state data or file paths, and does not bind a controller or execute playback.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

try:
    from .cuphead_stage_graph import LocalExternalResolver, resolve_reference
    from .cuphead_stage_index import data_directory
except ImportError:
    from cuphead_stage_graph import LocalExternalResolver, resolve_reference
    from cuphead_stage_index import data_directory


CONTROLLERS = {"AnimatorController", "AnimatorOverrideController", "RuntimeAnimatorController"}
MAX_CONTROLLERS = 16
MAX_ITEMS = 65536
FILENAME = re.compile(r"(?:level[0-9]+|[A-Za-z0-9_][A-Za-z0-9_.-]*\.assets)\Z",re.I)


class AnimatorLinksError(ValueError):
    """Exceptions carry bounded private-safe reasons."""


class Source:
    def __init__(self, data, loader):
        self.reader = LocalExternalResolver(data,loader)

    def _file(self, filename):
        r = self.reader
        if (not isinstance(filename,str) or not FILENAME.fullmatch(filename) or ".." in filename):
            return None
        paths = r.entries.get(filename.casefold(),())
        if len(paths)!=1:
            return None
        path = paths[0]
        if (path.name != filename or path.is_symlink() or not path.is_file()
            or path.resolve(strict=True).parent!=r.data):
            return None
        objects = r._load(path)  # Reuse exact object and serialized-file identity checks.
        return path if objects is not None else None

    def read(self, identity):
        file,pid,kind = identity
        path = self._file(file)
        r = self.reader
        if path is None or r.cache[path].get(pid)!=kind:
            raise AnimatorLinksError("source_animator_object_unverified")
        obj = r.readers[path][pid]
        parser = getattr(obj,"parse_as_dict",None) or obj.read_typetree
        result = parser()
        if not isinstance(result,dict):
            raise AnimatorLinksError("source_animator_typetree_unverified")
        return result

    def resolve(self, source, pointer, types):
        """Null only if both words are zero; resolve in source's exact namespace."""
        if not isinstance(pointer,dict):
            return ("unverified",None)
        fid,pid = pointer.get("m_FileID"),pointer.get("m_PathID")
        if type(fid) is not int or type(pid) is not int or fid<0:
            return ("unverified",None)
        if not pid:
            return ("null" if fid==0 else "unverified",None)
        filename = source[0]
        path = self._file(filename)
        if path is None:
            return ("unverified",None)
        r = self.reader
        link = resolve_reference("",fid,pid,r.cache[path],r.external_lists[path],r)
        status = link.get("status")
        kind = link.get("target_type")
        if kind not in types:
            return ("unverified",None)
        if status=="resolved_external":
            return ("external",(link["target_file"],pid,kind))
        if status=="resolved_local":
            return ("local",(filename,pid,kind))
        return ("unverified",None)


def _items(row,key):
    values = row.get(key) if isinstance(row,dict) else None
    if not isinstance(values,list) or len(values)>MAX_ITEMS:
        raise AnimatorLinksError("source_animator_table_unverified")
    return values


def _offset(row):
    data = row.get("data") if isinstance(row,dict) else None
    if not isinstance(data,dict):
        raise AnimatorLinksError("source_animator_offset_pointer_unverified")
    return data


def _runtime_state_counts(controller):
    counts = Counter()
    constants = controller.get("m_Controller")
    machines = _items(constants,"m_StateMachineArray")
    layers = _items(constants,"m_LayerArray")
    if any(type(_offset(layer).get("m_StateMachineIndex")) is not int
           or not 0<=_offset(layer)["m_StateMachineIndex"]<len(machines) for layer in layers):
        raise AnimatorLinksError("source_animator_layer_index_unverified")
    counts["runtime_layers"] = len(layers)
    counts["runtime_state_machines"] = len(machines)
    for machine in map(_offset,machines):
        counts["runtime_transitions"] += len(_items(machine,"m_AnyStateTransitionConstantArray"))
        for selector in map(_offset,_items(machine,"m_SelectorStateConstantArray")):
            counts["runtime_transitions"] += len(_items(selector,"m_TransitionConstantArray"))
        states = _items(machine,"m_StateConstantArray")
        counts["runtime_states"] += len(states)
        for state in map(_offset,states):
            counts["runtime_transitions"] += len(_items(state,"m_TransitionConstantArray"))
            counts["runtime_blend_tree_tables"] += len(_items(state,"m_BlendTreeConstantArray"))
        if sum(counts.values())>MAX_ITEMS:
            raise AnimatorLinksError("source_animator_table_limit")
    return counts


def _identity(row,kind=None):
    if (not isinstance(row,(list,tuple)) or len(row)!=3 or not isinstance(row[0],str)
        or type(row[1]) is not int or row[1]==0 or not isinstance(row[2],str)
        or (kind is not None and row[2]!=kind)):
        raise AnimatorLinksError("source_animator_identity_unverified")
    return tuple(row)


def inspect_plan(plan, source, *, on_clip=None):
    if (not isinstance(plan,dict) or plan.get("status")!="verified_original_player_template_structure"
        or plan.get("covers_runtime_instantiation") is not False):
        raise AnimatorLinksError("source_animator_plan_unverified")
    counts=Counter()
    clips, controllers = set(), set()
    resolving = set()

    def record_clip(owner,pointer):
        state,target=source.resolve(owner,pointer,{"AnimationClip"})
        counts[f"clip_reference_{state}"]+=1
        if target is not None:
            clips.add(target)

    def walk_controller(identity):
        if identity in resolving:
            counts["controller_dependency_cycles"]+=1
            return
        if identity in controllers:
            return
        if len(controllers)>=MAX_CONTROLLERS:
            counts["controller_budget_refusals"]+=1
            return
        controllers.add(identity)
        resolving.add(identity)
        try:
            controller=source.read(identity)
            if identity[2]=="AnimatorController":
                counts["decoded_runtime_controllers"]+=1
                for pointer in _items(controller,"m_AnimationClips"):
                    record_clip(identity,pointer)
                counts["state_machine_behaviour_references"]+=len(_items(controller,"m_StateMachineBehaviours"))
                try:
                    counts.update(_runtime_state_counts(controller))
                    counts["decoded_state_tables"]+=1
                except AnimatorLinksError:
                    counts["state_tables_unverified"]+=1
            elif identity[2]=="AnimatorOverrideController":
                counts["decoded_override_controllers"]+=1
                state,base=source.resolve(identity,controller.get("m_Controller"),CONTROLLERS)
                counts[f"override_base_{state}"]+=1
                if base is not None:
                    walk_controller(base)
                for pair in _items(controller,"m_Clips"):
                    if not isinstance(pair,dict):
                        counts["clip_override_rows_unverified"]+=1
                        continue
                    record_clip(identity,pair.get("m_OriginalClip"))
                    record_clip(identity,pair.get("m_OverrideClip"))
            else:
                counts["controller_format_unverified"]+=1
        except Exception:
            counts["controller_decode_unverified"]+=1
        finally:
            resolving.remove(identity)

    members=set()
    for row in _items(plan,"owners"):
        owner=_identity(row["owner"],"GameObject")
        for component in _items(row,"components"):
            identity=_identity(component["identity"])
            if identity[2]!="Animator":
                continue
            if identity in members or component.get("metadata_status")!="decoded":
                raise AnimatorLinksError("source_animator_membership_unverified")
            members.add(identity)
            counts["animator_rows"]+=1
            animator=source.read(identity)
            _,authored_owner=source.resolve(identity,animator.get("m_GameObject"),{"GameObject"})
            if authored_owner!=owner:
                raise AnimatorLinksError("source_animator_owner_mismatch")
            state,controller=source.resolve(identity,animator.get("m_Controller"),CONTROLLERS)
            counts[f"animator_controller_{state}"]+=1
            avatar_state,_=source.resolve(identity,animator.get("m_Avatar"),{"Avatar"})
            counts[f"animator_avatar_{avatar_state}"]+=1
            if controller is not None:
                walk_controller(controller)

    if on_clip is not None:
        for identity in sorted(clips):
            on_clip(identity)

    return {"status":"original_animator_dependency_inventory",**dict(counts),
            "distinct_verified_clip_targets":len(clips),"covers_playback":False}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game",type=Path)
    parser.add_argument("private_plan",type=Path)
    args=parser.parse_args(argv)
    try:
        import UnityPy
        record=json.loads(args.private_plan.read_text(encoding="utf-8"))
        if record.get("schema")!=1:
            raise AnimatorLinksError("source_animator_plan_schema_unverified")
        result=inspect_plan(record["plan"],Source(data_directory(args.game),UnityPy.load))
    except Exception:
        print('{"status":"original_animator_dependency_inventory_unverified"}')
        return 1
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
