# Cuphead 3DS

<p align="center">
  <img src="https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/268910/header.jpg" alt="Cuphead and Mugman official key art" width="640">
</p>

<p align="center">
  <strong>Experimental native port research and development for Nintendo 3DS</strong><br>
  Rebuilding game systems for ARM11 and PICA200, with assets prepared locally from the user's own Cuphead installation.
</p>

<p align="center">
  <img src="https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/268910/capsule_616x353.jpg?t=1709068852" alt="Cuphead and Mugman" width="49%">
  <img src="https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/268910/hero_capsule.jpg?t=1709068852" alt="Cuphead key art" width="29%">
</p>

> **Project status: early development.** This repository does not yet provide a playable Cuphead build for Nintendo 3DS. No successful .3dsx/.cia gameplay build, Azahar validation, or real-console test is claimed at this stage.
>
> Current evidence, missing runtime/data dependencies, and the first-beta acceptance checklist: [CUPHEAD-BETA-READINESS.md](CUPHEAD-BETA-READINESS.md).

## Project goal

Create a native Nintendo 3DS port that preserves Cuphead's original managed game logic. The target is to decode and recompile the original CIL methods for ARM11, route Unity 2017 APIs through a native compatibility layer, and load the original serialized game data. This is not a sprite-based remake and does not transplant the Windows executable or desktop Mono/Unity runtime. The target platform uses ARM11 and PICA200 through devkitPro, libctru and Citro3D.

The intended development path is:

1. Inspect the original installation, managed assemblies, metadata, CIL bodies, serialized scenes and resource dependencies.
2. Build an ARM11 CIL backend with explicit metadata, object layout, dispatch, exceptions and managed-runtime services.
3. Implement the Unity 2017 compatibility surface used by the original assemblies (Transform, GameObject, Animator, physics, audio, UI, coroutines, scene management and input).
4. Load original Unity serialized resources, prefabs, scene graphs, animation data, textures and audio without replacing the game's rules or content.
5. Implement the PICA200 renderer and 3DS platform services, then produce a gameplay-capable .3dsx and installable .cia.
6. Validate startup, menus, world map and gameplay in Azahar and on physical 3DS hardware.

## Current progress

The original startup scheduler now handles the verified boot `WaitForSeconds` directly:
a paused frame does not advance it, the yielding frame is excluded, and only scaled
elapsed time from subsequent frames releases the original coroutine. Other resource
awaits still require their real loader. This is covered by host and ARM11 tests; it
does not yet validate the opening in Azahar.

The native startup link now requires the private title scene materializer and its
Single-scene loader. The device loop pumps this loader after each game tick: it
materializes the original title, waits for its resource bindings, retires the
opening scene, and only permits title drawing after authored activation. The device binding uses the original scene-0 materializer, original
Awake and Start, and preserves the DLC/asset loader context while routing the
original SceneManager call to the one native title request. The link still
requires the complete resource, lifecycle, input, audio and graphics providers.

### Prepare the original opening locally

From the repository root, with ARM GCC, ARM `nm`, and devkitPro Picasso on your
PATH, install the parser and schema-generator dependencies once. The preparation
then uses the original Windows installation offline:

```sh
python -m pip install UnityPy==1.25.4 TypeTreeGeneratorAPI==0.0.10 Pillow dnfile dncil pyelftools unicorn
python tools/builder_cli.py cuphead prepare-opening "/path/to/Cuphead" \
  --output "/path/to/new-private-build" --prepare-opening --link-opening-core \
  --arm11-cc arm-none-eabi-gcc --arm11-nm arm-none-eabi-nm --picasso picasso
```

The SD directory contains prepared game resources. The separate private
directory contains `opening-bound-core.o` and other local build inputs.
Add `--link-startup-methods` to include the verified original scene-0 Awake,
Start, settings and prefab initialization code in that same object, without
duplicating the renderer or its initializer.
The object is a relocatable link check, not a replacement for the final SDK inputs
or a runnable 3DS build. The report lists unresolved
imports; the preparation only includes original Levels or Screen-FX ordering
when the matching private observation is supplied. Do not distribute the
generated game data or receipts.

### Asset research and inventory

The local asset inventory was generated with UnityPy against the user's Cuphead installation.

| Inventory result | Count / value |
| --- | ---: |
| Candidate files scanned | 580 |
| Files parsed | 580 |
| Bundle-level scan errors | 0 |
| Unity version | 2017.4.9f1 |
| Sprite objects | 173,093 |
| AnimationClip objects | 6,043 |
| AudioClip objects | 4,012 |
| Texture2D objects | 1,339 |
| SpriteAtlas objects | 260 |
| GameObject objects | 21,183 |
| MonoBehaviour objects | 14,098 |

These are inventory counts, not counts of unique exported images or completed game systems. Most custom MonoBehaviour payloads still need deeper decoding, so the original Unity scene behavior has not been reconstructed.

