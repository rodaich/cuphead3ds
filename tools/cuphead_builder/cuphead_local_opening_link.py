"""Build a private, partially linked ARM11 opening core from one installation."""
import json
from pathlib import Path
import shlex
import shutil
import subprocess
from tempfile import TemporaryDirectory

from . import cuphead_arm11_runtime_link as runtime
from . import cuphead_deep_scan as audit
from . import cuphead_private_existing_exports as methods
from . import cuphead_private_object_bind as elf
from .cuphead_original_boot_scene import file_sha
from .cuphead_levels_private_data import exclusive_write

OUTPUT = "opening-bound-core.o"
SAMPLERS = "cup_original_screen_fx_samplers"
LEVELS = "cup_levels_verified_source"
SCENE_EXPORTS = frozenset({
    "cup_original_boot_time_authored", "cup_original_boot_asset_databases", "cup_original_title_audio_clip_type", "cup_aot_title_audio_complete",
    "cup_aot_title_audio_iterator_bind", "cup_aot_title_audio_iterator_step",
    "cup_aot_boot_asset_loader_awake", "cup_aot_boot_asset_loader_current", "cup_aot_boot_music_loader_current",
    "cup_aot_title_audio_operations_initialize", "cup_aot_title_audio_operation_reserve",
    "cup_aot_title_audio_operation_attach", "cup_aot_title_audio_operation_subscribe",
    "cup_aot_title_audio_operation_get", "cup_aot_title_audio_operation_coroutine",
    "cup_aot_title_audio_operation_handlers", "cup_aot_title_audio_operation_next",
    "cup_aot_title_audio_operation_current", "cup_aot_title_audio_operation_dispose",
    "cup_aot_title_audio_operation_remove", "cup_aot_title_audio_operation_unattached",
    "cup_aot_title_audio_cache_initialize", "cup_aot_title_audio_cache_add", "cup_aot_title_audio_cache_try_get",
    "cup_aot_title_update_original", "cup_aot_title_update_read_state", "cup_aot_title_update_screen",
    "cup_aot_title_on_player_joined", "cup_aot_title_set_enabled",
    "cup_boot_scene_source_info", "cup_boot_scene_forest_contract", "cup_boot_camera_render_source",
    "cup_boot_scene_materialize_structure", "cup_boot_scene_publish", "cup_original_boot_sprites",
    "cup_original_boot_bind_sprites", "cup_original_boot_page_catalog",
    "cup_title_scene_source_info", "cup_title_scene_forest_contract", "cup_title_scene_materialize_structure",
    "cup_original_title_sprites", "cup_original_title_bind_sprites", "cup_original_title_page_catalog",
    "cup_original_title_preload_catalog", "cup_original_title_bundles", "cup_original_title_music_pcm",
})


def transform(installation_data, scratch, output, compiler):
    """Use only fresh same-installation metadata, not an arbitrary cached type index."""
    managed = installation_data / "Managed"
    inputs = tuple(managed / name for name in methods.TRANSFORM_INPUTS)
    if any(not p.is_file() or p.is_symlink() or p.resolve(strict=True) != p for p in inputs):
        raise ValueError("opening_transform_inputs")
    digests = tuple(file_sha(p) for p in inputs)
    snapshots = scratch / "transform-assemblies"
    snapshots.mkdir(mode=0o700)
    for p, digest in zip(inputs, digests, strict=True):
        copy = snapshots / p.name
        shutil.copyfile(p, copy)
        if file_sha(copy) != digest:
            raise ValueError("opening_transform_inputs_changed")
    reports = scratch / "transform-metadata"
    reports.mkdir(mode=0o700)
    index = audit.scan_managed_assemblies(snapshots, reports)
    if (not index["dnfile_available"] or not index["dncil_available"] or
            len(index["assemblies"]) != len(inputs)):
        raise ValueError("opening_transform_scan_incomplete")
    types = reports / "private-index.json"
    types.write_text(json.dumps(index), encoding="utf-8")
    methods.compile_transform(reports / index["il_dump"], types, output, compiler)
    if tuple(file_sha(p) for p in inputs) != digests:
        raise ValueError("opening_transform_inputs_changed")


