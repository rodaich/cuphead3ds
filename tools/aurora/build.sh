set -eu
"$DEVKITPRO/devkitARM/bin/arm-none-eabi-gcc" -std=gnu11 -O2 -Wall -Wextra -Werror -D__3DS__ -marm -march=armv6k -mtune=mpcore -mfpu=vfp -mfloat-abi=hard -mtp=soft -specs=3dsx.specs -I"$DEVKITPRO/libctru/include" tools/aurora/main.c -L"$DEVKITPRO/libctru/lib" -lctru -lm -o /out/Aurora.elf
"$DEVKITPRO/tools/bin/3dsxtool" /out/Aurora.elf /out/Aurora.3dsx
