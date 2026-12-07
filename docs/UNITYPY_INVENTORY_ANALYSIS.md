# UnityPy inventory analysis

Inventory input: user-generated `cuphead-unitypy-inventory.json` from the local Cuphead installation.
Branch: `cuphead-port/bootstrap`.

## Scan result

- 580 candidate files scanned and parsed by UnityPy.
- 0 bundle-level scan errors.
- Unity version reported: `2017.4.9f1`.
- The report contains 248,504 selected object records.
- Type totals include 173,093 Sprites, 6,043 AnimationClips, 4,012 AudioClips, 1,339 Texture2D objects, 260 SpriteAtlases, 21,183 GameObjects, and 14,098 MonoBehaviours.
- Important qualification: 13,827 MonoBehaviour object records contain `metadata_error` entries. Bundle parsing completed, but most custom MonoBehaviour payloads were not decoded. Scene/gameplay logic must not be inferred from those payloads yet.
- This is a metadata inventory only. It does not contain exported image/audio files and does not prove that any Unity scene can run on 3DS.

## First executable: asset-backed renderer smoke test

The most concrete first target is a native 3DS test scene that draws Cuphead's original sprite frames using the native Citro3D path. It should not attempt to run Unity's original scene or Mono runtime.

### Required source assets

| Purpose | Source bundle | Inventory evidence |
|---|---|---|
| Cuphead player frames | `StreamingAssets/AssetBundles/atlas_player` | 2,392 Sprite objects; includes `cuphead_idle_0001..0005`, run, jump, and straight-shoot frames |
| Player atlas texture | `atlas_player` | Texture2D named `sactx-4096x4096-BC7-Player-e3c3f083`; 4096x4096, format reported as 25 |
| Title logo/character animation | `sharedassets1.assets` + `atlas_title` + `atlas_title_assets` | `anim_title_screen_idle`; 34 title sprites; background and one/two-player prompt sprites |
| Title music | `StreamingAssets/AssetBundles/music_bgm_title_screen` | AudioClip `bgm_title_screen` |
| Main title scene reference | `level1` | GameObjects include `TitleScreen`, `Title_Animation`, `Cuphead`, `Mugman`, `Chalice`, `TitleScreenAudio`; 124 total objects |

The inventory identifies source objects and their bundles, but not all serialized references between scene components and sprites. The first renderer test should therefore load selected sprite frames directly by bundle and name, rather than trying to reconstruct the full Unity scene.

## Next conversion work

1. Add a selective local sprite exporter that accepts bundle paths and sprite-name filters, writes PNGs and a JSON manifest, and never copies proprietary game assets into this repository.
2. Export only the first test set: `cuphead_idle_0001..0005`, a small run sequence, a jump sequence, and one straight-shoot sequence.
3. Inspect actual extracted dimensions, alpha, frame ordering, and atlas crop correctness.
4. Convert the extracted PNGs to a 3DS-supported texture representation and native PICA200 tiling/swizzling. Do not upload BC7 source atlas textures directly to Citro3D; the inventory's BC7 format is source metadata, not a 3DS-ready format.
5. Build a minimal `.3dsx` renderer test with a static frame first, then an animated idle loop. Validate in Azahar before claiming a successful build or hardware compatibility.

## Wider playable-slice candidates

- `sharedassets8.assets` contains 335 AnimationClips and 256 AudioClips, including `anim_player_idle`, `anim_player_idle_chalice`, and numerous player movement/shooting clips.
- `atlas_player` contains the corresponding player frame sprites.
- `sharedassets8.assets` also contains many player SFX clips such as jump, dash, hit, and weapon fire. Audio conversion should follow after the sprite renderer is proven.

## Caveats

- A count of 173,093 Sprite objects is not a count of unique animation frames or unique images; multiple objects can reference atlas regions or related resources.
- The 4,012 AudioClip count does not mean every clip is needed for the first build.
- The 4096x4096 BC7 atlas is too large and uses a source format that must be converted for the 3DS GPU. The smoke test should crop only the required frames into small output textures.
- The title-scene object names are useful clues, but the MonoBehaviour parse warnings prevent claiming that the original title scene's serialized behavior has been fully reconstructed.
