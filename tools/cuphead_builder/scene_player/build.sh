#!/bin/sh
set -eu
: "${DEVKITPRO:?Set DEVKITPRO}"
export DEVKITARM="$DEVKITPRO/devkitARM"
export PATH="$DEVKITARM/bin:$DEVKITPRO/tools/bin:$PATH"
src=$(dirname "$(realpath "$0")")
test -s romfs/scenes.bin
test -s romfs/front.bin
test -s romfs/sounds.bin
arm-none-eabi-gcc ${CFLAGS:-} -O3 -Wall -Wextra -march=armv6k -mtune=mpcore -marm -mfloat-abi=hard -mfpu=vfp -mtp=soft -D__3DS__ -I. -I"$src" -I"$DEVKITPRO/libctru/include" "$src/${SOURCE:-player.c}" -specs=3dsx.specs -L"$DEVKITPRO/libctru/lib" -lctru -lm -o scenes.elf
smdhtool --create "Cuphead Cenas 06" "Teste de duas cenas" "Projeto 3DS" "$DEVKITPRO/libctru/default_icon.png" scenes.smdh
3dsxtool scenes.elf Cuphead-Cenas-06.3dsx --smdh=scenes.smdh --romfs=romfs
