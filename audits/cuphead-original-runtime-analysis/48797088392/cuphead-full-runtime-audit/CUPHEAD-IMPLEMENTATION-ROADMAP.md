# Cuphead 3DS runtime reconstruction roadmap

Bundles: 581 | Objects: 268386 | Managed classes: 12755 | Errors: 13827

## menu_frontend

Status: candidates_found

Evidence: {"named_candidates": 7977}

Required work: Resolve frontend scenes, UI prefab hierarchy, button handlers, save slots, localization and screen transitions.

## world_map

Status: candidates_found

Evidence: {"map_named_objects": 6583}

Required work: Resolve map scene graph, coordinates, path graph, stage IDs, unlock conditions and transitions.

## player

Status: inventory_found

Evidence: {"player_objects": 21884, "animation_clips": 6043}

Required work: Map player prefabs, animation clips/events, input, movement physics, dash, parry, weapons, supers, damage and death.

## levels_scenes

Status: partial_inventory

Evidence: {"gameobjects": 21183, "scene_assets": 0, "prefabs": 0, "environment_candidates": 87202}

Required work: Recover scene/prefab hierarchy, transforms, meshes, tilemaps, colliders, triggers, camera rails, checkpoints and stage scripting.

## enemies

Status: inventory_found

Evidence: {"enemy_candidates": 19074}

Required work: Connect enemy prefabs to scripts, animation events, AI states, hitboxes, health, attacks, projectile patterns and drops.

## bosses

Status: inventory_found

Evidence: {"boss_candidates": 26767}

Required work: Recover boss phase graphs, attack timelines, projectile patterns, weak points, damage thresholds, phase changes and defeat conditions.

## animation_vfx

Status: inventory_found

Evidence: {"clips": 6043, "candidates": 17955}

Required work: Extract animation curves, events, sprite bindings, particle parameters, timing and native playback data.

## audio

Status: inventory_found

Evidence: {"audio_clips": 4012}

Required work: Export/transcode music and SFX, map event names to game events, implement mixer and 3DS audio playback.

## managed_game_logic

Status: cil_methods_extracted

Evidence: {"assemblies": 61, "managed_classes": 12755, "managed_methods": 104513, "methods_with_il": 91889, "monobehaviours": 14098, "monoscripts": 2226, "dnfile_available": true, "dncil_available": true}

Required work: Use the exported CIL method dump to map Unity callbacks, state machines, physics, attacks, scene transitions and progression; map MonoScript references to assembly/type IDs, then reimplement required behavior in native C/C++.

## save_pause_progression

Status: candidates_found

Evidence: {"named_candidates": 55}

Required work: Trace save/profile serialization, pause state, checkpoints, currencies, unlocks and continue/new-game flow.

## native_3ds_runtime

Status: not_implemented

Evidence: {"asset_inventory_is_not_gameplay_logic": true}

Required work: Implement Cuphead-specific asset loaders, scene graph, menu/map, player, collision/physics, AI, boss state machines, audio, save and input.

## Implementation order

1. managed_game_logic
2. menu_frontend
3. world_map
4. player
5. levels_scenes
6. enemies
7. bosses
8. animation_vfx
9. audio
10. save_pause_progression
11. native_3ds_runtime

This is a source-data audit, not a completed port.