### First asset-backed test target

The first practical milestone is a small native renderer test using Cuphead's original player sprites.

- Source bundle: StreamingAssets/AssetBundles/atlas_player
- Identified player sprites include cuphead_idle_0001 through cuphead_idle_0005, plus run, jump and straight-shoot animation frames.
- The player atlas includes a 4096×4096 BC7 texture. BC7 is not a directly usable Citro3D/PICA200 texture format; selected frames must be cropped and converted.
- The native prototype now selects and cycles idle, run, jump and shooting frames, supports left/right movement, jump, dash and basic projectile firing. Projectiles have no enemy collision yet, and the prototype is not a complete playable stage.

The inventory findings and asset selection notes are documented in [docs/UNITYPY_INVENTORY_ANALYSIS.md](docs/UNITYPY_INVENTORY_ANALYSIS.md).

### Tools added

| Tool | Purpose |
| --- | --- |
| [unitypy_inventory.py](tools/cuphead_builder/unitypy_inventory.py) | Inventory Unity serialized files and bundles without exporting game assets. |
| [unitypy_export_sprites.py](tools/cuphead_builder/unitypy_export_sprites.py) | Export selected Cuphead Sprite objects as local PNG files. |
| [cuphead_pipeline.py](tools/cuphead_builder/cuphead_pipeline.py) | Run inventory, export, tex3ds conversion, SD-card staging and optional native preview compilation. |
| [cuphead_preview/source/main.c](cuphead_preview/source/main.c) | Minimal Citro2D executable that loads and animates up to five idle frames on the 3DS top screen. |

The integrated preview is deliberately separate from the inherited TMNT menu/game systems. It proves the native texture-loading and drawing path only; it is not gameplay. Original game assets are generated locally from the user's installation and are not committed to this repository.

## Run the local asset tools

Install Python dependencies:

```powershell
py -m pip install UnityPy Pillow
```

Check the builder dependencies and detect the Steam installation:

```powershell
py tools\builder_cli.py cuphead check
py tools\builder_cli.py cuphead probe
```

Prepare a local asset sample (the install path is optional when Steam auto-detection works):

```powershell
py tools\builder_cli.py cuphead build --output build\cuphead3ds --max-sprites 500
```

To select a non-Steam installation, append its folder path after probe or build. The output contains an inventory JSON, PNG sprites, a sprite manifest and a build report. If tex3ds is available, PNGs are converted to .t3x and the first five idle frames are staged in an SD-card folder. When make and DEVKITARM are available, the pipeline also compiles the isolated cuphead_preview.3dsx and copies it into that folder. This is a renderer smoke test, not a playable game.

## Development roadmap

- [x] Identify the Unity version and inspect the local asset container layout.
- [x] Add a metadata-only UnityPy inventory tool.
- [x] Generate an inventory of the local installation: 580 candidate files parsed with no bundle-level scan errors.
- [x] Identify an initial player sprite bundle and candidate idle, run, jump and shooting frames.
- [x] Add a selective local Sprite-to-PNG exporter.
- [x] Add a Cuphead-specific UnityPy inventory and selective Sprite exporter to the repository.
- [x] Add Cuphead Steam install discovery and a Cuphead subcommand in the existing builder CLI.
- [x] Add an isolated Citro2D sprite preview target and SD-card staging.
- [x] Compile the standalone preview .3dsx with devkitPro in GitHub Actions.
- [ ] Run the preview with extracted assets on a physical 3DS.
- [ ] Run the integrated pipeline against a local Cuphead installation and inspect the exported assets.
- [x] Add PNG-to-.t3x conversion through tex3ds for exported sprites.
- [ ] Validate atlas cropping, texture formats and conversion output against the local game files.
- [x] Build the standalone renderer .3dsx that loads an extracted Cuphead frame from SD at runtime.
- [x] Add prototype idle/run/jump/shoot animation sequence loading and playback.
- [x] Add prototype movement, gravity, jump, dash, facing direction and projectile firing.
- [ ] Implement projectile/enemy collision, hitboxes, damage and combat states.
- [ ] Add enemy and boss behavior for a playable vertical slice.
- [ ] Integrate audio conversion and playback.
- [ ] Implement menus, world map, stages, progression and save data.
- [ ] Package a .cia and validate in Azahar.
- [ ] Validate performance and compatibility on physical 3DS hardware.

## ARM11 ahead-of-time compiler

The builder can now compile a limited subset of the original managed CIL to
relocatable ARM11 machine code. Use the
[ARM11 AOT guide](tools/cuphead_builder/ARM11_AOT.md) to select local audited
methods, supply verified field bindings when needed, and run the emulator
regression suite. This is a compiler component, not a playable port.

Two internal builder targets prepare inputs for the eventual 3DS link:

