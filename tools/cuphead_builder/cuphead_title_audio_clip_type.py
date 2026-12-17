"""Private CLR provenance for the audio type in the original title music route.

CLR tokens are module-local; serialized Unity class 83 is not a native arena tag.
This receipt authorizes neither managed allocation nor an AudioSource operation.
"""
from pathlib import Path

from .cuphead_collision_layout import identity, rows, table_name, type_name
from .cuphead_original_boot_scene import file_sha
from .cuphead_title_bundle_routes import BLOCKS, linked_clr_type, need
from .cuphead_transform_list_proof import at

AUDIO_MODULE = "UnityEngine.AudioModule"
CORE_MODULE = "UnityEngine.CoreModule"
AUDIO_TYPE = "UnityEngine.AudioClip"
MUSIC_METHOD = 0x06000b5d


def stable_images(directory):
    directory = Path(directory)
    out = {}
    for module in (AUDIO_MODULE, CORE_MODULE):
        path = directory / (module + ".dll")
        need(path.is_file() and not path.is_symlink())
        out[module] = file_sha(path)
    return out


def exact_token(tables, name, row, prefix):
    hits = [i for i, item in enumerate(rows(tables, name), 1) if item is row]
    need(len(hits) == 1 and hits[0] <= 0xffffff)
    return prefix | hits[0]


def definition(md, tables, reference, name, module):
    need(type_name(reference) == name and table_name(reference.ResolutionScope) == "AssemblyRef")
    scope = reference.ResolutionScope.row
    need(str(scope.Name) == module and sum(item is scope for item in rows(tables,"AssemblyRef")) == 1)
    target, row, actual = md.resolve_ref(tables, reference)
    need(actual == module and type_name(row) == name and not row.Flags.tdInterface
         and not any(x.NestedClass.row is row for x in rows(target,"NestedClass")))
    definitions = rows(target,"Assembly")
    need(len(definitions) == 1 and identity(definitions[0]) == identity(scope))
    return target, row, exact_token(target, "TypeDef", row, 0x02000000)


def prove(md, original_game_sha, images):
    """Call after the original raw LoadMusic body/signature has been verified."""
    t = md.game.net.mdtables
    # Decode generic callback and element TypeDefOrRef indices from the pinned
    # raw signature (not from a report string or a serialized bundle class).
    method, name, raw, *_ = BLOCKS[1]
    sig = bytes.fromhex(raw)
    need(method == MUSIC_METHOD and name == "LoadMusic"
         and sig[:6] == b"\x00\x02\x12\x45\x0e\x15" and sig[6] == sig[9] == 0x12
         and len(sig) == 12 and sig[8] == 1 and sig[7] & 3 == sig[11] & 3 == 1
         and sig[10] & 0xc0 == 0x80)
    callback = at(t, "TypeRef", sig[7] >> 2)
    need(type_name(callback) == "System.Action`1" and
         table_name(callback.ResolutionScope) == "AssemblyRef")
    callback_module = str(callback.ResolutionScope.row.Name)
    cb = linked_clr_type(md, callback, callback_module)
    need(type_name(cb) == "System.Action`1")
    element_rid = (((sig[10] & 0x3f) << 8) | sig[11]) >> 2
    element = at(t, "TypeRef", element_rid)
    audio, clip, clip_token = definition(md,t,element,AUDIO_TYPE,AUDIO_MODULE)
    need(not clip.Flags.tdAbstract and table_name(clip.Extends) == "TypeRef")
    base_ref = clip.Extends.row
    _, _, base_token = definition(md,audio,base_ref,"UnityEngine.Object",CORE_MODULE)
    return {
        "schema": "cuphead-title-audio-clip-type-v1",
        "game_sha256": original_game_sha, "method": MUSIC_METHOD,
        "game_element_ref": exact_token(t,"TypeRef",element,0x01000000),
        "audio_module_sha256": images[AUDIO_MODULE], "clip_definition": clip_token,
        "audio_base_ref": exact_token(audio,"TypeRef",base_ref,0x01000000),
        "core_module_sha256": images[CORE_MODULE], "object_definition": base_token,
        "serialized_class": 83,
    }
