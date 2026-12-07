# Cuphead 3DS port: technical plan

## Current repository state

This repository is currently an unmodified TMN3DS codebase. Its 3DS application is a C reimplementation of the gameplay systems of Teenage Mutant Ninja Turtles: Shredder's Revenge. The current source, include and TMNTExtract implementations are game-specific, not a generic PC-game runtime.

Reusable platform patterns, after review:
- devkitPro/devkitARM build and 3dsx packaging;
- libctru startup, input and SD-card access;
- Citro2D/Citro3D rendering setup and texture upload;
- DSP audio output and resource packing;
- Windows Data Builder application structure and build orchestration.

TMNT-specific gameplay, scene, character, enemy, level, animation and extraction logic must be replaced or isolated.

## Cuphead Windows/Steam facts to validate locally

- Steam App ID: 268910.
- Expected Windows install layout includes Cuphead.exe and Cuphead_Data/.
- Unity data commonly includes Managed/, globalgamemanagers, resources.assets, level files, .assets, .resource, .resS and StreamingAssets/AssetBundles.
- Public references identify Cuphead as a Unity game and report Unity 2017.4.9f1 for a later build. The exact installed build must be detected from the user's files, not assumed.
- Cuphead's hand-drawn animation and layered backgrounds make frame timing, transparency, color data and compositing important.

## First implementation milestone: installation probe

tools/cuphead_builder/probe.py inspects the local Windows installation and emits a JSON inventory. It does not extract or copy proprietary assets. Use the report to determine the exact Unity version, managed assemblies, asset containers and file-size profile before implementing an extractor.

Run from the repository root on Windows:

    py tools/cuphead_builder/probe.py "C:\Program Files (x86)\Steam\steamapps\common\Cuphead" -o cuphead-install-report.json

If Steam installed the game in another library, pass that game's folder instead. Review the report before sharing it; it contains local paths and installation metadata.

## Planned architecture

### 3DS runtime

- source/cuphead/: game state, player, weapons, projectiles, boss patterns, stages, collisions, animation timelines and UI.
- source/platform/: 3DS input, renderer, audio mixer/output, timing, file I/O and save handling.
- include/cuphead/: compact runtime data formats independent of Unity's in-memory object model.

### Windows data builder

- Detect the Steam install (App ID 268910) or accept a manually selected folder.
- Identify and validate the installed Cuphead build.
- Read only the user's local game data and convert supported resources into documented, compact runtime formats.
- Generate a manifest with hashes, dimensions, frame counts, audio metadata and conversion warnings.
- Copy generated data to a selected SD-card folder, without bundling game assets in releases.

## Engineering constraints and milestones

1. Inventory: confirm exact Unity version, Mono/IL2CPP layout, asset bundle structure, image/audio formats and DLC presence.
2. Asset pipeline: build parsers/converters and validate output against source dimensions, frame counts and audio duration.
3. Platform smoke test: produce a minimal 3dsx that opens, reads generated data from SD and displays a converted Cuphead frame.
4. Animation test: render a complete character animation with correct timing, alpha, layering and frame transitions.
5. Gameplay vertical slice: implement movement, jump, dash, shoot, hitboxes, one enemy and one boss encounter.
6. Audio and performance: add music/SFX, memory budgeting, frame pacing and Old/New 3DS profiling.
7. Content expansion: menus, overworld, bosses, run-and-gun stages, save data and optional DLC.
8. Packaging: generate 3dsx first, then cia; validate in Azahar and on real hardware.

A successful compile is not proof of a playable port. Each milestone needs a repeatable test and recorded result.

## Copyright boundary

The repository and release packages must contain original port code and tools, not Cuphead proprietary art, music, sound, fonts, game assemblies or extracted data. The Builder should process the user's own installation locally. Do not commit generated game data or installation reports.
