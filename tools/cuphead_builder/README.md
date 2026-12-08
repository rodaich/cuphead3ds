# Cuphead asset diagnosis and build pipeline

The Cuphead workflow is being adapted from the repository's proven TMN3DS data-builder structure, but its extractor and packers must be Cuphead/Unity-specific. The TMN3DS `build_romfs.py` flow is **export → pack → levels**; its `TMNTExtract` and `pack_*.py` outputs are proprietary TMNT data schemas and cannot be fed Cuphead Unity assets unchanged.

## 1. Run the full installation diagnostic first

Windows (Python 3.11 recommended):

    py -m pip install UnityPy Pillow
    py tools\builder_cli.py cuphead diagnose "C:\Program Files (x86)\Steam\steamapps\common\Cuphead" --output output\CupheadDiagnostic

Or select **DIAGNOSTICAR JOGO** in the Windows converter GUI. This is a read-only scan; it does not change the installed game.

The output folder contains:

- `CUPHEAD-MASTER-DIAGNOSTIC.json` — file totals, file extensions, hashes, Unity versions, AssetBundle load results, object counts by type, and per-bundle summaries.
- `object-inventory.jsonl` — one record for every serialized Unity object (type, path ID, name, parse result and selected metadata).
- `file-inventory.csv` — every file under the full Cuphead installation folder (including `Cuphead.exe`, `MonoBleedingEdge` and `Cuphead_Data`), with size, signature, extension and SHA-256.
- `CUPHEAD-DIAGNOSTIC-PACKAGE.zip` — all three reports in one uploadable archive.

Send `CUPHEAD-DIAGNOSTIC-PACKAGE.zip` when sharing the diagnostic; the output folder also retains the uncompressed source reports. If hashing is too slow, `--no-hash` skips file hashes; `--deep` adds selected serialized fields to every object record and can make the report larger.

## 2. Cuphead-specific export and packing

After inspecting the diagnostic, implement the extractor against the real object graph and dependencies found in the report. The planned stages mirror the existing TMN3DS builder:

1. **Export:** sprites and atlas metadata, textures, animation clips/controllers, scenes and prefab hierarchy, fonts/text, audio clips, materials/shaders and required ScriptableObject data.
2. **Pack:** convert the exported data into a documented Cuphead runtime format (texture pages/T3X, animation tables, scene/object tables, audio and text banks). Do not reuse TMNT packer schemas without an explicit adapter.
3. **Runtime data:** stage the packed files in the exact layout consumed by the Cuphead native runtime.
4. **Native build:** compile a Cuphead-specific runtime with devkitARM/libctru/Citro2D/Citro3D. The current `cuphead_preview` target is only a renderer/input prototype, not the Cuphead game runtime.
5. **CIA packaging:** use the CIA packaging stage only after the Cuphead runtime ELF/SMDH exists; the current `tools/cia/build_cia.sh` is branded and configured for TMN3DS and must receive a Cuphead-specific title/product ID/banner configuration.

## Current verified input facts

The earlier inventory supplied for this installation found 420 AssetBundle files, 87,659 Sprite objects, 236 SpriteAtlas objects, 1,108 Texture2D objects and 132 AudioClip objects. This confirms that UnityPy can discover the bundles and serialized object types. It does not yet describe the full scene/prefab/animation/script references needed to build Cuphead's runtime data contract.

Do not treat a successful inventory, PNG export, T3X conversion, preview 3DSX or CIA packaging as proof of playable Cuphead gameplay. The diagnostic report is the input needed to build and validate each Cuphead-specific stage.
