"""Build a standalone, asset-free Nintendo 3DS CIL compiler smoke test."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess

import cuphead_arm11_aot as aot
from test_arm_object import fixture_source
from test_arm_execution import harness_source


MAIN = r"""
#include <3ds.h>
#include <stdio.h>

extern int run(void);

int main(void) {
    gfxInitDefault();
    consoleInit(GFX_TOP, NULL);
    int status = run();
    printf("Synthetic CIL / ARM11 smoke test\n\n");
    if (status == 0) {
        static const char marker[] = "SYNTHETIC_ARM11_PASS_22";
        svcOutputDebugString(marker, sizeof(marker) - 1);
        FILE *proof = fopen("sdmc:/synthetic-arm11-pass.txt", "wb");
        if (proof) {
            fputs(marker, proof);
            fclose(proof);
        }
        printf("PASS: all 22 functions\n");
    } else {
        printf("FAIL: fixture %d\n", status);
    }
    printf("\nSTART: exit\n");
    while (aptMainLoop()) {
        hidScanInput();
        if (hidKeysDown() & KEY_START) break;
        gfxFlushBuffers();
        gfxSwapBuffers();
        gspWaitForVBlank();
    }
    gfxExit();
    return status;
}
"""


def build(output):
    devkitpro = Path(os.environ.get("DEVKITPRO", "/opt/devkitpro"))
    devkitarm = Path(os.environ.get("DEVKITARM", str(devkitpro / "devkitARM")))
    compiler = devkitarm / "bin/arm-none-eabi-gcc"
    tools = devkitpro / "tools/bin"
    converter = shutil.which("3dsxtool") or str(tools / "3dsxtool")
    if not compiler.is_file():
        raise SystemExit("devkitARM is required")
    if not Path(converter).is_file():
        raise SystemExit("3dsxtool is required")
    ctru = devkitpro / "libctru"
    output.mkdir(parents=True, exist_ok=True)
    methods, source = fixture_source()
    generated = output / "generated.o"
    harness = output / "harness.o"
    main_c = output / "main.c"
    elf = output / "synthetic-smoke.elf"
    app = output / "synthetic-smoke.3dsx"
    common = [str(compiler), "-mword-relocations", "-mtp=soft"]
    aot.compile_object(source, generated, common)
    aot.compile_object(harness_source(methods), harness, common)
    main_c.write_text(MAIN, encoding="utf-8")
    subprocess.run([*common, "-march=armv6k", "-mtune=mpcore", "-marm",
                    "-mfloat-abi=hard", "-mfpu=vfp", "-O2", "-Wall",
                    "-Wextra", "-Werror", "-D__3DS__", "-specs=3dsx.specs",
                    "-I" + str(ctru / "include"), str(main_c), str(generated),
                    str(harness), "-L" + str(ctru / "lib"), "-lctru", "-lm",
                    "-o", str(elf)], check=True)
    subprocess.run([converter, str(elf), str(app)], check=True)
    with app.open("rb") as f:
        if f.read(4) != b"3DSX":
            raise SystemExit("Invalid 3DSX magic")
    print(f"Verified 3DSX header: {app} ({app.stat().st_size} bytes)")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    build(cli.parse_args().output.resolve())
