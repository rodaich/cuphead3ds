# Cuphead player asset builder (diagnostic-driven)

The uploaded diagnostic identifies Unity **2017.4.9f1** and the exact player atlas bundle:
`Cuphead_Data/StreamingAssets/AssetBundles/atlas_player`.

It contains the following verified player Sprite sequences:

| Animation | Exact name pattern | Count |
|---|---|---:|
| Idle | `cuphead_idle_0001` … `cuphead_idle_0005` | 5 |
| Run | `cuphead_run_0001` … `cuphead_run_0016` | 16 |
| Jump | `cuphead_jump_0001` … `cuphead_jump_0008` | 8 |
| Straight shooting | `cuphead_shoot_straight_0001` … `cuphead_shoot_straight_0003` | 3 |

The builder selects only these exact patterns from `atlas_player`. It intentionally excludes Mugman, dust effects, run-and-shoot variants and other similarly named effects, preventing unrelated sprites from being assigned to Cuphead's four preview animation states.

## Windows

Install Python dependencies:

```powershell
py -m pip install UnityPy Pillow
```

Run the player asset builder:

```powershell
py tools\builder_cli.py cuphead player-build "C:\Path\To\Cuphead" --output build\cuphead-player --tex3ds "C:\devkitPro\tools\bin\tex3ds.exe" --preview-3dsx "C:\Path\To\cuphead_preview.3dsx"
```

The game path may be either the installation folder containing `Cuphead_Data` or the `Cuphead_Data` folder itself. The preview 3DSX is optional if only asset extraction and conversion are required. To compile the preview from source, install/configure devkitPro and add `--build-preview`.

Output:

- `png/idle_*.png`, `png/run_*.png`, `png/jump_*.png`, `png/shoot_*.png`
- `t3x/*.t3x`
- `cuphead-player-sprites.json`
- `cuphead-build-report.json`
- `sdcard/3ds/Cuphead3DS/` with T3X files, animation manifest and optional 3DSX

Copy the contents of the generated `sdcard` folder to the root of the Azahar virtual SD card or a 3DS SD card.

## Scope and honesty about status

This is an actual Cuphead-specific asset builder using the user's local Unity data. It produces a deterministic player-animation asset package and a native 3DS renderer/input preview when a preview 3DSX is supplied or compiled.

It does **not** yet reconstruct Unity scenes or custom MonoBehaviour gameplay, and it does not create a playable full-game CIA. The diagnostic inventory contains 21,183 GameObjects, 14,099 MonoBehaviours, 6,043 AnimationClips and 4,012 AudioClips; these systems require additional reverse-engineering and native runtime implementation. Asset conversion alone cannot turn the preview into the complete game.
