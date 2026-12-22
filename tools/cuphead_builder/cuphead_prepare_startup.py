"""Inventory one trusted local build before linking. Never synthesize missing ARM code."""
import argparse
import json
import os
from pathlib import Path
import tempfile

from . import cuphead_original_startup_link as link


def prepare(directory, assembly, nm):
    target = directory / "original-startup.json"
    link.need(not target.exists() and not target.is_symlink(), "startup_manifest_exists")
    required = {
        "assembly_sha256": assembly,
        "boot_scene_sha256": directory / "boot-scene.json",
        "opening_screen_fx_sha256": directory / link.SCREEN_FX_SD.name,
        "title_sd_sha256": directory / link.TITLE_SD_RECEIPT,
    }
    objects = {role: directory / (role + ".o") for role in link.ROLES}
    missing = [key for key, path in {**required, **objects}.items()
               if path.is_symlink() or not path.is_file()]
    link.need(not missing, "startup_missing_or_unsafe_inputs=" + ",".join(missing))
    entry = dict(schema=link.SCHEMA, objects={k: link.digest(v) for k, v in objects.items()})
    entry.update({k: link.digest(v) for k, v in required.items()})
    for scope, name in (("opening", link.BOOT_PAGE_ARCHIVE), ("title", link.TITLE_PAGE_ARCHIVE)):
        path = directory / name
        link.need(not path.is_symlink() and (not path.exists() or path.is_file()),
                  "startup_unsafe_page_archive")
        entry[scope + "_page_archive_sha256"] = link.digest(path) if path.exists() else None
    units, archives = link.validate_inputs(directory, assembly, entry)
    link.validate_roles(units, nm, title_pages=archives["title"] is not None)
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        # Reuse the linker's bounded checks on the actual SD files.
        link.stage_title_assets(directory, archives["title_sd"], Path(tmp) / "title")
        staged = Path(tmp) / target.name
        with staged.open("x", encoding="utf-8") as stream:
            json.dump(entry, stream, sort_keys=True)
        staged.chmod(0o600)
        os.link(staged, target)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-inputs", type=Path, required=True)
    parser.add_argument("--original-assembly", type=Path, required=True)
    parser.add_argument("--devkitpro", type=Path, default=Path(os.getenv("DEVKITPRO", "/opt/devkitpro")))
    args = parser.parse_args(argv)
    try:
        prepare(args.private_inputs, args.original_assembly,
                args.devkitpro / "devkitARM/bin/arm-none-eabi-nm")
    except link.StartupLinkError as error:
        print(f"Startup inventory failed: {error}")
        return 1
    except OSError:
        print("Startup inventory failed: local_io")
        return 1
    print("Private startup inventory prepared. Link and boot remain unverified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
