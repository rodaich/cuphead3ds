# Private 3DS scene player 06

Standalone homebrew target for a local Unity 2017 installation. Reads the original scene plans (1, 3, 12 and 20), packed atlases, sprite meshes, music and normal difficulty parameters. The importer follows the regular branch of GetMode in the supported assembly and reads Goopy's transitions from CreateTimeline. It depends on this edition's metadata tokens and constructor layout. The generated header is private. Do not commit it, the converted textures, music, save data or the binary.

The build translates 22 selected CIL methods into C for ARM11, covering parts of walking, jumping, falling, dash, parry and boss decisions. The scheduler resumes supported routines using imported animation events and native timing. The bridge implements selected engine calls with approximations for numeric operations, references, physics and animation. The translator only handles the selected control paths and metadata layout. Collision, damage and weapons still use native logic.

The title, walkable island excerpt, three slots, pause, controls and music settings support The Root Pack and Goopy Le Grande, each with three stages. No other encounters, PC saves, cutscenes, co-op or shop.

## Build

Use Linux, UnityPy 1.25.4 with fmod_toolkit, Pillow, dnfile, dncil, ffmpeg, GCC, devkitARM and libctru. Set DEVKITPRO and DATA (absolute Cuphead_Data path). Use the repository root. Use a clean private directory with at least 3 GiB free. The extractor reads all bundles under StreamingAssets/AssetBundles. For the tested installation the relevant atlases are title, title_assets, titlescreen_dlc, mdhr_logo, player, veggieslevel, veggieslevel_bg, slimelevel, lightray, map_cup, map_common, map_common_dlc, map_event, map_player, world_1, world_1_common, world_2_common and world_2_common2, each with the atlas_ prefix.

```sh
set -eu
umask 077
src="$PWD/tools/cuphead_builder/scene_player"
work=$(mktemp -d)
mkdir "$work/romfs"
export PYTHONPATH="$PWD"
python "$src/import_ai.py" "$DATA/Managed/Assembly-CSharp.dll" "$work/ai.h"
python "$src/compile_ai.py" "$DATA/Managed/Assembly-CSharp.dll" "$work/compiled.h"
python "$src/import_events.py" "$DATA" "$work/events.h"
python "$src/extract.py" "$DATA" "$work"
python "$src/music.py" "$DATA/StreamingAssets/AssetBundles" "$work/romfs"
python "$src/frontend.py" "$DATA" "$work/romfs"
python "$src/sounds.py" "$DATA" "$work/romfs"
cd "$work"
g++ -O2 -std=c++17 "$src/bake.cpp" -o bake
./bake
gcc -I. -I"$src" -O2 "$src/test.c" -lm -o test
./test
./test reload
CFLAGS= sh "$src/build.sh"
mv Cuphead-Cenas-06.3dsx Cuphead-3DS-06.3dsx
CFLAGS=-DAZAHAR_HLE sh "$src/build.sh"
mv Cuphead-Cenas-06.3dsx Cuphead-Azahar-06.3dsx
echo "$work"
```

Use only the hardware build on 3DS. NDSP needs the local DSP component on hardware. The emulator build uses an HLE-only component request, unsuitable for a physical DSP. Each build contains its own RomFS. Saves alternate between two checksummed records under sdmc:/3ds/cuphead-cenas02.a and .b. The host test removes its own test-cenas02.a and .b and simulates controls through both battles before reopening the progress file.

D-pad selects, A confirms, B jumps or cancels, Y fires, X dashes, up aims, START pauses, SELECT returns to the map. X in the profile picker asks for a second X before clearing the selected slot.

## ARM11 regression test

From the same work directory run

```sh
CFLAGS=-DTEST_HARNESS SOURCE=test.c sh "$src/build.sh"
mv Cuphead-Cenas-06.3dsx QA.3dsx
```

Open QA.3dsx in Azahar. It uses dedicated cuphead-test06.a and .b files under sdmc:/3ds and writes scene-test.log there. Compare the two trace values against ./test. They summarize boss and player coordinates, health, stage and active AI over the two replays. This checks agreement with the same port on the host. Test the interactive builds separately for graphics, sound and controls. Fidelity to the Windows game and performance on hardware require separate measurements.

## Native target and reference

The target is native ARM11 execution on New 3DS at 400x240 with one input sample, player integration and display update per refresh. Aim for 60 Hz throughout both fights, including transitions. Test sustained pacing on hardware by recording intervals between swaps, reporting the 99th percentile and missed refreshes over complete attempts. The in-game number is a rounded one-second estimate of the loop rate on the local clock. It cannot establish hardware results from emulation.

The [PS5 walkthrough](https://youtu.be/L_Ir9FzP9QQ) provides visual checkpoints. Sampled previews show the first encounter around 04:40, results around 05:50, a scrolling stage around 09:10 and Goopy around 10:50. Long-term scope includes the three islands, casino, finale, progression and results. Use the supplied PC files for simulation and clip timing. Compare time to jump apex, landing, reversal, dash distance and shot spacing against matched PC inputs before claiming parity. The edited walkthrough cannot supply input timing.

V04 separates the two motor steps per encounter tick. Boss and projectile positions use a visual midpoint and endpoint at successive refreshes. Collision still samples at 30 Hz. The run cycle spans 40 refreshes and the jump loop spans 16. Fire and aim changes preserve the stride. Rebuild both the sprite bank and events.h for this revision. The V02/V03 save format is unchanged.

V05 requires sharedassets8.assets.resS alongside sharedassets8.assets. The extractor reads the embedded HUD atlas for the five player health drawings in group 128. Rebuild scenes.bin before building either executable. One HP alternates every five refreshes to match the two pairs of samples in anim_hud_health_1. Boss HP remains internal. The regression test compares both encounters at full and low boss HP and checks each player badge against the source frame.

## V06 island, effects and sound

Keep resources.assets.resS, sharedassets3.assets.resS and the resources, sharedassets3, sharedassets8, sharedassets12 and sharedassets20 .resource companions beside their .assets files. Rebuild all RomFS banks. These are private inputs.

Move on the island using the directional pad. X toggles assisted navigation to the other encounter. Manual movement cancels assistance. Y changes between a close view and the overview. Press A near an entrance to see its card, A to start Regular or B to cancel. Slot labels and title cards use local sprites and fonts with adapted text and layout. Geometry comes from the level3 outer and inner edges and two encounter obstacles. The port projects these onto a static pixel grid, with nearby accessible points for interaction. It does not implement the full overworld controller, progression gates, NPCs or every level.

The iris mask comes from the 17 irisA frames. Small and large Goopy jump audio and camera shake respond to translated calls. Other effects use native event triggers. Music streams on NDSP channel zero. Up to ten concurrent effects can play from a preloaded bank of 34 mono samples. Further simultaneous requests are dropped. The automated host test reports trigger coverage, not DSP playback.
