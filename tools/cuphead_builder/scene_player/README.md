# Private 3DS scene player 02

Standalone homebrew target for a local Unity 2017 installation. Reads the original scene plans (1, 3, 12 and 20), packed atlases, sprite meshes, music and normal difficulty parameters. The importer follows the regular branch of GetMode in the supported assembly and reads Goopy's transitions from CreateTimeline. It depends on this edition's metadata tokens and constructor layout. The generated header is private. Do not commit it, the converted textures, music, save data or the binary.

A native loop interprets the imported jump sequences, HP, gravity, projectile and timing parameters. It approximates attack scheduling, targeting, player physics, collision and damage. It does not run Unity callbacks or the original managed boss coroutines. The base title animation, two-node island selector, three save slots, pause, controls and music settings are scoped to this build. Six boss stages. No other map encounters, original saves, cutscenes, effects audio, co-op or shop.

## Build

Use Linux, UnityPy 1.25.4 with fmod_toolkit, dnfile, dncil, ffmpeg, GCC, devkitARM and libctru. Set DEVKITPRO and DATA (absolute Cuphead_Data path). Use the repository root. Use a clean private directory with at least 3 GiB free. The extractor reads all bundles under StreamingAssets/AssetBundles. For the tested installation the relevant atlases are title, title_assets, titlescreen_dlc, mdhr_logo, player, veggieslevel, veggieslevel_bg, slimelevel, lightray, map_cup, map_common, map_common_dlc, map_event, map_player, world_1, world_1_common, world_2_common and world_2_common2, each with the atlas_ prefix.

```sh
set -eu
umask 077
src="$PWD/tools/cuphead_builder/scene_player"
work=$(mktemp -d)
mkdir "$work/romfs"
export PYTHONPATH="$PWD"
python "$src/import_ai.py" "$DATA/Managed/Assembly-CSharp.dll" "$work/ai.h"
python "$src/extract.py" "$DATA" "$work"
python "$src/music.py" "$DATA/StreamingAssets/AssetBundles" "$work/romfs"
cd "$work"
g++ -O2 -std=c++17 "$src/bake.cpp" -o bake
./bake
gcc -I. -O2 "$src/test.c" -lm -o test
./test
./test reload
CFLAGS= sh "$src/build.sh"
mv Cuphead-Cenas-02.3dsx Cuphead-3DS-02.3dsx
CFLAGS=-DAZAHAR_HLE sh "$src/build.sh"
mv Cuphead-Cenas-02.3dsx Cuphead-Azahar-02.3dsx
echo "$work"
```

Use only the hardware build on 3DS. NDSP needs the local DSP component on hardware. The emulator build uses an HLE-only component request, unsuitable for a physical DSP. Each build contains its own RomFS. Saves alternate between two checksummed records under sdmc:/3ds/cuphead-cenas02.a and .b. The host test removes its own test-cenas02.a and .b and simulates controls through both battles before reopening the progress file.

D-pad selects, A confirms, B jumps or cancels, Y fires, X dashes, up aims, START pauses, SELECT returns to the map. X in the profile picker asks for a second X before clearing the selected slot.
