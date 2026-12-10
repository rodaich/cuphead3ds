"""Prove ABI sizes of native prefab services already implemented in this tree.

Enrollment is for wrapper allocation, not default authored state, rendering,
physics simulation or Unity callbacks. Unknown classes remain unmapped.
"""
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

try:
    from .cuphead_prefab_binding import ENGINE_TAGS, PrefabBindingError, need, size_ok
except ImportError:
    from cuphead_prefab_binding import ENGINE_TAGS, PrefabBindingError, need, size_ok

NATIVE = Path(__file__).resolve().parent / "native"
SOURCES = tuple(str(NATIVE/name) for name in (
    "cuphead_prefab_engine_abi_probe.c", "cuphead_object_arena.c", "cuphead_unity_create.c",
    "cuphead_unity_objects.c", "cuphead_unity_physics_state.c", "cuphead_managed_string.c",
    "cuphead_unity_audio_source_state.c",
    "cuphead_unity_scene_view_state.c", "cuphead_unity_sprite_state.c", "cuphead_unity_animator_state.c", "cuphead_prefab_materialize.c", "cuphead_prefab_reference_boot.c",
))


def parse_probe_report(stdout):
    """Accept only a complete, unique witness from our executed native probe."""
    rows = {}
    for line in stdout.splitlines():
        match = re.fullmatch(r"([A-Za-z0-9]+) ([0-9a-f]{8}) ([0-9]{1,5})",line)
        need(match is not None,"prefab_engine_abi_bad_report")
        kind, raw_tag, raw_size = match.groups()
        tag, size = int(raw_tag,16), int(raw_size)
        need(kind in ENGINE_TAGS and kind not in rows and ENGINE_TAGS[kind]==tag
             and size_ok(size),"prefab_engine_abi_bad_report")
        rows[kind]=size
    need(set(rows)==set(ENGINE_TAGS) and rows["RectTransform"]==rows["Transform"],
         "prefab_engine_abi_incomplete_report")
    return rows


def probe_native_prefab_engine_sizes(host_cc="cc"):
    """Compile audited services and execute them; never guess sizes by kind."""
    try:
        with tempfile.TemporaryDirectory(prefix="cuphead-prefab-abi-") as tmp:
            exe = str(Path(tmp)/"verify-native-layout")
            cc = shlex.split(host_cc)
            subprocess.run([*cc,"-std=c11","-O2","-DCUP_PREFAB_ABI_HOST_REPORT",
                            "-Wall","-Wextra","-Werror",*SOURCES,"-o",exe],
                           check=True,capture_output=True,timeout=60)
            run = subprocess.run([exe],check=True,capture_output=True,text=True,timeout=10)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise PrefabBindingError("prefab_engine_abi_probe_unavailable") from None
    return parse_probe_report(run.stdout)
