"""Resolve original Veggies LevelAudio sources without treating the bank as exclusive."""
import argparse
from collections import Counter, deque
import json
from pathlib import Path

try:
    from .cuphead_audio_pcm import AudioPCMError, decode_loose_clip
    from .cuphead_stage_graph import (LocalExternalResolver, generate_script_payload, resolve_reference, script_header)
    from .cuphead_script_schema import ManagedScriptSchemas
    from .cuphead_stage_index import StageIndexError, create_index, data_directory, select_scene
except ImportError:
    from cuphead_audio_pcm import AudioPCMError, decode_loose_clip
    from cuphead_stage_graph import (LocalExternalResolver, generate_script_payload, resolve_reference, script_header)
    from cuphead_script_schema import ManagedScriptSchemas
    from cuphead_stage_index import StageIndexError, create_index, data_directory, select_scene


class AudioAuditError(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise AudioAuditError(reason)


class Objects:
    def __init__(self, data, level, loader):
        self.schemas = ManagedScriptSchemas(data)
        self.level = level.name
        self.resolver = LocalExternalResolver(data, loader, self.schemas)
        require(self.resolver._load(level) is not None, "unverified_serialized_level")
        self.resolver.paths_by_name[self.level] = level
        self.trees = {}

    def kind(self, node):
        file, ident = node
        return self.resolver.cache[self.resolver.paths_by_name[file]][ident]

    def read(self, node):
        if node not in self.trees:
            file, ident = node
            r = self.resolver
            path = r.paths_by_name[file]
            obj = r.readers[path][ident]
            try:
                tree = obj.read_typetree(check_read=True)
            except Exception:
                require(self.kind(node) == "MonoBehaviour", "original_typetree_unverified")
                header = script_header(obj)
                tree, _ = generate_script_payload(obj, header, r.cache[path], r.external_lists[path],
                                                  r.readers[path], r, self.schemas)
            require(isinstance(tree, dict), "original_typetree_unverified")
            self.trees[node] = tree
        return self.trees[node]

    def follow(self, owner, pointer, allowed=None):
        require(isinstance(pointer, dict), "invalid_original_audio_reference")
        file_id, path_id = pointer.get("m_FileID"), pointer.get("m_PathID")
        require(type(file_id) is int and type(path_id) is int, "invalid_original_audio_reference")
        if path_id == 0:
            require(file_id == 0, "noncanonical_null_original_reference")
            return None
        r = self.resolver
        path = r.paths_by_name[owner[0]]
        resolved = resolve_reference("", file_id, path_id, r.cache[path], r.external_lists[path], r)
        require(resolved["status"] in {"resolved_local", "resolved_external"},
                resolved.get("reason", "original_audio_reference_unresolved"))
        require(allowed is None or resolved.get("target_type") in allowed, "original_audio_reference_type_mismatch")
        return resolved.get("target_file", owner[0]), path_id

    def ownership(self, node):
        if self.kind(node) != "MonoBehaviour":
            return self.read(node).get("m_GameObject")
        file, ident = node
        r = self.resolver
        obj = r.readers[r.paths_by_name[file]][ident]
        return script_header(obj).get("m_GameObject")

    def script(self, node):
        if self.kind(node) != "MonoBehaviour":
            return None
        file, ident = node
        r = self.resolver
        obj = r.readers[r.paths_by_name[file]][ident]
        try:
            script_link = obj.read_typetree(check_read=True)["m_Script"]
        except Exception:
            script_link = script_header(obj)["m_Script"]
        source = self.follow(node, script_link, {"MonoScript"})
        require(source is not None, "missing_original_MonoScript")
        tree = self.read(source)
        if tree.get("m_AssemblyName") not in ("Assembly-CSharp", "Assembly-CSharp.dll") or tree.get("m_Namespace") != "":
            return None
        return tree.get("m_ClassName")


def components(objects, owner):
    require(objects.kind(owner) == "GameObject", "expected_original_GameObject")
    loaded = []
    for slot in objects.read(owner).get("m_Component", ()):
        comp = objects.follow(owner, slot.get("component"))
        require(comp is not None, "null_original_component")
        backlink = objects.follow(comp, objects.ownership(comp), {"GameObject"})
        require(backlink == owner, "nonreciprocal_audio_owner_component")
        loaded.append(comp)
    require(len(set(loaded)) == len(loaded), "duplicate_original_audio_component")
    return loaded


def banks_from_level_audio(objects, level_audio):
    require(objects.script(level_audio) == "LevelAudio", "unexpected_original_LevelAudio_script")
    owner = objects.follow(level_audio, objects.read(level_audio).get("m_GameObject"), {"GameObject"})
    require(owner is not None, "missing_LevelAudio_owner")
    queue, seen, banks, issues = deque([(owner, None)]), set(), [], Counter()
    while queue:
        go, parent = queue.popleft()
        require(go not in seen and len(seen) < 512, "LevelAudio_subtree_cycle_or_budget")
        seen.add(go)
        # Do not load every component payload just to identify its owner.
        members = components(objects, go)
        transforms = [node for node in members if objects.kind(node) in {"Transform", "RectTransform"}]
        require(len(transforms) == 1, "ambiguous_LevelAudio_transform")
        transform = transforms[0]
        tree = objects.read(transform)
        if parent:
            require(objects.follow(transform, tree.get("m_Father"), {"Transform", "RectTransform"}) == parent,
                    "nonreciprocal_LevelAudio_transform")
        for node in members:
            if objects.kind(node) == "MonoBehaviour":
                try:
                    if objects.script(node) == "AudioManagerComponent":
                        banks.append(node)
                except Exception:
                    issues["unverified_bank_component_identity"] += 1
        for pointer in tree.get("m_Children", []):
            child = objects.follow(transform, pointer, {"Transform", "RectTransform"})
            require(child is not None, "null_LevelAudio_child")
            child_owner = objects.follow(child, objects.read(child).get("m_GameObject"), {"GameObject"})
            require(child_owner is not None, "missing_LevelAudio_child_owner")
            queue.append((child_owner, transform))
    return banks, issues


def select_bank_group(tree, key):
    matches = []
    for field in ("sounds", "bgmPlaylist"):
        groups = tree.get(field)
        require(isinstance(groups, list), "original_bank_group_order_unverified")
        for row in groups:
            require(isinstance(row, dict), "original_bank_group_invalid")
            name = row.get("key")
            require(isinstance(name, str) and name.isascii() and not any("A" <= c <= "Z" for c in name),
                    "original_bank_key_normalization_unverified")
            if name == key:
                matches.append(row)
    return matches[-1] if matches else None


def group_sources(objects, bank, group):
    order = group.get("sources")
    require(isinstance(order, list) and len(order) <= 512, "original_audio_source_order_unverified")
    results = []
    for ordinal, item in enumerate(order):
        try:
            require(isinstance(item, dict), "invalid_original_audio_source_element")
            source = objects.follow(bank, item.get("audio"), {"AudioSource"})
            if source is None:
                results.append((ordinal, "explicit_null_source", None))
                continue
            tree = objects.read(source)
            owner = objects.follow(source, tree.get("m_GameObject"), {"GameObject"})
            require(owner is not None, "missing_original_audio_source_owner")
            owner_components = components(objects, owner)
            require(source in owner_components, "nonreciprocal_original_audio_source")
            if any(objects.script(comp) == "DeferredAudioSource" for comp in owner_components
                   if objects.kind(comp) == "MonoBehaviour"):
                results.append((ordinal, "unproven_deferred_clip", None))
                continue
            clip = objects.follow(source, tree.get("m_audioClip"), {"AudioClip"})
            results.append((ordinal, "original_serialized_clip" if clip else "explicit_null_clip", clip))
        except (AudioAuditError, KeyError, TypeError, ValueError, OSError) as exc:
            results.append((ordinal, str(exc) if isinstance(exc, AudioAuditError) else type(exc).__name__, None))
    return results


def probe(data, level, loader, key, verify_pcm16=False):
    objects = Objects(data, level, loader)
    r = objects.resolver
    available = r.cache[r.paths_by_name[objects.level]]
    roots, problems = [], Counter()
    for ident, kind in available.items():
        if kind == "MonoBehaviour":
            node = objects.level, ident
            try:
                if objects.script(node) == "VeggiesLevel":
                    roots.append(node)
            except Exception:
                problems["unverified_level_script"] += 1
    require(len(roots) == 1 and not problems, "unverified_original_VeggiesLevel")
    current = roots[0]
    resources = objects.follow(current, objects.read(current).get("LevelResources"), {"MonoBehaviour"})
    require(resources is not None and objects.script(resources) == "LevelResources",
            "unverified_original_LevelResources")
    audio = objects.follow(resources, objects.read(resources).get("levelAudio"), {"MonoBehaviour"})
    require(audio is not None, "missing_original_LevelAudio")
    banks, issues = banks_from_level_audio(objects, audio)
    found, source_counts, distinct, decoded = 0, Counter(), set(), {}
    for bank in banks:
        try:
            group = select_bank_group(objects.read(bank), key)
            if group is None:
                continue
            found += 1
            for _, status, clip in group_sources(objects, bank, group):
                source_counts[status] += 1
                if clip is not None:
                    distinct.add(clip)
                    if verify_pcm16 and clip not in decoded:
                        try:
                            pcm = decode_loose_clip(objects.read(clip), r.paths_by_name[clip[0]], data)
                            require(pcm.frames > 0, "empty_original_audio_clip")
                            decoded[clip] = "original_pcm16_frames_verified"
                        except (AudioPCMError, AudioAuditError, OSError, KeyError, TypeError, ValueError) as exc:
                            decoded[clip] = (str(exc) if isinstance(exc, (AudioPCMError, AudioAuditError))
                                             else type(exc).__name__)
        except (AudioAuditError, KeyError, TypeError, ValueError, OSError) as exc:
            issues[str(exc) if isinstance(exc, AudioAuditError) else type(exc).__name__] += 1
    return {**({"private_pcm16_verification_counts": dict(sorted(Counter(decoded.values()).items())),
                "covers_3ds_audio_playback": False} if verify_pcm16 else {}),
            "verified_LevelAudio_template": True, "level_local_audio_banks": len(banks),
            "level_local_banks_with_key": found,
            "ordered_source_result_counts": dict(sorted(source_counts.items())),
            "distinct_serialized_eligible_clips": len(distinct), "issues": dict(sorted(issues.items())),
            "covers_persistent_listeners_or_runtime_playback": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation", type=Path)
    parser.add_argument("--key", default="player_jump")
    parser.add_argument("--verify-pcm16", action="store_true",
                        help="decode only verified local AudioClips privately, report counts only")
    args = parser.parse_args()
    try:
        import UnityPy
        data = data_directory(args.installation)
        scene = select_scene(create_index(data, loader=UnityPy.load), "12", require_level=True)
        require(scene["scene_path"].endswith("/scene_level_veggies.unity"), "wrong_original_level")
        result = probe(data, data / scene["serialized_level"], UnityPy.load, args.key, args.verify_pcm16)
    except Exception as exc:
        result = {"status": "original_level_audio_unverified",
                  "reason": str(exc) if isinstance(exc, (AudioAuditError, StageIndexError)) else type(exc).__name__}
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