- `python tools/builder_cli.py cuphead runtime-object --output cuphead-runtime.o`
  combines the portable native runtime with the ARM toolchain. It does not
  include platform adapters, generated original data or a game entry point.
- `python tools/builder_cli.py cuphead stage-structure <Cuphead-install> --private-structure-c <new-file>`
  emits a **private** Root Pack structure unit only after every wrapper layout
  is verified. Keep it local. It does not restore all component state, start
  the scene or run Unity lifecycle callbacks.

Neither target produces a `.3dsx`, a `.cia`, or playable SD files.

For private title asset preparation, add `--private-sd-title <new-directory>`
to the `cuphead_title_preload_sources` command with `--private-routes` and
`--private-music-pcm`. The new directory corresponds to
`3ds/cuphead3ds/title` on the SD card. It contains only route-verified original
bundles and converted PCM checked against the private preparation receipts.
It contains no generated C or route reports and is not a runnable build. Do not
publish this directory; it includes the original game's data.
The private title materializer also accepts `--private-page-dir` alongside
`--private-sprite-native-source`. Copy only the resulting `title-pages.bin`
to the title SD directory; the C catalog and its includes are local build inputs,
not SD files.

The separate internal `startup-link` target is for the eventual original game,
not the preview. Run `cuphead boot-scene <game> --private-output boot-scene.json`
to bind the first scene from the original BuildSettings and record candidate
lifecycle methods locally. That record does not schedule or execute callbacks.
The link requires this plan, a local private manifest and four matching ARM
objects: the portable runtime, original managed methods compiled with production
layouts, private data bindings, and the real startup/scene provider. It checks
their cross-object references and final link map before using devkitARM/libctru
to package a private `.3dsx`. The same private link also takes the generated
`title-sd.json` and its matching original bundles and converted PCM. It verifies
the files against the inventory before publishing them at their device SD paths.
The existing compile probe's temporary object
does not qualify. The complete original bootstrap/provider is still missing,
so the target reports a blocker instead of repackaging the preview. Successful
packaging will still require separate startup and gameplay tests in Azahar.


## Technical direction

- **CPU/runtime:** native C/C++ targeting ARM11, with a CIL-to-native backend and a deliberately scoped managed-runtime compatibility layer. Original C# game methods remain the source of gameplay behavior; they are not to be replaced with hand-written sprite-demo logic.
- **GPU:** PICA200 through Citro3D. Desktop/Android texture and shader outputs must be converted or replaced for the 3DS graphics pipeline.
- **Platform SDK:** devkitPro, devkitARM and libctru.
- **Asset preparation:** Python and UnityPy for inspection, metadata extraction and conversion of original Unity serialized resources. The runtime must preserve object references, component relationships and original animation/audio data.
- **Testing:** desktop-side unit tests and asset validation first, followed by Azahar and physical hardware tests.

## Repository hygiene

This repository contains tools, documentation and port source code, not the original game's proprietary assets. Do not commit or distribute extracted sprites, textures, audio, scenes, executable files, managed assemblies or other Cuphead game data. Each user must process their own legally obtained copy locally.

Build outputs, local game paths, inventory reports containing personal paths, and extracted assets should remain outside version control unless a file is explicitly documented as safe, redistributable source code or metadata.

## Reference material

- [Cuphead official website](https://cupheadgame.com/)
- [Studio MDHR press kits](https://studiomdhr.com/press-kits/)
- [Cuphead on Steam](https://store.steampowered.com/app/268910/)
- [PortMaster Cuphead reference analysis](docs/PORTMASTER_CUPHEAD_REFERENCE.md)
- [UnityPy](https://github.com/K0lb3/UnityPy)

The artwork displayed above is official Cuphead promotional artwork served by Steam's CDN. It is illustrative project branding, not a screenshot of this port running on Nintendo 3DS.

## Credits and legal

Cuphead is developed by Studio MDHR. Cuphead, its characters, artwork, audio and other game content are the property of their respective rights holders. This is an independent fan project and is not affiliated with, endorsed by, or sponsored by Studio MDHR.

The repository does not include the original game's proprietary code or assets. Users are responsible for supplying their own game files and complying with applicable licenses and laws.


## Full Cuphead AssetBundles intake

The full Unity AssetBundles folder can be processed without committing the proprietary game files to this repository.

1. Open **Settings → Secrets and variables → Actions** in the repository.
2. Create a repository secret named `CUPHEAD_ASSETBUNDLE_URL`.
3. Paste the full temporary/public download URL as its value.
4. Open **Actions → Cuphead full AssetBundles intake → Run workflow**.
5. Download the `cuphead-full-assetbundle-beta-intake` artifact when the run completes.

The workflow downloads the archive on a GitHub-hosted runner, extracts it, inventories all Unity objects, exports a beta-focused set of sprites and publishes diagnostics. The archive and extracted proprietary assets are not committed to Git. The workflow does not itself implement or certify playable gameplay.
