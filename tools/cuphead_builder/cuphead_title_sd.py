"""Stage only the authenticated title bundle and converted PCM/texture bytes for private SD use."""
from hashlib import sha256
import os
import json
from pathlib import Path
import re
import stat

from .cuphead_audio_pcm import dimensions
from .cuphead_bundle_texture_payload import MAX_BUNDLE_FILE, _stamp
from .cuphead_title_bundle_routes import emit_native
from .cuphead_pica_page_archive import MAX_BYTES as MAX_PAGE_BYTES


def require(value):
    if not value:
        raise ValueError("title_sd_inputs")


def plain_dir(directory):
    directory = Path(directory).absolute()
    require(directory.is_dir() and directory.resolve(strict=True) == directory)
    return directory


def checked_copy(source, target, size, digest, limit, created):
    require(type(size) is int and 0 < size <= limit and
            type(digest) is str and re.fullmatch(r"[0-9a-f]{64}", digest))
    before = source.stat(follow_symlinks=False)
    require(stat.S_ISREG(before.st_mode) and before.st_size == size and
            source.resolve(strict=True) == source)
    state = sha256()
    with source.open("rb") as src:
        require(_stamp(os.fstat(src.fileno())) == _stamp(before))
        with target.open("xb") as dst:
            created.append(target)
            left = size
            while left:
                chunk = src.read(min(left, 1 << 20))
                require(chunk)
                dst.write(chunk)
                state.update(chunk)
                left -= len(chunk)
            require(not src.read(1) and state.hexdigest() == digest and
                    _stamp(os.fstat(src.fileno())) == _stamp(before) and
                    _stamp(source.stat(follow_symlinks=False)) == _stamp(before))


def page_receipt(pages,expected_scene_sha256):
    require(type(expected_scene_sha256) is str and re.fullmatch(r"[0-9a-f]{64}",expected_scene_sha256))
    receipt=pages/"title-pages-receipt.json"
    require(receipt.is_file() and not receipt.is_symlink())
    with receipt.open("rb") as source:
        payload=source.read(1025)
    require(len(payload)<=1024)
    raw=json.loads(payload)
    require(type(raw) is dict and set(raw)=={"schema","scene_sha256","bytes","sha256"} and
            raw["schema"]=="cuphead-title-sd-pages-v1" and raw["scene_sha256"]==expected_scene_sha256)
    return raw


TITLE_SD_RECEIPT = "title-sd.json"
TITLE_SD_SCHEMA = "cuphead-title-sd-inputs-v1"


def stage_title_sd(bundles, routes, music, output, *, pages=None, expected_scene_sha256=None,
                   inventory=None, assembly_sha256=None):
    """Create a fresh title directory, keeping route receipts and C units off SD."""
    bundles, music = plain_dir(bundles), plain_dir(music)
    output = Path(output).absolute()
    plain_dir(output.parent)
    require(not output.is_relative_to(bundles) and not output.is_relative_to(music))
    require((inventory is None) == (assembly_sha256 is None))
    if inventory is not None:
        inventory = Path(inventory).absolute()
        plain_dir(inventory.parent)
        require(not inventory.is_relative_to(output) and
                type(assembly_sha256) is str and re.fullmatch(r"[0-9a-f]{64}", assembly_sha256))
    page=None
    if pages is not None:
        pages=plain_dir(pages)
        require(not output.is_relative_to(pages))
        page=page_receipt(pages,expected_scene_sha256)
    else:
        require(expected_scene_sha256 is None)
    require(routes["schema"] == "cuphead-original-title-bundles-v3")
    banks = routes["banks"]
    emit_native(banks)  # Same strict route and basename schemas used by the linked catalogs.
    atlas, clips = (b["rows"] for b in banks)
    require(atlas and 0 < len(clips) <= 64)
    unique = {}
    for row in (*atlas, *clips):
        name = row["bundle"].lower()
        prior = unique.setdefault(name, row)
        require(prior == row)
    require(sum(row["bytes"] for row in unique.values()) <= 2 << 30)

    receipt = music / "music.json"
    require(receipt.is_file() and not receipt.is_symlink())
    with receipt.open("rb") as source:
        payload = source.read((128 << 10) + 1)
    require(len(payload) <= 128 << 10)
    parsed = json.loads(payload)
    require(parsed["schema"] == "cuphead-title-pcm16-v2")
    entries = parsed["entries"]
    require(type(entries) is list and len(entries) == len(clips))
    total_pcm = 0
    for ordinal, (entry, row) in enumerate(zip(entries, clips, strict=True)):
        require(type(entry["ordinal"]) is int and entry["ordinal"] == ordinal and
                entry["file"] == f"music-{ordinal:04}.pcm16" and
                entry["bundle_sha256"] == row["sha256"] and
                all(entry[key] == row[key] for key in ("cab", "path_id", "key", "location")))
        dimensions(entry["rate"], entry["channels"])
        require(type(entry["frames"]) is int and type(entry["bytes"]) is int and entry["frames"] > 0 and
                entry["bytes"] == entry["frames"] * entry["channels"] * 2)
        total_pcm += entry["bytes"]
    require(total_pcm <= 256 << 20)

    created, directories = [], []
    try:
        for directory in (output, output / "bundles", output / "music"):
            directory.mkdir(mode=0o700)
            directories.append(directory)
        for row in unique.values():
            name = row["bundle"]
            checked_copy(bundles / name, output / "bundles" / name,
                         row["bytes"], row["sha256"], MAX_BUNDLE_FILE, created)
        for entry in entries:
            name = entry["file"]
            checked_copy(music / name, output / "music" / name,
                         entry["bytes"], entry["sha256"], 64 << 20, created)
        if page is not None:
            checked_copy(pages/"title-pages.bin",output/"title-pages.bin",
                         page["bytes"],page["sha256"],MAX_PAGE_BYTES,created)
        if inventory is not None:
            rows={
                **{f"bundles/{r['bundle']}":[r["bytes"],r["sha256"]] for r in unique.values()},
                **{f"music/{r['file']}":[r["bytes"],r["sha256"]] for r in entries},
            }
            payload=json.dumps({"schema":TITLE_SD_SCHEMA,"assembly_sha256":assembly_sha256,
                                "files":rows},sort_keys=True)+"\n"
            fd=os.open(inventory,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            created.append(inventory)
            with os.fdopen(fd,"w",encoding="ascii") as stream:
                stream.write(payload)
    except BaseException:
        for file in reversed(created):
            file.unlink(missing_ok=True)
        for directory in reversed(directories):
            directory.rmdir()
        raise
    return len(unique), len(entries)