def shader_object(compiler, sources, scratch, output):
    if not sources or len(set(sources)) != len(sources):
        raise ValueError("opening_source_inventory")
    objects = []
    for i, source in enumerate(sources):
        if not source.is_file() or source.is_symlink() or source.suffix != ".c":
            raise ValueError("opening_source_inventory")
        obj = scratch / f"opening-{i}.o"
        subprocess.run([*compiler, *runtime.FLAGS, "-std=c11", "-O2", "-ffreestanding",
                        "-ffunction-sections", "-fdata-sections", "-fno-fast-math", "-ffp-contract=off",
                        "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
                        "-I", str(runtime.NATIVE), "-I", str(runtime.NATIVE.parent/"platform"), "-c", str(source), "-o", str(obj)],
                       check=True, capture_output=True)
        elf.arm_object(obj)
        objects.append(str(obj))
    subprocess.run([*compiler, *runtime.FLAGS, "-nostdlib", "-r", *objects, "-o", str(output)],
                   check=True, capture_output=True)
    elf.arm_object(output)


def build(data, game_methods, shader_sources, private, compiler, nm, *,
          screen_fx_source=None, levels_receipt=None, include_startup_methods=False,
          scene_sources=(), opening_empty_meshes=False):
    """Resolve real opening imports. Never construct a runnable game or fake an unavailable provider."""
    cc, nm = shlex.split(compiler), shlex.split(nm)
    if not cc or not nm:
        raise ValueError("opening_toolchain_missing")
    if levels_receipt is not None and (not levels_receipt.is_file() or levels_receipt.is_symlink()):
        raise ValueError("opening_levels_receipt_missing")
    if levels_receipt is not None and data.name != "Cuphead_Data":
        raise ValueError("opening_levels_installation_layout")
    allowed_pending = ({SAMPLERS} if screen_fx_source is None else set()) | (
        {LEVELS} if levels_receipt is None else set())
    if not scene_sources:
        allowed_pending.add("cup_original_boot_time_authored")
    # The specialized core already contains its Levels definition.
    required = runtime.PRIVATE_INPUTS - allowed_pending - {LEVELS}
    output = private / OUTPUT
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    need_scene=set(SCENE_EXPORTS) if scene_sources else set()
    if opening_empty_meshes:
        if not need_scene:
            raise ValueError("opening_scene_link_inventory")
        need_scene.add("cup_original_boot_page_meshes")
    sources = (*shader_sources, *scene_sources)
    if screen_fx_source is not None:
        sources = (*sources, screen_fx_source)
    paths = [data / "Managed" / name for name in methods.TRANSFORM_INPUTS]
    original = tuple(file_sha(p) for p in paths)
    with TemporaryDirectory(prefix=".opening-link-", dir=private) as tmp:
        work = Path(tmp)
        core, render_data, renderer, resources, xform = (
            work / name for name in ("core.o", "data.o", "renderer.o", "resources.o", "transform.o"))
        specialize = (data.parent, levels_receipt) if levels_receipt is not None else None
        runtime.build(cc, nm, core, specialize=specialize)
        shader_object(cc, sources, work, render_data)
        if need_scene and not need_scene<=elf.definitions(nm,render_data)[0]:
            raise ValueError("opening_scene_link_inventory")
        if include_startup_methods:
            from . import cuphead_private_start_methods as startup
            startup.build(data, renderer, compiler, shlex.join(nm), methods=game_methods)
            methods.compile_opening_resources(data, game_methods, resources, compiler,include_initializer=False)
        else:
            methods.compile_renderer(data, game_methods, renderer, compiler)
            methods.compile_opening_resources(data, game_methods, resources, compiler)
        transform(data, work, xform, compiler)
        bound = work / OUTPUT
        linked, pending, system = elf.bind(cc, nm, core, (render_data, renderer, resources, xform),
                                           required=required, output=bound)
        if linked != required or pending != allowed_pending or tuple(file_sha(p) for p in paths) != original:
            raise ValueError("opening_runtime_link_contract")
        if need_scene and not need_scene<=elf.definitions(nm,bound)[0]:
            raise ValueError("opening_scene_link_inventory")
        # Preserve exclusive creation and private mode instead of overwriting any previous build.
        exclusive_write(output, bound.read_bytes())
    return {"resolved": len(linked) + (levels_receipt is not None),
            "pending": sorted(pending), "system_imports": len(system),
            **({"original_startup_methods": True} if include_startup_methods else {}),
            **({"compiled_scene_exports":len(need_scene)} if need_scene else {})}
