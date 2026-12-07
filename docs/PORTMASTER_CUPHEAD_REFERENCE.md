# PortMaster Cuphead: technical reference for Cuphead3DS

Research snapshot: 2026-12-06.

## Executive finding

The most useful public reference found is `wild1walker/portmaster-cuphead`, backed by the generic `wild1walker/portmaster-unity` toolkit. It is a working Cuphead port for ARM Linux handhelds. It does **not** provide a Nintendo 3DS runtime, and its Unity Android player cannot be transplanted to the 3DS: the target platform, graphics API, ABI and runtime are different. Its asset-conversion pipeline, Unity 2017.4.9f1 format handling, object inventory, code-patching strategy and performance work are highly relevant.

References:
- https://github.com/wild1walker/portmaster-cuphead
- https://github.com/wild1walker/portmaster-unity
- https://github.com/K0lb3/UnityPy
- https://reverseengineering.wiki/index.php/Format:Unity_asset_bundle_(UnityFS)

## What the working port actually does

The PortMaster Cuphead port uses Unity's own Android player for Unity 2017.4.9f1 (ARMv7) and a native Linux host/runtime. It converts the desktop game's data to the format expected by that player. Its documented build pipeline is:

1. Locate the macOS Cuphead 1.3.4 application or GOG macOS installer; verify Unity 2017.4.9f1.
2. Unpack `Cuphead.app/Contents/Resources/Data`, retain Mono configuration and relevant GOG metadata.
3. Obtain the matching Unity Android player (from donor APKs or Unity's archived Android support package).
4. Convert GLES 3 shaders, textures to ASTC, Unity settings, audio and animation metadata.
5. Patch the managed `Assembly-CSharp.dll` for Android input/platform assumptions and selected performance fixes.
6. Pack Android APK/OBB data and install the runtime/player libraries.

The port's own documentation reports that the Windows version is unsuitable for its Android route because its shaders are Direct3D-only. This is a constraint of that route, not a claim that Windows asset bundles cannot be inspected or their art/audio reused by a native 3DS rewrite.

## Files and folders to inspect from the user's local Cuphead installation

The user's existing Windows installation is useful for inventory and asset extraction. Do not upload proprietary game data to GitHub.

| Path | Why it matters | Cuphead3DS use |
|---|---|---|
| `Cuphead.exe` | Confirms executable/build identity | version and install validation only |
| `Cuphead_Data/globalgamemanagers` | Unity player/engine version and build metadata | identify exact Unity serialization version |
| `Cuphead_Data/Managed/Assembly-CSharp.dll` | Game-specific C# types, names, state machines and gameplay logic | inspect class/method/type names; use as reference for a native reimplementation, not as executable ARM11 code |
| `Cuphead_Data/Managed/Assembly-CSharp-firstpass.dll` | First-pass game/plugin code | inspect dependencies and class names |
| `Cuphead_Data/Managed/*.dll` | UnityEngine, Rewired, middleware and other managed dependencies | resolve references and identify input/audio/animation systems |
| `Cuphead_Data/StreamingAssets/AssetBundles/*` | Hundreds of UnityFS bundles containing atlases, fonts, audio and level/boss art | highest-priority extraction source |
| `Cuphead_Data/Resources`, `resources.assets`, `sharedassets*.assets`, `level*.assets` | Serialized Unity objects and possible external resource streams | find scenes, sprites, textures, animation clips, meshes, audio and references |
| `Cuphead_Data/Resources/*.resource`, `*.resS` | External binary payloads referenced by serialized objects | texture/audio payload resolution |
| `Cuphead_Data/StreamingAssets` | Bundled runtime data and metadata | enumerate manifests and asset relationships |
| `Cuphead_Data/Mono/etc` (if present) | Mono runtime configuration | reference only; not needed by a native 3DS runtime |
| `goggame-*.info` (if present) | GOG install/DLC metadata | optional DLC identification; not required for base-game asset parsing |

The user's earlier inventory found Unity 2017.4.9f1, Mono, 107 Managed files, 421 StreamingAssets files and 420 UnityFS AssetBundles (about 5.22 GB). The earlier header probe found all 420 bundles to be UnityFS format 6, engine 2017.4.9f1, with matching declared file sizes and LZ4HC-compressed Blocks Info metadata.

## Bundle structure and the previous parser bug

UnityFS integers in the header and block table are big-endian. A bundle contains a compressed Blocks Info table and data blocks. The table describes each block (uncompressed size, compressed size, flags) and named nodes (offset, size, flags, path). Common nodes include a serialized file named `CAB-<hash>` and optional `.resS` / `.resource` streams. The data blocks' codecs are described by each block's own flags; the header's codec only describes Blocks Info.

The custom probe initially used little-endian integer reads. This has been corrected in commit `a74c5d293df5209c7d337ddafeb05cd08daea0e6`. The corrected parser still needs to be tested against the user's 420 real bundles.

## Recommended shortcut: use UnityPy as the authoritative reader

Do not spend more time extending a hand-written Unity serialized-file parser unless UnityPy fails on a specific object. UnityPy already supports UnityFS/serialized assets, block decompression, object iteration, typetrees, container paths and export handlers for the object classes we need.

Useful UnityPy object types:
- `Texture2D`: name, dimensions, format and image payload.
- `Sprite`: sprite rectangle/mesh and associated texture; useful for atlas extraction.
- `SpriteAtlas`: atlas relationships and packed sprites.
- `AnimationClip`: clip names, curves and binding paths.
- `AnimatorController`: animation state/transition relationships where present.
- `Mesh`: vertices, indices and UVs; Cuphead is largely 2D, so prioritize sprites first.
- `AudioClip`: embedded/external audio samples.
- `TextAsset`: metadata and text/binary tables.
- `MonoBehaviour`: custom serialized game data; type trees may require the game's Managed assemblies.
- `GameObject`, `Transform`, `SpriteRenderer`: relationships and scene/object hierarchy.

UnityPy examples:
- `UnityPy.load(path)`
- `env.objects` to enumerate objects
- `obj.type.name` for type
- `obj.peek_name()` for fast name lookup
- `obj.parse_as_object()` / `obj.parse_as_dict()` for decoded objects
- `env.container` for Unity asset path to object mapping
- `Texture2D.image` / `Sprite.image` for image conversion
- `AudioClip.samples` for extracted audio sample payloads

Install on Windows:
```powershell
py -m pip install UnityPy
```

Run the new metadata-only inventory tool:
```powershell
py .\\tools\\cuphead_builder\\unitypy_inventory.py "D:\\Games\\Cuphead-SteamRIP.com\\Cuphead\\Cuphead_Data\\StreamingAssets\\AssetBundles" -o cuphead-unitypy-inventory.json
```

It records object counts, names, texture dimensions/formats, audio clip names, animation names and container paths. It does not write extracted proprietary assets to the repository.

## What can be reused and what cannot

### Reuse/adapt
- UnityFS and Unity serialized-file knowledge for version 2017.4.9f1.
- UnityPy for parsing, decompression, object typetrees and extracting local user-owned assets.
- Cuphead-specific asset categorization from bundle names (player, world maps, title, boss phases, run-and-gun stages, fonts, music).
- AnimationClip binding analysis and sprite/atlas relationship handling.
- Cuphead gameplay class/method names from `Assembly-CSharp.dll` as a map for native systems.
- Memory/performance strategies: lazy font loading, atlas lifetime management, trimming off-screen decoration, avoiding oversized sprite meshes, caching and deterministic replay tests.

### Do not transplant directly
- `ua_host`, Android player libraries, APK/OBB packaging and Android Java shims.
- GLES3 shaders or ASTC textures as final 3DS resources. The 3DS target uses Citro3D/PICA200; ASTC and GLES3 are not the target formats/APIs.
- Android Rewired input patches. Implement 3DS controls with libctru.
- PortMaster launcher, ALSA audio path and Linux ABI.

## Cuphead3DS target conversion pipeline

1. **Inventory:** bundle -> Unity objects, names, types, dimensions, formats, container paths and dependencies.
2. **2D graphics:** extract Sprite/Texture2D and SpriteAtlas relationships; preserve sprite rectangles, pivots, borders, UVs and animation frame order. Generate 3DS-sized atlases, convert to PICA200-supported formats and swizzle/tile as required by Citro3D.
3. **Animation:** extract AnimationClip curve bindings and sprite swaps; map them to compact frame/timing tables for the 3DS runtime.
4. **Audio:** extract AudioClip payloads, identify codec/sample rate/channels, decode to PCM and convert to a DSP-compatible format for the 3DS.
5. **Gameplay reference:** inspect Managed assemblies for player movement, weapons, projectiles, damage, boss phase/state names, level transitions, save data and input actions. Reimplement behavior in native C/C++; do not attempt to run the desktop Mono assemblies on ARM11.
6. **Runtime:** native scene/state machine, sprite batching, collision/hitboxes, animation, input, audio and save.
7. **Validation:** first show a converted title-screen atlas on Azahar/3DS, then animated Cuphead idle/run/jump, then one complete small encounter before expanding to bosses and all levels.

## Legal and repository hygiene

Keep the user's game installation, extracted textures/audio, assemblies, generated atlases and converted game data local. Commit only original tooling, conversion code, metadata reports with no asset payloads, and original native runtime code. Do not redistribute Unity player binaries or game assets. The reference PortMaster project follows the same bring-your-own-game approach.
