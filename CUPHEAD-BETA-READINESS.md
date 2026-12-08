# Cuphead 3DS — beta readiness after uploaded diagnostics

## Verified input material

The archive-inspection workflow successfully extracted both archives from branch `files`:

- `CupheadUnityBindings.rar`
- `cuphead_sprite_probe.rar`

The combined extraction contains 40 files (6,892,834 bytes): 35 PNG player frames, one sprite manifest, a resolved Unity script-binding JSON/CSV/Markdown set, and an unresolved-component JSON. The inspection report is published on branch `files` as `CUPHEAD-UPLOADED-ARCHIVE-REPORT.json` and `CUPHEAD-UPLOADED-ARCHIVE-REPORT.txt`.

The Unity binding report confirms:

| Evidence | Result |
|---|---:|
| Typetree JSONL records read | 268,386 |
| Typetree parse errors | 0 |
| MonoScript path IDs | 2,197 unique |
| Duplicate MonoScript IDs | 1 |
| Ambiguous MonoScript IDs after identity check | 0 |
| Script components in scene graph | 14,098 |
| Resolved script bindings | 271 |
| Unresolved script components | 13,827 |
| Distinct bound managed classes | 82 |
| Managed class details supplied | 84 |

The sprite probe includes 5 idle, 12 run, 8 jump and 3 straight-shoot frames, plus 7 related effects/boil frames. These are useful for the native player renderer and animation state tests, not a complete level.

## Critical engineering finding

The current C source tree contains inherited systems whose serialized formats and gameplay model are not Cuphead's. For example, `source/menu.c` parses `TMNU` records, and the inherited `source/worldmap.c` describes TMNT-specific world-map objects and stage structures. These modules cannot be treated as a Cuphead menu or map merely because their C code compiles.

The binding archive is valuable but incomplete for a playable beta. It contains only 271 resolved component links and leaves 13,827 components unresolved. The player sprite probe contains no boss sprite sets, environment atlases, projectile atlases, map artwork, menu artwork, or boss animation sequences. It also does not include the full Unity scene graph, full managed type/method index, all asset-bundle inventories, or the original level/boss serialized payloads.

No two complete boss encounters can responsibly be declared implemented from these inputs. The currently bound classes do reveal useful starting points such as `LevelPlayerMotor`, `PlayerInput`, `LevelHUDPlayerHealth`, `FrogsLevelDemonTrigger`, `FrogsLevelSnakeBullet`, `FlowerLevelFlowerAnimator`, and `DevilLevelHole`, but a component name or method list is not an executable native boss implementation.

## First beta acceptance target

A genuine first beta must pass all of these on Azahar before it is labelled playable:

1. Cuphead-specific boot/menu and save initialization.
2. World map with at least two selectable encounter nodes.
3. Player locomotion, jump, dash, shooting, hit/invulnerability and health.
4. Boss encounter A with at least two distinct attack patterns, damage windows, phase/death flow.
5. Boss encounter B with its own attacks and phase/death flow.
6. Collision, projectiles, health HUD, pause/retry and return-to-map flow.
7. Audio fallback and stable frame pacing on Azahar; physical 3DS validation is a separate gate.
8. A reproducible builder that stages the user's locally extracted assets and emits a testable 3DSX.

## Immediate next required input

The next useful extraction must include the full original Cuphead installation's relevant Unity data, not just the player sprite probe and partial binding report: full scene graph, managed type/method index, serialized level files, boss/player/environment/menu atlases and their animation data. The local builder should produce a compact, deterministic beta-focused export for two selected bosses and the map/menu rather than committing proprietary game assets to Git.

## Status wording

Current state: asset-backed player preview and diagnostic tooling. Not yet a playable Cuphead level, not a two-boss beta, and not Azahar-validated gameplay. This document deliberately keeps those claims separate.
