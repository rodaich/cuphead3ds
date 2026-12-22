# Private 3DS scene player 01

Separate target for build indices 1, 12 and 20. Uses the project's scene plan, Unity 2017 sprite geometry, atlas keys and packed texture transforms from a local installation. The title uses the base title animation. Input, timing, health, projectiles and boss patterns are native test logic. Only the potato and small slime encounters are implemented. No managed startup, audio, saves, world map, full phases or original AI. Does not satisfy the original startup linker.

Run from the repository root on Linux with UnityPy 1.25.4, the builder dependencies, GCC, devkitARM and libctru. Set DEVKITPRO and DATA (the local Cuphead_Data folder). Keep the workspace private. The resulting RomFS contains adapted game data.

```sh
set -eu
umask 077
src="$PWD/tools/cuphead_builder/scene_player"
work=$(mktemp -d)
mkdir "$work/romfs"
PYTHONPATH=. python "$src/extract.py" "$DATA" "$work"
cd "$work"
g++ -O2 -std=c++17 "$src/bake.cpp" -o bake
./bake
gcc -O2 "$src/test.c" -lm -o test
./test
sh "$src/build.sh"
echo "$work/Cuphead-Cenas-01.3dsx"
```

D-pad selects, A starts, Y shoots, B jumps, START pauses, SELECT returns to the menu or exits. A retries after a result. The bottom screen has the controls.
